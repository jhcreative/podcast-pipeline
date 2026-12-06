# ADR-0016 — Round 1 spends its compute choosing quotes; the per-quote review chain is retired

**Status:** Accepted (John, 2026-10-23) · **Recorded by:** Angela · **Built in:** R1-11

## Context

Round 1 ran four model calls on every quote set: Marcus selected, then Robert (voice), Dr. Joe (clinical) and Lisa
(final QA) reviewed. Since R1-10 the code keeps every quote the speaker's words (the tape check and the code's own
restore), so the reviewers no longer guard the words. Their per-quote `disclaimer`, `accuracy_note` and `lisa_note`
are printed by nothing downstream: cards, reels and the blog never read them. Robert and Dr. Joe sent two of the
three malformed replies of E25 and E18.

## Decision

John, 2026-10-23: "let's make sure we're using compute to make best guesstimate of what is most relevant to [the]
human audience out there with SEO/AEO/GEO analysis - not in reviewing or editing direct quotes 5 times. cleanup obvious
stutters and such sure, but the whole FDA analysis every time may be a bit much - we already have disclaimers and all
that on the episodes." Then: "go R1-11".

- Round 1's Brand Team is Marcus alone. He scores ten or more candidates for search, answer engines, citation and
  stopping power, and returns five plus ranked alternates.
- The code cuts stutters and fillers (a closed-class whitelist; never a negation, a number or across a sentence end).
- The full chain stays in the code as `REVIEW_CHAIN`, run by `rerun_brand_team --review-chain`.

## Consequences

- Dr. Joe's per-quote clinical gate is retired for podcast quotes. On Rockstar, Marcus's one claims rule (no line
  telling a listener to start, stop or dose a medication, or promising a cure) is the only clinical screen on a quote.
- The disclaimers that cover a quote are the episode's (the audio). Cards and reels carry none; a disclaimer on every
  blog post is BLOG-03, Proposed and not built (Toby's note, 2026-10-23).
- R1-08 (an unreviewed quote set holds Phase 2) loses its premise in Round 1 and is closed; it would come back with
  `--review-chain`.
