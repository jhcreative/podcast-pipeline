# RESET-01 — A reset holds Phase 2 until a person releases it

**Owner:** Roy · **Box:** Oliver · **Tests:** George · **Review:** Toby · **PO:** Angela
**Priority:** High: a reset episode's Phase 2 started by itself and rendered reels from quotes nobody had read
**Status:** **Proposed** (Angela, 2026-10-13), from eval round 2
**Parent:** the freeze and reset scripts (`scripts/freeze-episode.sh`, `scripts/reset-episode.sh`, `tools/drive_reset.py`); TRIG-02 (visuals start Phase 2)

## What happened (E6, 2026-10-12)

`reset-episode.sh` keeps an episode's images (by design: they're John's) and told John that Phase 2 **would not start by
itself**. It reasoned from the old `visuals:` dedup key in the frozen job rows. After the re-run's Round 1 uploaded its files
into the folder, the visuals trigger saw "images present, schedule entry reopened" and queued Phase 2 (job 151, trigger
`visuals`).

That Phase 2 ran before the quote read and before the Lisa fix. It rendered reels and cards from a set Lisa never reviewed,
with two quotes marked `listen` that nobody had heard. Nothing was posted (the reels sat in Drive), but nothing stopped it
either.

## The rule

After a reset, Phase 2 starts only when John releases it: he drops the visuals, or runs `reprocess_episode.py`. Never as a
side effect of Round 1 writing into the folder.

## Acceptance criteria (draft)

1. `reset-episode.sh` leaves the episode **held**: a `phase2_hold` flag on its schedule entry (with who and when), which the
   visuals trigger reads and refuses. The standup says "E<N> held after reset: drop the visuals again, or run reprocess, to
   start Phase 2".
2. Releasing it is explicit:
   - John drops (or re-drops) a visual. The trigger sees a **new** file id, newer than the hold, clears the flag and starts.
   - Or `reprocess_episode.py`, which clears the flag.
3. `drive_reset.phase2_start`'s message is computed from the hold and the trigger's real rule, not from the frozen job
   rows' dedup key. A test plays both paths: the images kept and Round 1 writing into the folder starts nothing; a new
   visual starts Phase 2.
4. The same hold is offered without a reset (`hold-phase2.sh E<N>`), for any episode John wants to review before it renders.

## Open questions

| # | Question | Recommendation | Answer |
|---|---|---|---|
| Q1 | Hold by a schedule flag, or by moving the images aside in the reset? | The flag: John's images stay where he put them, and the release is one visible step | |
