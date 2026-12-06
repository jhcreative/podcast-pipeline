# R1-08 — An unreviewed quote set alerts John and holds Phase 2

**Owner:** Roy · **Tests:** George · **Review:** Toby · **Clinical:** Joe · **PO:** Angela
**Priority:** High: on Rockstar, an unreviewed health claim can reach a reel · **Status:** **Closed** (Angela, 2026-10-23: R1-11 / ADR-0016 retired the per-quote review chain in Round 1, so there is no reviewer to skip; it returns only with `rerun_brand_team --review-chain`)
**Created:** 2026-10-19 · **Raised by:** the team, watching E35 (the first episode on the remodelled code, OVH box)

## Why

E35's Round 1 (2026-10-19, 18:50–19:46 UTC) closed with `brand_team.skipped: ["brand_team_dr_joe"]`: Joe's step
returned non-JSON twice and the chain carried on without the clinical review. Round 1 did what R1-03 asks of it:
it logged the skip, marked a ledger anomaly and prepended a standup line naming the re-run command
(`jobs/round_1.py:920`). Nobody saw any of it. `standup.md` lives in `state/` on the box; no alert went out, and
the quotes uploaded to Drive like any other set. We found it only because the team read `quotes.json` by hand.

The next step was John adding the tile and reel images, which is the Phase 2 trigger (TRIG-02,
`clients/drive_changes.py:_maybe_resume_publish_finalize`). Its guards check the schedule status and the two images,
not the review. With the skip unseen, Phase 2 would have built reels and cards from quotes no clinician read.
Run again, `rerun_brand_team --episode 35` let Joe through on the retry and raised three claims (q01 umbrella
insulin claim, q03 creatine onset, q05 spinal loading) that Lisa answered with disclaimers.

`rerun_brand_team` already refuses to let an unreviewed set replace a reviewed one (`tools/rerun_brand_team.py:144`,
`REVIEWERS = (dr_joe, lisa)`). Round 1 should hold the same line.

## Acceptance criteria

1. **One alert.** When a reviewer in `REVIEWERS` (Joe, Lisa) is in `brand_team.skipped`, or Joe is in
   `reviewer_dropped`, Round 1 sends one `send_pipeline_alert`: subject `E{N}: Round 1 — quotes not reviewed by
   {names}`, body naming the members and the exact re-run line for John's Mac (BOX-01's form, `bash -c`, run as
   `rockstar`, `.env` loaded, no `--enqueue`).
2. **The set is marked.** `quotes.json` carries `brand_team.unreviewed: [members]`, and the schedule entry gets
   `quotes_unreviewed: true`. Round 1 still uploads its files: the transcript and summary are good work.
3. **Phase 2 holds.** The visuals trigger does not enqueue `PUBLISH_FINALIZE` for an entry with
   `quotes_unreviewed: true`; it logs once and, the first time, sends one alert ("images are in; quotes still need
   the review"). `reprocess_episode.py` refuses too, unless `--allow-unreviewed` is passed (John's explicit call).
4. **A clean rerun clears it.** A `rerun_brand_team` run where every reviewer ran sets `quotes_unreviewed: false`,
   and, if the folder already holds the tile and reel, says so and prints the enqueue line (it does not enqueue).
5. **One list.** `REVIEWERS` lives in one place and is imported by Round 1, the trigger and the rerun tool; the
   anthropic client's `_REVIEWERS` (Robert, Joe: who flags) keeps its own meaning and name.
6. **Tests:** Round 1 with Joe skipped → one alert, the mark on both files, the files uploaded; the trigger with
   tile + reel and the mark → no job; the rerun with all reviewers → mark cleared. Each fails against today's code.
7. **Local gate green** (`scripts/check.sh`).

## Open questions

| # | Question | Angela's recommendation | Answer |
|---|---|---|---|
| Q1 | Should a Robert skip (voice review) hold Phase 2 too? | No: voice, not claims. Standup line plus the alert, no hold. | |
| Q2 | Should Round 1 retry the whole chain once before marking? | No: R1-03's retry is per step; a second chain doubles the cost for the same model. | |

## Evidence

- `~/jhc/curation/rockstar-podcast-evaldata/e35-2026-10-19/STATUS.md`, the run's timings and decisions.
- E35 Drive folder: the first `quotes.json` (Round 1, skipped) in Drive's trash since the 21:14 UTC rerun.
