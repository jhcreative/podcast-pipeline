# OBS-05 — The card calls carry their episode and job in the ledger

**Owner:** Roy · **Tests:** George · **Review:** Toby · **PO:** Angela
**Priority:** High, next after E18's details (John, 2026-10-26) · **Status:** **Ready**
**Raised by:** John, 2026-10-26: *"add episode tracking to cards"* · **Related:** OBS-01 (the ledger), OBS-02 (no
caught failure recorded as ok)

---

## Why

The cost review of 2026-10-26 (`rockstar-podcast-evaldata/cost-ledger-review-2026-10-26.md`) found 27 model calls,
$0.28, with no episode and no job: every `card_captions` and `cover_titles` call. The card step runs its stages as
subprocesses (`card_step.py:69-82`, `_run`), and the ledger's job, episode and run kind live in `contextvars`
(`run_ledger.py:61-73`), which a child process doesn't inherit. So E18's cards-only job 212 shows $0 spent, which
isn't true, and the per-episode cost of the cards is unknown for every episode.

## Scope

1. `card_step._run` passes the bound job, episode and run kind to the child in its environment
   (`RUN_LEDGER_JOB_ID`, `RUN_LEDGER_EPISODE`, `RUN_LEDGER_RUN_KIND`).
2. `run_ledger` reads those as its defaults when nothing has been bound in the process, so the card modules need no
   change of their own. A hand run of `make_captions` (no environment) records `run_kind: manual` as today.
3. Any other subprocess that makes model calls is found and given the same (a `grep` for `subprocess` beside
   `run_ledger.create`), listed here.

## Acceptance criteria

1. A cards-only run's `card_captions` and `cover_titles` lines carry its `job_id`, `episode` and `run_kind`. *Test:*
   `card_step` with a fake child that writes one ledger line; the line carries the parent's binding.
2. `ledger_summary E<N>` shows the card calls in the episode's spend. The next live episode's cards are on its total.
3. A process with nothing bound and no environment records what it does today (no new failure, no wrong episode).

## Not in this story

- Backfilling the 27 existing lines: their episodes can be read off the timestamps by hand if ever needed.
