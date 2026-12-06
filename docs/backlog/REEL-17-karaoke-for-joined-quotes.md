# REEL-17 — Karaoke follows a joined quote to its last word

**Owner:** Roy · **Tests:** George · **Review:** Toby · **Quotes:** Lisa · **PO:** Angela
**Priority:** High: a joined quote is an editorial choice we make on purpose, and its reel loses its captions part way · **Status:** **Built** (lane `fix/reel-16-closing-music`, 2026-10-21)
**Created:** 2026-10-21 · **Raised by:** John, reviewing E35 reel 01

## Why

A **joined quote** is two passages of the same speaker put together, with what came between them cut out. It is an
editorial choice the brand team makes (cut only, never a changed word: ST-10), and the reel's audio plays it: ADR 0004
excises the interior span and concatenates the kept passages (`audio_segments`).

The karaoke doesn't follow. E35's q01 (joined; ~3:54–5:28 in the episode) rendered with no captions for the rest of
the reel after a point (John, 2026-10-21). The words come from `lookup_quote_timestamps.js`: `reconcileCleanedWords`
maps the quote's text onto the aligned words between the match's first and last word, then `remapWordsToLocal` moves
them onto the clip's timeline once the gap is cut. Where the second passage's words are lost is not yet proven; the
E35 freeze (2026-10-21) holds the transcript and the run's journal to find it.

REEL-13 is the same root seen from the length side: Phase 1 and Phase 2 measure a joined quote differently.

## Cause (proved, E35 freeze 2026-10-21)

Not the joining itself. `lookup_quote_timestamps.js` skipped any quote with `transcript_start_ms`/`end_ms` set
("already has timestamps — skipping"), and the Brand Team model has been writing whole-second guesses there against its
prompt (`brand_team_marcus.md`: set them to 0). QUOTE-01's measured placement is in `tape_check`, not these (Toby,
PR #86, corrected my first reading). Every quote of E34 (job 157, 10-13) and E35 (jobs 180, 183, 189) was skipped. So no quote was found word
by word: the reel played Phase 1's span, no interior span was excised, and the captions (from
`inject_word_timestamps.js`) covered only the quote's own words.

| Quote | Words in the quote | Words in the reel's audio |
|---|---|---|
| E35 q01 (joined) | 125 | 250 |
| E35 q03 (joined) | 139 | 276 |
| E35 q05 | 104 | 174 |

q01's text ends at "…a place to go."; the reel ran on past it (John: "should stop at about 01:27"). E34's reels
(no joins) carry the same extra speech at their edges. **The fix:** with word timing, lookup always finds the quote word
by word, inside `tape_check`'s span ±2 s (never the guess: on E35 q03 the guess would have cut 10–20 s off the end);
else the episode; a quote not found at all isn't rendered and the reason is named.
`reels/reel17_phase1_span.test.mjs` (both shapes, through the real CLI) fails on the old code.

## Acceptance criteria

1. **Evidence first.** From the E35 freeze, replay `lookup_quote_timestamps.js` for q01 offline (transcript + quotes,
   no audio): the last word that gets a caption, where the passages join, and the excised spans. Roy names the
   cause in this story before any fix.
2. **Every word of the quote is captioned**, in order, on the reel's own timeline: words of the second passage start
   after the cut, never inside it, never past the clip's end.
3. **A quote whose captions can't be placed fails loudly**: Phase 2 stops that reel with an alert naming the quote and
   the first word without a time, rather than rendering a reel whose captions stop.
4. **Tests:** E35 q01 as a fixture (aligned words + quote text, no audio): every word captioned, the last at the reel's
   last spoken word. A synthetic joined quote with a 20 s gap. Each fails against today's code.
5. **Local gate green.** Linux rehearsal (`scripts/rehearse-render-linux.sh`) passes.

## Open questions

| # | Question | Angela's recommendation | Answer |
|---|---|---|---|
| Q1 | Until this ships, should Phase 1 hold joined quotes out of reels (still in the blog and cards)? | No: render them, and let AC-3's alert catch a reel that would lose its captions. | |
| Q2 | Does the reel show the join (a beat of silence, a caption page wipe) or run straight through? | A page wipe at the join, no added silence: the cut is the brand team's, the reel shouldn't hide it. | |

## Follow-ups from Toby's review (PR #86, not in the fix)

1. **Caption files by reel, not position** (`publish_finalize.py:1349`): `enumerate(reel_mp4s, 1)` names
   `reel_{idx}_captions.md` by position; with a reel missing (`reel_candidate: false`, or a lookup skip) the captions
   shift onto the wrong reels. Take NN from the mp4's name and key the captions by quote index.
2. **Tell John about a skipped reel:** `run_ledger.anomaly` and a standup line ("reel NN not rendered: <reason>")
   whenever a quote carries `reel_skip_reason`. Today it is only in the worker's log.
3. **Test the head search against a repeated opener / false start** inside the span (it takes the first match from
   the span's start, maxGap 6).
4. **Phase 1 should zero the model's `transcript_*_ms`**, so the prompt's contract holds and nothing reads a guess.
