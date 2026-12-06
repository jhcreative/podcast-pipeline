# R1-10 — Five quotes, five reels, captions on every one; never delivered short or empty

**Dev:** Roy · **Review:** Toby · **PO:** Angela · **Raised by:** John, E18 from scratch (2026-10-23)
**Status:** In review (PR on `fix/reels-floor-captions`); Toby: changes needed (#1–#7), then approve with conditions (C1–C3); all fixed

## What happened

E18 was re-run from the published audio. Round 1 picked five quotes and kept four; Phase 2 made two reels and no
reel captions, and both jobs said done.

- q02 was dropped: the gate sent it to Lisa's restore pass, and her reply put "I" where the speaker said "no" and cut
  the "no". The tape check caught it; nothing put it right.
- q04 and q05 had `reel_candidate: false` (Robert's "voice drift", Lisa's "opens too quietly"), so no reel (REEL-06).
- The captions reply had a stray closing brace. `compose_seo_captions` returned `{}`, Phase 2 wrote 0 caption files,
  logged a warning and finished. Robert (E25) and Dr. Joe (E18) sent the same slip in the same two days.
- Captions were written by position, not by reel: with reel_01 and reel_03, q03's captions would land as
  `reel_02_captions.md`.

John: "fix the captions, fix the min 3 loop: should have 4 minimum reels and should self-troubleshoot if not 4, don't
deliver empty - if you have 5 quote sources you should have 5 reels".

## Acceptance criteria

1. **The code restores a quote; a model never retypes it.** A quote that isn't the speaker's words, or whose cuts left
   out a negation, is restored from the transcript (`quote_gate.restore`, `Tape.said`): each run in the transcript's
   own spelling and punctuation; words the model added or replaced give way to what was said; a cut that held a
   negation is put back; one just before the quote is put back from the start of its sentence ("No, you cannot …",
   never mid-clause), one just after only if no sentence ends first; a quote whose only flag is a cut negation is
   heard (listen), never restored; a filler cut
   stays cut; a join is kept and marked with an ellipsis; a word wedged in is left out (the longest chain of runs in
   the order said). A gap is filled only when every word in it is the same speaker's; otherwise it is a join. It is a
   restore, not a rewrite: a rewritten stretch longer than a mishear (MISHEAR_MAX words), or runs covering under 70%
   of the quote's words, goes to Lisa as a swap. Every code restore is "listen" (a person hears it: a restore can
   change what a heading and notes say), and the standup names it. Lisa's reply is restored the same way if she puts
   words back wrong. ST-10 holds: only the speaker's words, in order.
2. **Five quotes.** Marcus picks exactly five. Fewer than five after the check: the Brand Team picks the missing
   number again, new passages only, through the same check (two top-ups at most). New ids follow the highest kept
   (a reel's number is its quote's). Fewer than four after that: Round 1 stops with an alert, and nothing goes on.
3. **A reel per quote.** `reel_candidate: false` no longer holds a reel back (it reverses REEL-06; the editor's note
   is logged for whoever posts it). Only lookup's "words not found" does. A quote without its reel is rendered again
   on its own (after a failed full render, every reel is rendered on its own; a lookup skip never is, render_reel
   refuses it; nothing rendering at all is the box, not a quote: the ScriptFailed goes back to the worker's
   retry. A failed full render re-renders the reels that had passed too: minutes, accepted); then under four (or under the quote count, for an old episode with fewer) Phase 2 stops before
   anything reaches Drive. At or over four but short of one per quote: delivered, with an alert naming each missing
   reel and why.
4. **Captions on every reel.** A reply is read as JSON, then from its first `{` to its last `}` (the E27 fix), then
   a stray closer is mended (`_loads_lenient`: only a `}` or `]` where the parser stopped, up to eight; anything else
   still fails; each mend in the ledger as `json_mended`). A caption entry counts only with all three platforms. The
   batch is asked up to three times, keeping what parsed; a reel still missing is asked for alone; still missing, Phase 2 stops before upload with an alert. Captions are asked for the
   reels that exist and written under each reel's own number.
5. A top-up's skipped or dropping reviewer is reported like the first chain's; a top-up that fails (the API down)
   leaves the decision to the floor when four are kept, and is raised for the worker's retry under it.
6. Tests: invented names only (FIX-01). Each case from Toby's review is a test. `tests/test_r1_10_reels_floor.py`,
   `reels/test_reel_selection.js` v2.0.

## Not in this story
- Old episodes' reel captions were written by position: when a reels-only run now renders a reel REEL-06 had
  skipped, the reel_NN_captions.md beside it can belong to another quote (Toby, low). A person checks the captions of
  a back-catalogue re-render; a flag for it is a follow-up.
- A kept quote with a join spans minutes on the tape, and blocks a top-up pick anywhere inside that span (Toby, low).
- `rerun_brand_team` (the hand re-run tool) checks but doesn't top up.
- Reels-only runs: the floor applies to a full run; a named-quote run renders what it's told.
- E18 itself: after the deploy, `--reels-only` gives q04 and q05 their reels; captions need a full Phase 2 run or a
  captions-only path (none yet).
