# R1-09 — A re-run keeps its guest; an unparsed Brand Team reply says where it broke

**Dev:** Roy · **Review:** Toby · **PO:** Angela · **Raised by:** E25 from scratch, job 198 (2026-10-22)
**Status:** In review (PR on `fix/guest-match-rerun`)

## What happened

E25 was re-run from the published audio (John: reels and cards on the current code). Round 1 transcribed, picked five
quotes of the guest's, passed every one through the ST-10 check, then failed at the guest gate:
*"none of the 5 selected quotes feature the guest ('Angela Marchetti, PhD'); they are all the host."*
The host's intro names the guest's colleague in full. The form lookup's full-name rule heard the colleague, not the
guest (her name isn't said in full), and returned the colleague. The schedule entry already named the real guest.

Then `rerun_brand_team` failed twice on Dr. Joe's step: "non-JSON", 4 tries of 4. The log keeps the first 200
characters of the reply, and those were valid JSON, so the cause can't be seen.

## Acceptance criteria

1. A re-run (reprocess mode) whose schedule entry names a guest by a full name (two words or more, not the host)
   uses that guest. The form supplies her email and bio when it has a row with her name; the schedule's email is
   kept when the form has none. A form outage loses the bio, never the guest.
2. A new episode, or a re-run whose entry names no one (empty, one word, a placeholder, the host), is matched from the
   intro exactly as before.
3. A Brand Team reply that doesn't parse logs the parse error, its character position, the reply's size and the
   160 characters around the break. The ledger records `brand_team_unparsed` with position and size only, never
   the words.
4. Tests: invented names only (FIX-01). The E25 shape (colleague named in full, guest not) is a test.

## Not in this story

- The full-name rule still ignores the guests other episodes already used. A returning guest named in full must keep
  matching; changing that needs its own look.
- A re-run still writes a newly generated episode title to the schedule. Keeping a published episode's title on a
  re-run is John's call (ADR-0009: apple_summary's title wins); for E25 the published apple_summary.md was restored
  by hand.
- Fixing Dr. Joe's reply itself: that needs the diagnosis AC 3 makes possible.

## Toby's review (2026-10-22): approved with conditions, all met

- C1: the AC 3 test now reads the ledger (RUN_LOG_PATH in a temp dir): position and size exact, no reply words.
- C2: each re-run outcome has its own ledger rule: `re-run guest, found in the form` / `not in the form (no bio)` /
  `form unavailable (no bio)`.
- A hand-typed placeholder ("Special Guest", "Guest TBD"), the co-host, or a pair ("Heather & John") is never a
  known guest. `CO_HOSTS` moved to host_identity (content_gates re-exports it), so guest_form has no cycle.
- **Operator note:** the schedule's guest now wins on a re-run, so a wrong guest in `publication_schedule.json`
  sticks. To correct one, hand-edit `guest_name` (and `guest_email`) in the entry before re-running (PP-11).
- Open, John's call: when the form and the schedule disagree on her email, the form wins today (as before). The
  schedule is the hand-edited record; flipping it is one line.
