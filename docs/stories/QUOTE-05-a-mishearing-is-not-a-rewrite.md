# QUOTE-05 — A word that sounds like the tape's is a mishearing to rule on, never something to "restore"

**Owner:** Roy · **Tests:** George · **Review:** Toby · **Words:** Lisa · **PO:** Angela
**Priority:** High: it puts the transcript's mistakes into quotes, which is the opposite of what QUOTE-01 is for
**Status:** **Proposed** (Angela, 2026-10-13), from eval round 2
**Parent:** QUOTE-01 (`quote_tape.py`, `quote_gate.py`)

## What happened (E6's brand-team re-run, 2026-10-13)

The quote check measures every quote against the **fast transcript**. The fast transcript mishears, and the brand
team, reading the same transcript in context, sometimes writes the word the speaker actually said. When the two words
don't share enough letters, `quote_tape` calls the brand team's word a **replacement**, so the quote is `not_verbatim`.
Lisa's restore pass is then asked to put back the speaker's words, and the only "words" it can see are the
transcript's. So it put the **mishearing** into the quote.

- One quote now carries a transcript error in place of the word the brand team had (a short everyday word heard as
  another, the kind of pair only an ear can settle).
- Another lost a medical term the transcript had split into three wrong words.

Both are now quotes that aren't what the guest said. QUOTE-01 exists to stop exactly that.

## The rule

The transcript is evidence, never the last word. The recording is (QUOTE-01's own note). So:

1. **A replacement that sounds like the tape's words is a mishearing, not a rewrite.** It goes to `listen` ("mishear to
   rule on: tape X → quote Y"), keeps the brand team's word, and never goes to the restore pass. "Sounds like" is decided
   by a phonetic key (Metaphone or similar, hand-rolled or a small vetted dependency, Toby's call), plus the existing
   letter-ratio check. Several tape words can be one quote word, as when the transcript splits a term.
2. **The restore pass never writes a word the code would call a mishearing.** Its instruction says so, and the gate
   re-checks: a restored quote that swapped a sounds-alike word *toward* the tape gets the brand team's word back, as
   `listen`.
3. **A person's ruling is the fix.** A "keep with a correction" ruling (QUOTE-04's ruling record) is fed to `quote_tape`
   as an ear correction (`ear_corrections`, already supported), so the corrected word passes as `verbatim` from then on.

## Acceptance criteria (draft)

1. Fixture: the tape says a word, and the quote has a different word that sounds like it. The verdict is `listen`, the
   problems sent to Lisa don't include it, and the quote keeps its word.
2. Fixture: the tape splits one term into three words, and the quote has the term. The same result as AC 1.
3. Fixture: a real rewrite (a different word, a different sound) is still `not_verbatim` and still goes to the pass.
4. The restore pass can't move a sounds-alike word back to the tape's version (the code re-checks).
5. A recorded ear correction makes the corrected quote `verbatim`.
6. Re-measure on round 2's E6 and E13 quote sets: how many "replacements" were sounds-alike. Record the count in the
   story before the build, and after.

## Open questions

| # | Question | Recommendation | Answer |
|---|---|---|---|
| Q1 | Phonetic key: hand-rolled Metaphone, or a dependency? | Hand-rolled Double Metaphone is ~300 lines; one small vetted package is fine too (Toby) | |
| Q2 | Until this ships, should Lisa's restore pass be told to leave sounds-alike words alone? | Yes: a prompt line now, the code check with this story | |
