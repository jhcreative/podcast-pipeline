# OBS-04 — A failure that can't change on retry fails once and alerts, not five times

**Owner:** Roy · **Tests:** George · **Review:** Toby · **Ops:** Oliver · **PO:** Angela
**Priority:** Medium: E35 job 183 spent ~3 hours of backoff and five full Phase 2 runs on the same exec refusal · **Status:** **Proposed** (Angela, 2026-10-20)
**Created:** 2026-10-20 · **Raised by:** the team, from job 183

## Why

Job 183 failed at step 10 on attempts 1–5 with the identical error (`ffmpeg compose body failed`, an E2BIG exec
refusal, REEL-14). Each attempt re-ran steps 1–9 (~13 min) before failing; the backoff stretched it to the evening.
A refused exec, a spec-verification failure or a schema error will fail the same way every time.

## Acceptance criteria

1. `render_reel.js` exit codes 1 (missing input), 4 (output validation) and 5 (schema), and an exit 2 whose text names
   an exec error (`E2BIG`, `ENOENT`) or the oversized-argument refusal, raise `PermanentFailure` in Phase 2: one alert
   naming the step and the cause, no retry.
2. A signal (`killed by SIGKILL`: memory) and anything unrecognised keep today's retries.
3. **Tests:** each class → permanent or retried, as above. Fails against today's code.
4. **Local gate green.**

## Open questions

| # | Question | Angela's recommendation | Answer |
|---|---|---|---|
| Q1 | Should a SIGKILL also stop after one retry, since the same episode will OOM again? | One retry, then permanent with the memory figures (OBS-03's watch line). | |
