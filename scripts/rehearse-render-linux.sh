#!/usr/bin/env bash
# rehearse-render-linux.sh — render one long-caption reel the way the box does: Linux, the box's pinned ffmpeg, Node 24.
#
# REEL-14: a reel's caption filter rode on ffmpeg's command line as one -vf argument. Linux caps a single argument at
# 128 KiB (MAX_ARG_STRLEN); macOS has no per-argument cap. So a quote of ~170+ words rendered on the Mac and failed on
# the box with "ffmpeg compose body failed (exit null)": the kernel refused the exec (E2BIG), ffmpeg never started.
# A Mac render cannot show that class of bug. This one can.
#
#   bash scripts/rehearse-render-linux.sh [words]     # default 220 words; prints PASS or the render's error
#
# Needs Docker and the pinned ffmpeg tarball (~/jhc/artifacts/ffmpeg, the one box-setup installs). Synthetic inputs
# only: a sine tone, a flat background, a made-up quote. No episode data, nothing leaves the Mac.

set -euo pipefail

ROOT="$(CDPATH='' cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
WORDS="${1:-220}"
[[ "$WORDS" =~ ^[0-9]+$ ]] || { echo "words must be a number" >&2; exit 2; }
shopt -s nullglob; pinned=("$HOME"/jhc/artifacts/ffmpeg/ffmpeg-n8.0.1-*-linux64-gpl-8.0.tar.xz); shopt -u nullglob
TARBALL="${FFMPEG_TARBALL:-${pinned[0]:-}}"
[[ -f "$TARBALL" ]] || { echo "no pinned ffmpeg tarball (set FFMPEG_TARBALL)" >&2; exit 2; }
NODE_MAJOR="$(cat "$ROOT/scripts/box-setup/node-major")"
command -v docker >/dev/null || { echo "docker is required" >&2; exit 2; }

SCRATCH="$(mktemp -d "${TMPDIR:-/tmp}/rehearse-render.XXXXXX")"
trap 'rm -rf "$SCRATCH"' EXIT
mkdir -p "$SCRATCH/ff"
tar -xJf "$TARBALL" -C "$SCRATCH/ff" --strip-components=1

# The box's work dir has a long path; the filter carries it once per caption line, so keep it as long here.
docker run --rm --platform linux/amd64 \
  -v "$ROOT:/app:ro" -v "$SCRATCH/ff:/ff:ro" -e WORDS="$WORDS" \
  "node:${NODE_MAJOR}-bookworm-slim" bash -euo pipefail -c '
    FF=/ff/bin/ffmpeg
    WORK=/var/tmp/rockstar-work/rockstar-E00-pf-rehearse1
    mkdir -p "$WORK" /tmp/brand
    cp -r /app/BrandAssets/. /tmp/brand/
    # render_reel checks this file exists; beat-snap renders the closing from closing/*.jpg instead.
    $FF -v error -f lavfi -i color=c=black:s=1080x1920:d=1 -c:v libx264 -pix_fmt yuv420p /tmp/brand/reel_closing_sequence.mp4
    secs=$(( WORDS * 30 / 100 + 4 ))
    $FF -v error -f lavfi -i "sine=frequency=220:duration=$secs" -c:a aac "$WORK/E00-rehearse.m4a"
    $FF -v error -f lavfi -i color=c=0x553355:s=1080x1920:d=1 -frames:v 1 "$WORK/E00-reel-rehearse.jpg"
    node -e "
      const n = Number(process.env.WORDS);
      const vocab = \"strength training will change how your body handles insulin and bone density as you get older\".split(\" \");
      const words = [...Array(n)].map((_, i) => ({ word: vocab[i % vocab.length], start_ms: 1000 + i * 300, end_ms: 1000 + i * 300 + 260 }));
      const q = { index: 2, id: \"q02\", topic: \"rehearsal\", topic_slug: \"rehearsal\", speaker_role: \"guest\",
        quote_text_clean: words.map(w => w.word).join(\" \"), words,
        transcript_start_ms: words[0].start_ms, transcript_end_ms: words[n - 1].end_ms };
      require(\"fs\").writeFileSync(process.argv[1], JSON.stringify({ episode: { number: 0, title: \"Rehearsal\", slug: \"rehearse\" }, quotes: [q] }));
    " "$WORK/quotes.json"
    FFMPEG_BIN=$FF node /app/reels/render_reel.js --quotes-json "$WORK/quotes.json" --audio "$WORK/E00-rehearse.m4a" \
      --background "$WORK/E00-reel-rehearse.jpg" --output-dir "$WORK/reels" --brand-assets-dir /tmp/brand
    ls "$WORK"/reels/*.mp4 >/dev/null
  ' && echo "PASS: ${WORDS}-word reel rendered on Linux with the box ffmpeg"
