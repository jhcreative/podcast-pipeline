# REEL-13 — Phase 1 passes a quote that alignment then finds too long for a reel

**Owner:** Roy · **Tests:** George · **Review:** Toby · **Quotes:** Lisa · **PO:** Angela
**Priority:** High: it stopped the first Phase 2 on the new box, after the FAQ and blog draft were written · **Status:** **Proposed** (Angela, 2026-10-20)
**Created:** 2026-10-20 · **Raised by:** John, from the E35 alert

## What happened

E35's Phase 2 (2026-10-20, triggered by the tile and reel images at 14:40 UTC) stopped at step 7 with one alert,
which reached the right inbox at once:

> E35: quote over the clip ceiling (after alignment, before the clips):
> q03: 88.0 s makes a reel over 90 s (frame 12.2 s)

Phase 1 had passed q03 at **75.7 s** against the 76 s standard ceiling (`tape_check.precision: "segment"`,
`joins: 1`, `start_ms 934737`, `end_ms 1010388`). After forced alignment the window was **88.0 s**: 12.3 s more than
Phase 1 measured, where CLIP-01c's margin (`SPAN_SHORT_SEC`) assumes the aligned window is never longer than the
segment span. The CLIP-01c guard did its job (`clip_limits.after_alignment`, `jobs/publish_finalize.py:1484`); the
measure in front of it didn't. By then steps 1–6 had run: `faq.md` and `blog_post.json` are in the folder.

Probable cause, for Roy to prove: q03 is a **joined** quote. `tape_check` reports `spoken_ms` equal to the span
(75.65 s) for a quote whose two passages have a gap between them, and the aligned window
(`lookup_quote_timestamps.js`) runs from the first passage's first word to the second passage's last, gap included,
or anchors one passage at a different repeat of its words. Either way Phase 1 and Phase 2 measured different things.

## Acceptance criteria

1. **Evidence first.** From the run's ledger record `span_vs_aligned` (written before the guard), the E35 work files
   and the 10-19 freeze: q03's Phase 1 span, both passages' segment bounds, the aligned window's start and end and
   which words they matched. Roy names the cause in the story before any fix.
2. **One measure.** Phase 1's span for a quote is what Phase 2 will cut: for a joined quote, the same rule the clip
   extractor uses (the full window, or the passages without the gap, whichever the reel actually plays). A quote
   Phase 1 passes is never refused by `after_alignment` for length, except by the stated margin.
3. **When they still disagree**, Phase 2's alert says which of the two moved and by how much, and the re-run line
   (BOX-01's form). It never stops for a quote a person already marked long_form, if that one fits the long ceiling.
4. **Stop before the writing.** The length check runs before steps 1–6, so a quote stop doesn't leave a FAQ and a
   blog draft for a run that didn't finish. If alignment must come first, say so and move the cheap steps after it.
5. **Tests:** E35's q03 as a fixture (transcript segments + aligned words, no audio): Phase 1's measure says what
   alignment will say, within the margin. Fails against today's code.
6. **Local gate green.**

## Open questions

| # | Question | Angela's recommendation | Answer |
|---|---|---|---|
| Q1 | A joined quote's reel: does it play the gap (Clara's tangent) or cut it? | Cut it: the quote's words are what was said; the tangent isn't the quote. Lisa confirms. | |
| Q2 | Retest set | The previously unprocessed episodes John names next, one at a time, each watched. | John: retest with more unprocessed episodes |

## For E35 (John, 2026-10-20)

Pushed through without a swap or a cut: q03 is marked long_form with John's reason
(`~/jhc/curation/rockstar-podcast-evaldata/e35-2026-10-20/q03_long_form.py`; the text is untouched, ST-10), so its reel runs
about 100 s against the 180 s long-form cap. That is over the 90 s Reels-tab cap: it posts as a long video, not in
the Reels tab.
