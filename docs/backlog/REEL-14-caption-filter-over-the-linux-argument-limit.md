# REEL-14 — A long quote's caption filter is over Linux's argument limit, so ffmpeg never starts

**Owner:** Roy · **Tests:** George · **Review:** Toby · **PO:** Angela
**Priority:** High: it stopped E35's Phase 2 for good (job 183, five attempts) · **Status:** **Built** (lane `fix/reel-14-filter-script`, 2026-10-20)
**Created:** 2026-10-20 · **Raised by:** John, from the job 183 alert

## What happened

E35's Phase 2 (job 183) rendered reel_01 (q01) and failed on reel_02 (q02) on every attempt:

> render_reel failed (exit 2): [render:error] ffmpeg compose body failed (exit null)

Nothing followed the error line, so ffmpeg printed nothing, not even its banner: it never started. Node gives
`status: null` with an empty stderr only when the exec itself is refused. A kill (OOM, SIGKILL) leaves the banner;
Node's 1 MB stderr cap (ENOBUFS) leaves a megabyte. Measured in Node on the Mac, 2026-10-20.

**Cause (proved).** `composeReelBody` passed the whole filter graph as one `-vf` argument. The accumulating captions
make one `drawtext` per caption line per word state, about 2.6 filters and 750 bytes per word with the box's paths.
Linux refuses an exec with any single argument over 128 KiB (`MAX_ARG_STRLEN`) with E2BIG; macOS has no per-argument
cap. So the limit falls at about 170 words: q01 was under it, q02 over. Every Mac render passed; only the box failed.

| Words | Drawtext filters | `-vf` bytes |
|---|---|---|
| 120 | 315 | 92,822 |
| 160 | 416 | 122,718 |
| 200 | 526 | 155,278 (over) |
| 240 | 631 | 186,358 (over) |

Reproduced on Linux before the fix: `scripts/rehearse-render-linux.sh 220` (the box's pinned ffmpeg 8.0.1, Node 24,
amd64) fails with the exact box line; `… 120` passes.

## The fix

1. **The graph goes in a file.** `composeReelBody` writes it next to the body (`body_NN.mp4.vf.txt`, in the render's
   temp folder) and passes `-/vf <file>` (ffmpeg ≥ 7; the box's 8.0.1 and the Mac's 8.1.1 both checked). The graph is
   the same string: an A/B on the Mac (60 words, 540 frames) gave identical `framemd5` output inline and from the file.
2. **Too long is caught everywhere.** `runFfmpeg` refuses, before exec, any argument over 131,071 bytes and names it,
   so a Mac render fails the way the box would.
3. **A failure says why.** `describeFailure` reports the exec error (`E2BIG: …`, `ENOENT: …`), the signal
   (`killed by SIGKILL`) or the exit code. "exit null" is gone.
4. **A Linux rehearsal.** `scripts/rehearse-render-linux.sh [words]` renders one synthetic reel the way the box does.
   No episode data. Run it on any change to the render's command lines.

## Acceptance criteria

1. A quote of 220 words renders on Linux with the box's ffmpeg (`rehearse-render-linux.sh 220`: PASS). ✔
2. No argument of the compose command is over the limit, and the graph is not passed inline
   (`reels/reel14_filter_script.test.mjs`). ✔ Against the old code they fail at import (the guard and the file form
   do not exist); the wiring (the graph written to the path passed) is proved end to end by the Linux rehearsal.
3. An oversized argument is refused before exec, on any machine; the failure text names the cause. ✔
4. Captions are unchanged (frame-hash A/B). ✔
5. Local gate green (`scripts/check.sh`). ✔

## Found on the way (not in this lane)

- `validateOutput` refuses a reel over **120 s** ("Output duration suspicious"), but CLIP-01c lets a long_form quote
  run to 166 s, a reel near 180 s. A long_form reel over ~120 s will fail at step 10 the same way, five times. E35's
  q03 (aligned 88 s, reel about 100 s) fits. Story owed: one ceiling, from `clip_limits`.
- Five retries of a deterministic render failure cost five full Phase 2 runs (~15 min each, three hours of backoff).
  An exec refusal or a spec failure won't change on retry; it should fail once and alert.

## For E35

After John deploys this: `reprocess_episode --episode 35 --apple <url> --spotify <url>` (dedup-free; steps 1–6
update the same FAQ and blog draft).
