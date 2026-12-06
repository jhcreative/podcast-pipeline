# REEL-15 — One reel length ceiling: render_reel's 120 s check refuses a long_form reel CLIP-01c allows

**Owner:** Roy · **Tests:** George · **Review:** Toby · **PO:** Angela
**Priority:** High: the first long_form quote over ~110 s fails step 10 five times · **Status:** **Proposed** (Angela, 2026-10-20)
**Created:** 2026-10-20 · **Raised by:** the team, during REEL-14

## Why

`reels/render_reel.js` `validateOutput` refuses any reel outside 5–120 s ("Output duration suspicious"). CLIP-01c
lets a long_form quote run to 166 s, a reel of about 180 s with the opener and the closing. Two ceilings, two places,
and they disagree. E35's q03 (aligned 88 s, reel about 100 s) fitted; the next long_form quote may not.

## Acceptance criteria

1. One source of truth: the reel ceilings come from `rockstar.gates.clip_limits` (standard and long_form), passed to
   `render_reel.js` (an argument or the quote's `long_form` flag); `validateOutput` and `verify_reel_spec.js` read
   the same numbers.
2. A long_form reel of 175 s renders and passes; a standard one of 95 s is refused with the ceiling named.
3. **Tests:** `rehearse-render-linux.sh` takes a long_form option; a Node test pins the ceilings to `clip_limits`'
   values. Fails against today's code.
4. **Local gate green.**
