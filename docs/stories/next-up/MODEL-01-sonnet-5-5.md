# MODEL-01 — Every call moves to Sonnet 5.5

**Owner:** Roy · **Measure:** George · **Review:** Toby · **Words:** Lisa · **PO:** Angela
**Priority:** High, next after E18's details (John, 2026-10-26) · **Status:** **Ready**
**Raised by:** John, 2026-10-26: *"update to sonnet5.5"* · **Related:** EVAL-02 (proposed: model choice by
measurement), OBS-01 (the ledger prices both models), CACHE-01 (ship together: both change what a call costs)

---

## Why

Every one of the pipeline's 239 ledgered model calls (2026-10-11 to 10-25, $13.50) ran on `claude-sonnet-4-6`
(`anthropic_client.py:46`, decision D-5 of 2026-05-21). Sonnet 5.5 (`claude-sonnet-5-5`) is the current Sonnet, and
its price is lower on every line of the ledger's price table (`run_ledger.py:51-52`): input $2 vs $3, output $10 vs
$15, cache read $0.10 vs $0.30 per MTok. At the same token counts, the 10-11 to 10-25 spend would have been about a
third lower.

John decides the move; EVAL-02's measured comparison of every model per call site stays proposed for later. This
story checks that the move breaks nothing, and measures what it changed.

## Scope

1. `_MODEL = "claude-sonnet-5-5"`; the module docstring's D-5 line says what changed, when, and why (John's
   decision, this story).
2. Before switching, check every request parameter the client sends (`max_tokens`, `temperature`, `system` blocks,
   `cache_control`, stop handling) against the current API docs for Sonnet 5.5 (the `claude-api` skill). A parameter
   the new model treats differently is fixed in this story, not found on the box.
3. Tests that pin `claude-sonnet-4-6` as *the model in use* move to `_MODEL`; tests that use it as a fixture of an old
   ledger line keep it (the price table keeps both rows).
4. One episode before/after: the ledger's spend, retries and `stop_reason` per call site, and a Lisa read of the
   five quotes, the summary, the title and the captions against the same episode on 4.6 (E18's run 2 is the 4.6
   baseline). Pasted here.

## Acceptance criteria

1. Every `run_ledger.create` call records `model: claude-sonnet-5-5` and a priced `cost_usd`. *Test:* the OBS-01
   ledger test with a fake client asserts the model sent.
2. No parameter the client sends is rejected or ignored by Sonnet 5.5 (scope 2, listed here with the docs page).
3. The first live episode on 5.5: no malformed-JSON retries above the 4.6 baseline; `max_tokens` stops are zero;
   spend per episode is shown next to E18's $0.60 (Round 1) and $0.31 (Phase 2).
4. Lisa's read: the quotes are still the speaker's words (the code's tape check passes, as on 4.6), and no caption or
   summary breaks the canon (PQ-5b, PQ-5c, claims). A regression means rolling back, which is a revert of one line.

## Not in this story

- Haiku for the cheap call sites (titles, cover titles): EVAL-02's measurement.
- The cache fix: CACHE-01, shipped beside this one.
