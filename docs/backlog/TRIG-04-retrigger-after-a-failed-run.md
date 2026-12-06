# TRIG-04 — Re-adding an image after a failed Phase 2 says what happened, never nothing

**Owner:** Roy · **Tests:** George · **Review:** Toby · **PO:** Angela
**Priority:** Medium: the push-through script's own advice ("re-add one image") silently did nothing · **Status:** **Proposed** (Angela, 2026-10-20)
**Created:** 2026-10-20 · **Raised by:** John, during E35

## Why

The visuals trigger's dedup key is `visuals:E{N}:{tile id}:{reel id}` (`clients/drive_changes.py`). Moving an image
out and back, or restoring it from trash, keeps its Drive id, so the key matches the earlier job and `db.enqueue`
returns that job's id, failed or not. The log still says "PUBLISH_FINALIZE job N (visuals trigger)". Only a fresh
upload (a new id) starts Phase 2 again.

## Acceptance criteria

1. When the key's existing job is `failed`, the trigger enqueues a new run (the images are the operator's "go again"),
   at most once per drain, and logs "re-run after failed job N".
2. When it is `pending`, `running` or `done`, nothing is enqueued and the log says "already job N (status)".
3. `enqueue_dedup`'s `inserted` flag drives the log; the visuals trigger stops logging a suppressed duplicate as new.
4. **Tests:** failed → one new job; done/running → none, logged as such. Fails against today's code.
5. **Local gate green.**

## Open questions

| # | Question | Angela's recommendation | Answer |
|---|---|---|---|
| Q1 | Should a failed run re-trigger on ANY change in the folder, or only an image change? | Only an image (tile or reel) change: a quotes.json edit shouldn't start a render by itself. | |
