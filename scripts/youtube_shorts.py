#!/usr/bin/env python3
"""
youtube_shorts.py — stage one episode's reels for YouTube Shorts: a 9:16 cover, a title and a description per reel,
and a manifest for the shared JHC uploader (jhc-agency skills/media/youtube/youtube_upload.py). One episode a run.

WHAT
  Reads the episode folder through Drive for Desktop (read-only; nothing is written to Drive):
    reels/reel_NN_<slug>.mp4      the master
    reels/reel_NN_captions.md     its "## YouTube" section is the description, verbatim
    quotes.json                   quote NN's text gives the title candidate
  and writes a staging folder (default ~/jhc/curation/rockstar-podcast-evaldata/youtube/E<N>/):
    reel_NN.mp4                   a copy of the master, so the uploader's sha256 is stable
    reel_NN.cover.jpg             the reel's very first frame (the titled opener: show, guest, E<N>, episode title)
    E<N>-cover-first-frame.jpg    the same still, named for John to set by hand (the Shorts feed shows a frame YouTube
                                  picks, not the thumbnail the API sets); only when every reel opens on the same frame
    titles.json                   one title per reel; the first run writes candidates, John's edits win after that
    title-options.json            up to five verbatim sentences per reel that fit, to pick from
    youtube-manifest.json         the uploader's input
    hand-uploads.json             reels John put up by hand; never in the manifest

TITLES
  "<line>. GenX Hits Menopause E<N>". The line is a verbatim cut from the quote (ST-10: cut, never rewrite):
  the first sentence that fits (≤ LINE_MAX), else the first clause; title-options.json lists the other fits.
  titles.json is a proposal; an entry John edits is kept on every later run (PP-11). Read the whole quote before
  keeping a cut: on its own a line can say something the quote doesn't (E28: "They lose 1 to 2%…" meant astronauts).

UPLOAD (John's go, OPS-5)
  python3 ~/jhc/jhc-agency/skills/media/youtube/youtube_upload.py --account rockstar-woman \
      --manifest ~/jhc/curation/rockstar-podcast-evaldata/youtube/E35/youtube-manifest.json [--upload]
  Every video goes up PRIVATE: the API has no Studio "draft", and private is the draft we can make.

Usage:
  python3 scripts/youtube_shorts.py --episode 35 [--hand reel_05=VIDEOID] [--out DIR]
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

SHOW = "GenX Hits Menopause"
EPISODES = Path(
    os.environ.get(
        "ROCKSTAR_DRIVE_EPISODES",
        "~/Library/CloudStorage/GoogleDrive-admin@example.test/My Drive/RockstarPodcast/Episodes",
    )
).expanduser()
OUT = Path("~/jhc/curation/rockstar-podcast-evaldata/youtube").expanduser()
CATEGORY = "27"  # Education, as on the channel's existing podcast Shorts
TAGS = ["100% plant-based"]  # the channel's tag on every podcast Short so far
LINE_MAX = 60  # a longer first sentence is cut to its first clause
CLAUSE_MAX = 75  # a first clause up to here stays whole; the title limit is 100 with the suffix
REEL = re.compile(r"^reel_(\d\d)_(.+)\.mp4$")


def die(msg):
    sys.exit(f"youtube_shorts: {msg}")


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def episode_folder(n):
    hits = [p for p in EPISODES.glob(f"E{n}-*") if p.is_dir()]  # "E3-" never matches "E35-clara"
    if len(hits) != 1:
        die(f"want one E{n}-* folder in {EPISODES}, found {len(hits)}")
    return hits[0]


def youtube_section(md):
    """The text under '## YouTube', verbatim, up to the next '## ' heading."""
    m = re.search(r"^## YouTube[ \t]*\n(.*?)(?=^## |\Z)", md, re.S | re.M)
    return m.group(1).strip() if m else None


def sentences(quote):
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+", quote.strip()) if x.strip()]


def title_options(quote):
    """Verbatim sentences of the quote that fit a Shorts title (3 words up to LINE_MAX characters), in order."""
    return [x for x in sentences(quote) if len(x.split()) >= 3 and len(x) <= LINE_MAX][:5]


def title_line(quote):
    """A verbatim cut from the quote: the first sentence that fits, else the first sentence's first clause,
    else its first words up to LINE_MAX."""
    fits = title_options(quote)
    if fits:
        return fits[0].rstrip(".!?")
    first = sentences(quote)[0]
    clause = re.split(r"[,;:—–]\s*", first, maxsplit=1)[0]
    if len(clause.split()) >= 3 and len(clause) <= CLAUSE_MAX:  # a whole clause beats a cut one ("…10 years ago")
        return clause
    return first[:LINE_MAX].rsplit(" ", 1)[0]


def title(line, n):
    line = line.rstrip()
    end = "" if line[-1:] in '.!?"”' else "."
    return f"{line}{end} {SHOW} E{n}"


def first_frame(mp4, jpg):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mp4), "-frames:v", "1", "-q:v", "2", str(jpg)], check=True)


def slug_matches(slug, text):
    """reel_05_roses-climb-late ↔ the quote that says those words; guards a reordered quotes.json.
    text is the quote and its reel_hook: a slug can come from the hook (E18 reel_09)."""
    norm = re.sub(r"[^a-z ]", "", text.lower())
    words = slug.split("-")  # the slug comes from the rendered words, which can differ from the text by a word
    return sum(w in norm for w in words) * 3 >= len(words) * 2


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--episode", type=int, required=True)
    ap.add_argument(
        "--hand",
        action="append",
        default=[],
        metavar="reel_NN=VIDEOID",
        help="a reel John uploaded by hand: recorded, never put in the manifest",
    )
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()

    n, ep = a.episode, episode_folder(a.episode)
    out = a.out / f"E{n}"
    out.mkdir(parents=True, exist_ok=True)
    quotes = json.loads((ep / "quotes.json").read_text())["quotes"]

    hand_path = out / "hand-uploads.json"
    hand = json.loads(hand_path.read_text()) if hand_path.exists() else {}
    for h in a.hand:
        key, _, vid = h.partition("=")
        if not REEL.match(f"{key}_x.mp4") or not vid:
            die(f"--hand wants reel_NN=VIDEOID, got {h!r}")
        hand[key] = {"videoId": vid}
    hand_path.write_text(json.dumps(hand, indent=1) + "\n")

    titles_path = out / "titles.json"
    titles = json.loads(titles_path.read_text()) if titles_path.exists() else {}

    items, report, options = [], [], {}
    reels = sorted(p for p in (ep / "reels").iterdir() if REEL.match(p.name))
    if not reels:
        die(f"no reels in {ep / 'reels'}")
    for mp4 in reels:
        nn, slug = REEL.match(mp4.name).groups()
        key = f"reel_{nn}"
        if key in hand:
            report.append(f"{key}  HAND (up as https://youtu.be/{hand[key]['videoId']}); not in the manifest")
            continue
        idx = int(nn) - 1
        said = quotes[idx]["text"] + " " + (quotes[idx].get("reel_hook") or "") if idx < len(quotes) else ""
        if not said or not slug_matches(slug, said):
            die(f"{mp4.name}: quote {idx + 1} in quotes.json doesn't say '{slug}'")
        cap = ep / "reels" / f"{key}_captions.md"
        desc = youtube_section(cap.read_text()) if cap.exists() else None
        if not desc:
            die(f"{key}: no '## YouTube' section in {cap.name}")

        local = out / f"{key}.mp4"
        if not local.exists() or sha256(local) != sha256(mp4):
            shutil.copyfile(mp4, local)
        cover = out / f"{key}.cover.jpg"
        first_frame(local, cover)

        titles.setdefault(key, title(title_line(quotes[idx]["text"]), n))
        options[key] = [title(o.rstrip(".!?"), n) for o in title_options(quotes[idx]["text"])]
        items.append(
            {
                "key": key,
                "file": str(local),
                "title": titles[key],
                "description": desc,
                "tags": TAGS,
                "category": CATEGORY,
                "thumbnail": str(cover),
            }
        )
        report.append(f"{key}  {titles[key]!r}  ({len(desc)} chars; cover {cover.stat().st_size // 1024} KB)")

    covers = [Path(i["thumbnail"]) for i in items]  # this run's reels only: a HAND reel's old cover never counts
    if covers and len({sha256(c) for c in covers}) == 1:
        shutil.copyfile(covers[0], out / f"E{n}-cover-first-frame.jpg")
    elif covers:  # openers sit on each speaker's background (REEL-08): set each reel's own reel_NN.cover.jpg
        report.append("covers differ by reel: set each reel_NN.cover.jpg, no one episode cover")
    titles_path.write_text(json.dumps(titles, indent=1, ensure_ascii=False) + "\n")
    (out / "title-options.json").write_text(json.dumps(options, indent=1, ensure_ascii=False) + "\n")
    manifest = {"record": str(out / "youtube-uploads.{account}.json"), "playlist": None, "items": items}
    (out / "youtube-manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n")
    print(f"{ep.name} → {out}")
    print("\n".join(report))
    uploader = "~/jhc/jhc-agency/skills/media/youtube/youtube_upload.py"
    print(f"\nTitles to review: {titles_path}")
    print(f"Next (dry run): python3 {uploader} --account rockstar-woman --manifest {out / 'youtube-manifest.json'}")


if __name__ == "__main__":
    main()
