# JOBS-01 — a job's payload is a dict, encoded once

**Status:** Done (PR #79) · **Created:** 2026-10-14 · **Raised by:** Roy, after the E6 freeze stopped at step 3

## What happened
Jobs 23 and 24 (PUBLISH_FINALIZE, `e26`, 2026-05-28 21:09 and 21:18 UTC) hold a payload JSON-encoded twice: it
reads back as a string. Both failed four attempts with `AttributeError: 'str' object has no attribute 'get'`. On
2026-10-14 the freeze's episode match read them the same way and stopped E6's freeze.

## Root cause
A hand insert. No code in git at the time enqueued a Gmail PUBLISH_FINALIZE (the 2026-05-27 webhook enqueued
ROUND_1 only), the episode id is lower-case, and the inner keys are the later webhook's shape. Every producer today
passes a dict. `rockstar/service/db.enqueue` accepted anything and encoded it again.

## Fix
- `rockstar/service/db.enqueue` / `enqueue_dedup` refuse a payload that isn't a dict (TypeError, nothing written); None stays `{}`.
- `rockstar/service/worker._dispatch` names a non-object payload instead of failing deep inside a job.
- `freeze-episode.sh` decodes a twice-encoded payload; anything not an object matches no episode.
- Tests: `test_enqueue_refuses_a_payload_that_is_not_a_dict`; freeze rows (JSON twice, a bare string, a list).

The two rows stay as they are: failed history, read correctly now.
