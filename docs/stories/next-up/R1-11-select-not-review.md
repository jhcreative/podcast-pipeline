# R1-11 — The compute goes into choosing quotes, not reviewing them

**Dev:** Roy · **Review:** Toby · **PO:** Angela · **Raised by:** John (2026-10-23)
**Status:** In review (PR on `feat/r1-11-select-not-review`); Toby: changes needed (#1–#10), all fixed · Decision: ADR-0016

## Why

John, 2026-10-23: "let's make sure we're using compute to make best guesstimate of what is most relevant to [the]
human audience out there with SEO/AEO/GEO analysis - not in reviewing or editing direct quotes 5 times. cleanup obvious
stutters and such sure, but the whole FDA analysis every time may be a bit much - we already have disclaimers and all
that on the episodes". Then: "go R1-11".

What the review chain cost and bought: Robert, Dr. Joe and Lisa read every quote after Marcus (three 16k-token
calls an episode, plus retries). Their per-quote `disclaimer`, `accuracy_note` and `lisa_note` are printed by nothing
downstream (cards, reels, blog: checked 2026-10-23). Robert and Dr. Joe sent two of the three malformed replies of
E25/E18. Since R1-10 the code keeps every quote verbatim, so the review chain no longer guards the words.

## Acceptance criteria

1. Round 1's Brand Team is Marcus alone (`_BRAND_TEAM_MEMBERS`). The full chain is kept as `REVIEW_CHAIN`, and its
   tests run on it; a reviewer comes back by naming it. Lisa's restore-or-swap pass stays as the fallback for a quote
   the code can't restore.
2. Marcus spends the compute on choosing: ten or more candidates, each scored 1–5 for search (SEO), answering a real
   question on its own (AEO), being the line an answer engine would quote and credit (GEO), and stopping a scroll;
   the five best (guest majority), each with `answers` and `scores`; the next five, ranked, as `alternates`. The one
   claims check that stays his: no line telling a listener to start, stop or dose a medication, or promising a cure.
3. Stutters and fillers are cut by the code (`quote_gate.clean_speech`): um, uh and the like (never a word in
   capitals: "the ER"), and a stutter: a closed-class word (I, it's, the, and, in …), or a phrase starting with one,
   said twice in a row. A whitelist (Toby): never a negation, a number, or across a sentence end, so "do not not",
   "her her estrogen", "what it is is", "twenty twenty" and "fifty fifty" stay. A filler's sentence end moves to the
   word before it. The tape is cleaned the same way before the check,
   so a cleaned quote is verbatim and a restore never brings an "um" back. Cuts only: ST-10 holds.
4. The top-up spends Marcus's alternates first (no new selection; outside TOP_UP_TRIES; guest alternates first when
   the kept set isn't guest-majority), then asks him again.
5. Disclaimers stay on the episodes; quotes no longer carry their own.
6. Tests: `tests/test_r1_11_select_not_review.py`; invented names only (FIX-01).

## Not in this story

- `rerun_brand_team` re-runs Marcus alone; `--review-chain` runs the full chain, and only then does a reviewer's skip
  stop the upload. R1-08 is closed (ADR-0016).
- Cards and reels carry no disclaimer, and BLOG-03 (one on every blog post) is Proposed: the episode's audio is the
  disclaimer (ADR-0016).
- "body, uh, knows" keeps one comma ("body, knows"): the transcript's punctuation can't tell a clause from a pause.
- The reel audio still holds the stutter the caption leaves out (a cut, as any cut is today).
