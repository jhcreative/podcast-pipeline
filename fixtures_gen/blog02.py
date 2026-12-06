"""
fixtures_gen/blog02.py — the BLOG-02 golden fixtures, generated (SHARE-05, the FIX-01 way).

    python -m fixtures_gen.blog02            # rewrites tests/fixtures/blog02/E30 and E31
    python -m fixtures_gen.blog02 --check    # exit 1 if a committed file differs from what this writes

The golden-parity test (tests/test_blog02_build_post.py) compares the build with a "live" post and allows only the
listed deltas. Until SHARE-05 these fixtures were the real E30/E31 files with the guests' names swapped, which kept
third parties' words in the public repo. Now every word is invented here: the guests come from generator.py's closed
name pools through a seeded random.Random, and the text is written for this file.

What the fixtures must still carry is the set of quirks the real posts had, because the test pins each one:

  E31  the Doc's title keeps "& the"; live dropped "the" (title, slug, intro title)        PLANTED["E31"]
       the Doc's bold closes one word early ("**… Keeps** Slipping")
       live bold leads 2 and 4 carry a trailing space (a paste artifact)
       the tune-in line, the share line and FAQ answers 3 and 4 were edited on live
       FAQ 5 was deleted on live; live's meta description and intro clause were hand-written
       an escaped \\*word\\* in a bullet (an em mark) and \\- escapes in the hook
  E30  the guest has a middle initial ("First K. Last"), which is not a sentence end
       the hook's raw 160-character cut ends on ", and", which the rule peels off
       the host's name is misheard in the hook and on one quote ("Heather Reilly-Hemstra")
       the About bio bolds the guest's podcast name; live was pasted without the bold
       one tail paragraph before the tune-in line

live_8627.json is the REAL build (rockstar.content.blog_post.build_post) with those edits applied in reverse, wrapped
in the GET /api/pages/blog/<slug> page shape. The test pins the build's side of each delta as literals, so a change to
the build still goes red there.
"""

from __future__ import annotations

import argparse
import copy
import json
import random
import sys
from pathlib import Path

from fixtures_gen.generator import _FIRST, _LAST

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "tests" / "fixtures" / "blog02"
NOTE = "SYNTHETIC — fixtures_gen/blog02.py (SHARE-05): invented guest, invented words, no real person."
AUDIBLE = "https://www.amazon.com/GenX-Hits-Menopause/dp/B0DQ8YXF3D"


def _guest(ep: str) -> tuple[str, str]:
    """(first, last) from the FIX-01 pools, seeded by the episode code."""
    rng = random.Random(f"blog02:{ep}")
    return rng.choice(_FIRST), rng.choice(_LAST)


def _quote(i: int, speaker: str, heading: str, text: str) -> dict:
    return {
        "id": f"q{i:02d}",
        "speaker": speaker,
        "text": text,
        "heading": heading,
        "transcript_start_ms": 0,
        "transcript_end_ms": 0,
        "seo_keywords": [heading.lower(), "perimenopause", "synthetic fixture"],
        "seo_rationale": "Synthetic fixture: invented rationale, kept for the field's shape.",
        "reel_hook": text.split(". ")[0].rstrip(".") + ".",
        "reel_candidate": True,
        "lisa_approved": True,
        "lisa_note": "Synthetic fixture: invented quote from an invented guest. Ships as-is.",
    }


# ── E31 ────────────────────────────────────────────────────────────────────────


def e31() -> dict:
    first, last = _guest("E31")
    dr = f"Dr. {first} {last}"
    title = "Rest Is the Rhythm | Melatonin, Body Heat & the Perimenopause Night Connection"
    apple = f"""## {title}

Heather talks shop with {dr} \\- sleep physiologist, former night-shift baker turned lab scientist, and keeper of a twenty-year sleep diary \\-  about the clock that runs every night whether or not anyone is watching it.

Every evening the body clock dims the lights, lowers the thermostat and sends most of the house to bed; in perimenopause the same clock starts taking instructions from hormones that no longer keep regular hours.

Waking at four, kicking off the covers, yawning through the afternoon: this episode explains the pattern and ends with one change to try tonight.

Conversations include

**The Night Hormone That Keeps** Slipping  Melatonin \\- named for the \\*darkening\\* of the skin cells where it was first found \\- rises as the light fades, and a later, flatter rise in midlife can show up as broken sleep. Dr. {first} draws the curve on a napkin.

**Why Your Clock Runs Early After Forty**  How the timing of the body clock shifts with age, and why an early bedtime can still end in a 4 a.m. wake-up.

**Hot Nights, Cold Feet, and the Thermostat** Core temperature has to drop for deep sleep to start, and what a hot flash does to that small, careful dip.

**Screens, Wine, and the Second Wind** What evening light and a nightcap do to the first half of the night, and why the second half pays for it.

**The Simplest Sleep Reset You Can Start Tonight** A cool room, a fixed wake time and ten minutes of morning daylight, and the order to try them in.

Listen tonight, then keep the same wake time for a week and see what changes.

**About {dr}**

{dr} is a sleep physiologist who studies circadian timing and body temperature in shift workers. She is a synthetic guest, invented for testing: no real person, practice or platform stands behind the name.

In this invented bio she keeps bees on the clinic roof, swims in the sea before breakfast, and writes a short weekly letter about sleep for anyone who asks for it.
"""
    faq = f"""Q: Who is {dr}?
A: {dr} is a synthetic guest, invented for this test fixture. The episode introduces her as a sleep physiologist who works with shift workers, and she spends most of it on the timing of sleep rather than its length.

Q: How does the body clock change in perimenopause?
A: The body clock sets a daily rhythm for sleepiness, temperature and alertness. Dr. {last} describes it as a timetable that hormones help keep, so when those hormones change, the timetable slips. Night waking, warmth and afternoon tiredness can then turn up together.

Q: Why does melatonin arrive later after forty?
A: The brain releases melatonin as the light fades; the name comes from the "darkening" of skin cells where it was first found. Dr. {last} says the evening rise drifts later and grows smaller with age, so bedtime can come before the body is ready for it. Add hot nights and early waking — so the timing of light, meals and rest needs more care than it once did. Her advice is to plan the evening around that later rise.

Q: What do alcohol and late screens do to sleep?
A: A nightcap helps you drop off and then breaks up the early hours as the body clears it. Dr. {last} calls bright evening screens "a sunrise in your hand", and they push the clock back — a slow, patient signal — just when it should be winding down. She suggests a last drink well before bed, low warm lights after dinner and a phone that charges in the kitchen.

Q: Where should someone start tonight?
A: Pick a wake time and keep it every day, weekends too, then step outside for ten minutes of daylight after getting up. Dr. {last} starts with the wake time because the rest follows from it, and she asks people to check with a clinician before adding any supplement.
"""
    quotes = [
        _quote(
            1,
            dr,
            "Melatonin, Body Heat & the Perimenopause Night",
            "People think sleep is about how long you lie down. I think it is about when. Your clock decides the hour, "
            "your temperature follows it, and in midlife both of them start drifting.",
        ),
        _quote(
            2,
            dr,
            "The Night Hormone That Keeps Slipping",
            "My patients describe the same evening: tired at nine, wide awake at eleven. That gap is melatonin turning "
            "up late. It still turns up. It just keeps a different timetable now.",
        ),
        _quote(
            3,
            dr,
            "The Thermostat Drops First",
            "Before deep sleep, your core cools by about a degree. A hot flash reverses that in a minute, and the brain "
            "reads the heat as morning.",
        ),
        _quote(
            4,
            dr,
            "The Simplest Sleep Reset You Can Start Tonight",
            "Choose one wake time and defend it. Seven days a week. The evening sorts itself out once the morning is "
            "fixed.",
        ),
        _quote(
            5,
            dr,
            "Sleep as a Craft",
            "I keep a notebook by the bed and write one line each morning. After a month you can see your own pattern, "
            "and it is usually kinder than the one you feared.",
        ),
    ]
    live_title = title.replace("& the Perimenopause", "& Perimenopause")
    planted = {
        "title": live_title,
        "meta_description": f"Sleep physiologist {dr} (a synthetic guest) joins Heather to talk about the body clock, "
        "body heat & the perimenopause night.",
        "clause": " — sleep physiologist and synthetic test guest — for a conversation about the body clock and what "
        "perimenopause nights are telling you.",
        "bold_slip": "The Night Hormone That Keeps Slipping",
        "trailing_space": (2, 4),
        "tune_in": "Listen tonight, then keep the same wake time for two weeks and see what changes.",
        "share": "If this one helped you, pass it to a friend who is up at 3 a.m. too.",
        "faq_edits": {2: (" — so the timing", ", so the timing"), 3: (" — a slow, patient signal —", "")},
        "faq_deleted": 4,
        "spotify": "https://open.spotify.com/episode/0SynthEp31AbCdEfGhJkLm",
        "apple": "https://podcasts.apple.com/us/podcast/rest-is-the-rhythm-melatonin-body-heat/id1785708777"
        "?i=1000000000031",
    }
    return {"apple": apple, "faq": faq, "quotes": quotes, "planted": planted}


# ── E30 ────────────────────────────────────────────────────────────────────────


def e30() -> dict:
    first, last = _guest("E30")
    initial = random.Random("blog02:E30:initial").choice("BCDFGHJKLMNPRSTVW")
    dr = f"Dr. {first} {last}"
    title = "Strong Roots | Muscle, Bone & the Midlife Metabolism"
    apple = f"""## {title}

Heather Reilly-Hemstra sits down with {first} {initial}. {last}, MD MPH, who coaches a masters rowing crew at dawn, lectures on injuries at Wyndlecombe University, and keeps a set of kettlebells under her desk, about the case for muscle.

Muscle burns sugar, steadies the hips and carries the groceries, and from about forty it shrinks a little every year unless someone gives it a reason to stay.

Tired legs on the stairs, a wobble on one foot, a blood test that came back borderline: this episode is about the small, regular work that changes all three.

Conversations include

**The Muscle Bank** Why muscle is the body's largest store for blood sugar — and how a sitting-down decade quietly empties it.

**Bone Loading & Menopause Hormones** How falling estrogen changes bone turnover, and why the right kind of impact helps keep bones strong.

**Five Habits of Strength** Lifting, walking, protein, sleep — and a fifth habit that gets skipped: rest days, planned like workouts.

**The Grip Strength Study** What a simple squeeze test may say about health in later life, and how to train it at home.

**First Steps on the Mat** From two sets of sit-to-stands to asking for a bone density scan, how to start without a gym membership.

Dr. {first} works through a week of her own training on air, including the day she skipped.

Listen, pick one move from the episode, and do it three times this week.

**About {dr}**

{dr} is a sports medicine physician who treats rowers, runners and the occasional retired ballet dancer. She is a synthetic guest, invented for testing: no real person stands behind the name.

Her rowing club prints a one-page newsletter called “**Heavy Things**”, which she edits on the train. She also paints seascapes badly and says so.

Dr. {first} lives by the river, rows when the water is flat, and lifts when it is not.
"""
    faq = f"""Q: What does falling estrogen do to bones during perimenopause and menopause?
A: Estrogen helps balance the cells that build bone and the cells that clear it, so when it falls, bone can be cleared faster than it is rebuilt. Dr. {last} suggests regular impact, such as brisk walking with a few small jumps, and strength work twice a week as a first, concrete step.

Q: Who is {dr}?
A: {dr} is a synthetic guest, invented for this test fixture. The episode introduces her as a sports medicine physician and rowing coach, and she spends most of it on strength training after forty.

Q: Why does muscle matter for blood sugar in midlife?
A: Muscle takes up much of the sugar in the blood after a meal, so less muscle leaves more sugar circulating. Dr. {last} explains that even short bouts of strength work help muscle take up sugar again.

Q: What is the grip strength study about?
A: The episode describes research in which a simple grip test tracked general health in later life. Dr. {last} treats it as a signal worth watching, not a verdict, and suggests carrying heavy shopping bags as easy practice.

Q: What is a simple first step toward building strength at home?
A: Start with sit-to-stands from a kitchen chair: two sets, as many as feel steady, three days a week. Add a little weight when they feel easy, and ask your clinician whether a bone density scan makes sense for you.
"""
    quotes = [
        _quote(
            1,
            dr,
            "Muscle, Blood Sugar, and the Sitting Decade",
            "Your muscles are where most of your lunch goes. Use them after a meal, even a ten-minute walk, and your "
            "blood sugar notices.",
        ),
        _quote(
            2,
            dr,
            "The Fifth Habit: Rest Days and Recovery",
            "The rest day is part of the training plan. Muscle gets stronger while you recover, so I put the day off in "
            "my calendar in ink.",
        ),
        _quote(
            3,
            dr,
            "Bone, Impact, and the Hormone Shift",
            "Bone grows where it is asked to work. After menopause it needs a firmer request, and a few small hops on "
            "the kitchen floor make one.",
        ),
        _quote(
            4,
            "Heather Reilly-Hemstra",
            "Sit-to-Stands, Stairs, and the Limits of Walking",
            "My kitchen chair is now my gym. Twice a day, up and down, while the kettle boils.",
        ),
        _quote(
            5,
            dr,
            "The Grip Strength Study",
            "Grip is easy to measure and easy to train. Carry the shopping in two hands, hang from a bar for a few "
            "seconds, and check again in a month.",
        ),
    ]
    planted = {
        "meta_description": f"Heather talks with {dr} (a synthetic guest) about muscle, bone & metabolism in midlife.",
        "clause": " — sports medicine physician and synthetic test guest — for a conversation about muscle, bone and the "
        "midlife metabolism.",
        "about_unbold": True,
        "share": "If this one helped you, pass it to a friend who is ready to pick up something heavy.",
        "spotify": "https://open.spotify.com/episode/0SynthEp30AbCdEfGhJkLm",
        "apple": "https://podcasts.apple.com/us/podcast/strong-roots-muscle-bone-midlife-metabolism/id1785708777"
        "?i=1000000000030",
    }
    return {"apple": apple, "faq": faq, "quotes": quotes, "planted": planted}


EPISODES = {"E31": e31, "E30": e30}

# The GET /api/pages/blog/<slug> fields build_post does not make; invented ids, fixed dates.
_PAGE = {
    "E31": {
        "id": "00000000-0000-4000-8000-000000000e31",
        "card_media_id": "00000000-0000-4000-8000-0000000c0031",
        "created_at": "2026-09-14T13:48:51.210139Z",
        "updated_at": "2026-09-21T23:18:25.143388Z",
        "published_at": "2026-07-23T16:48:00Z",
    },
    "E30": {
        "id": "00000000-0000-4000-8000-000000000e30",
        "card_media_id": "00000000-0000-4000-8000-0000000c0030",
        "created_at": "2026-09-14T13:41:02.118044Z",
        "updated_at": "2026-09-21T23:11:47.902615Z",
        "published_at": "2026-07-09T16:48:00Z",
    },
}


def _live(ep: str, spec: dict) -> dict:
    """The build, with the hand edits the planted list names applied, in the live page shape."""
    from rockstar.content import blog_post

    p = spec["planted"]
    title = blog_post.title_from_apple_summary(spec["apple"])
    meta = {"episode_title": title, "episode_number": int(ep[1:]), "spotify_url": p["spotify"], "apple_url": p["apple"]}
    post = copy.deepcopy(blog_post.build_post(spec["apple"], spec["quotes"], spec["faq"], meta))
    blocks = post["blocks"]
    intro = blocks[0]["content"][0]["inlines"]
    if "title" in p:
        post["title"] = f"{p['title']} | {blog_post.SHOW_SUFFIX} {ep}"
        post["slug"] = blog_post.propose_slug(p["title"])
        intro[1]["text"] = f"“{blog_post.smart_quotes(p['title'])}”"
    post["meta_description"] = p["meta_description"]
    intro[6]["text"] = p["clause"]
    items = blocks[2]["content"][4]["items"]
    if "bold_slip" in p:  # live has the whole lead bold; the Doc closed the bold one word early
        lead, body = items[0]["inlines"][0], items[0]["inlines"][1]
        word = p["bold_slip"][len(lead["text"]) :]
        assert body["text"].startswith(word), (word, body["text"])
        lead["text"], body["text"] = p["bold_slip"], body["text"][len(word) :]
    for i in p.get("trailing_space", ()):
        items[i]["inlines"][0]["text"] += " "
    if "tune_in" in p:
        blocks[2]["content"][5]["inlines"][0]["text"] = p["tune_in"]
    if p.get("about_unbold"):  # pasted without the bold: one plain text node
        para = blocks[3]["content"][1]
        para["inlines"] = [
            {"type": "text", "text": "".join(n["text"] for n in para["inlines"]), "marks": [], "href": None}
        ]
    blocks[14]["content"][0]["inlines"][0]["text"] = p["share"]
    for i, (old, new) in p.get("faq_edits", {}).items():  # edited on live, straight quotes kept
        node = blocks[15]["questions"][i]["answer"][0]["inlines"][0]
        assert old in node["text"], (i, old)
        node["text"] = node["text"].replace(old, new).replace("“", '"').replace("”", '"').replace("’", "'")
    if "faq_deleted" in p:
        blocks[15]["questions"].pop(p["faq_deleted"])

    page = _PAGE[ep]
    tile = page["card_media_id"]
    return {
        "_fixture_note": "SYNTHETIC — the shape of GET /api/pages/blog/<slug> on Tailor, built by fixtures_gen/blog02.py "
        "from this folder's inputs with the golden test's ACCEPTED_DELTAS applied in reverse; invented ids, invented "
        "guest.",
        "id": page["id"],
        "slug": post["slug"],
        "title": post["title"],
        "parent_slug": post["parent_slug"],
        "sort_order": 0,
        "is_home": False,
        "page_mode": "navigation",
        "module_key": None,
        "status": "published",
        "nav_area": "header",
        "thumbnail_media_id": None,
        "thumbnail_focal_x": None,
        "thumbnail_focal_y": None,
        "meta_description": post["meta_description"],
        "card_media_id": tile,
        "card_focal_x": None,
        "card_focal_y": None,
        "created_at": page["created_at"],
        "updated_at": page["updated_at"],
        "html": "",
        "js": "",
        "scss": "",
        "author_display_name": {"first_name": "Heather", "last_name": "Reilly Hiemstra"},
        "last_edited_by_display_name": {"first_name": "Heather", "last_name": "Reilly Hiemstra"},
        "published_at": page["published_at"],
        "tags": [{"slug": "podcast", "name": "Podcast", "color": None}],
        "feeds": [],
        "galleries": [],
        "content_mode": post["content_mode"],
        "blocks": blocks,
        "layout": post["layout"],
        "hero_layout": post["hero_layout"],
        "hero_media_id": tile,  # the migrated posts carry the tile as hero
        "hero_focal_x": None,
        "hero_focal_y": None,
        "hero_text": None,
        "structured_data": None,
        "search_phrase": None,
        "subtitle": None,
        "children": [],
    }


def files(ep: str) -> dict[str, str]:
    spec = EPISODES[ep]()
    dump = lambda d: json.dumps(d, indent=2, ensure_ascii=False) + "\n"  # noqa: E731
    return {
        "apple_summary.md": spec["apple"],
        "faq.md": spec["faq"],
        "quotes.json": dump({"_fixture_note": NOTE, "quotes": spec["quotes"]}),
        "live_8627.json": dump(_live(ep, spec)),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="compare with the committed files; write nothing")
    ap.add_argument("--dest", type=Path, default=DEST)
    a = ap.parse_args(argv)
    stale = []
    for ep in EPISODES:
        for name, text in files(ep).items():
            path = a.dest / ep / name
            if a.check:
                if not path.exists() or path.read_text(encoding="utf-8") != text:
                    stale.append(str(path))
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
    for s in stale:
        print(f"[blog02] differs from the generator: {s}", file=sys.stderr)
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
