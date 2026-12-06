// REEL-17 — a quote Phase 1 already timed is still found word by word when word timing exists.
//
// Run:  node --test reels/reel17_phase1_span.test.mjs
//
// E34 and E35 (journal, 2026-10-13 and 2026-10-20/21): lookup printed "already has timestamps — skipping" for every
// quote, because the Brand Team model wrote whole-second guesses into transcript_*_ms (its prompt says 0). So no quote
// was found word by word: the reel played the guess (E35 q01: 250 words of audio for a 125-word quote; q05: 174 for 104), a joined quote kept
// the talk cut out between its passages, and the karaoke covered only the quote's words. These fixtures are those
// shapes, run through the real CLI: no audio, a hand-built word-aligned transcript.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const LOOKUP = path.join(path.dirname(fileURLToPath(import.meta.url)), 'lookup_quote_timestamps.js');

// One word every 0.4 s from t0; returns [{word, start, end}] in seconds, as WhisperX's aligned words are.
function speak(text, t0) {
  return text.split(' ').map((w, i) => ({ word: w, start: t0 + i * 0.4, end: t0 + i * 0.4 + 0.3 }));
}

function run(words, quote) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'reel17-'));
  const last = words[words.length - 1].end;
  fs.writeFileSync(path.join(dir, 'transcript_fast.json'),
    JSON.stringify({ segments: [{ start: 0, end: last, text: words.map(w => w.word).join(' '), speaker: 'G' }] }));
  fs.writeFileSync(path.join(dir, 'transcript_aligned.json'), JSON.stringify({ words, align_model: 'test' }));
  fs.writeFileSync(path.join(dir, 'quotes.json'), JSON.stringify({ quotes: [quote] }));
  const r = spawnSync('node', [LOOKUP, '--quotes', path.join(dir, 'quotes.json'),
    '--transcript', path.join(dir, 'transcript_fast.json'), '--aligned', path.join(dir, 'transcript_aligned.json')],
  { encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  return { q: JSON.parse(fs.readFileSync(path.join(dir, "quotes.json"), "utf8")).quotes[0], out: r.stdout + r.stderr };
}

const BEFORE = 'so we were talking about the gym earlier and that reminds me of something';
const QUOTE = 'muscle is the organ of longevity because every rep you do tells your body to keep the metabolic machinery running';
const AFTER = 'and that is why I keep telling people about the research we have been doing lately';

test('a Phase 1 span wider than the quote: the clip is the quote, captioned word for word', () => {
  const words = [...speak(BEFORE, 10), ...speak(QUOTE, 16), ...speak(AFTER, 26)];
  const quoteWords = words.slice(BEFORE.split(' ').length, BEFORE.split(' ').length + QUOTE.split(' ').length);
  // The model's whole-second guess around it; Phase 1's measured place (segment bounds) in tape_check.
  const { q, out } = run(words, { id: 'q05', text: QUOTE, transcript_start_ms: 10000, transcript_end_ms: 33000,
    tape_check: { start_ms: 10000, end_ms: 33000 } });
  assert.doesNotMatch(out, /already has timestamps/);
  assert.equal(q.transcript_start_ms, Math.round(quoteWords[0].start * 1000));
  assert.equal(q.transcript_end_ms, Math.round(quoteWords[quoteWords.length - 1].end * 1000));
  assert.equal(q.words_source, 'aligned');
  assert.equal(q.words.length, QUOTE.split(' ').length);
});

test('a joined quote: the talk between its passages is cut, and every word of both passages is captioned', () => {
  const A = 'strength training is not optional for women in midlife it is the foundation of everything else we do';
  const TANGENT = Array.from({ length: 40 }, (_, i) => ['and', 'my', 'sister', 'always', 'says', 'something', 'funny',
    'about', 'that', 'whenever', 'we', 'go', 'hiking', 'together'][i % 14]).join(' ');
  const B = 'when you lift heavy things your bones respond by getting denser and your insulin works better';
  const words = [...speak(A, 100), ...speak(TANGENT, 108), ...speak(B, 125)];
  const { q, out } = run(words, { id: 'q01', text: `${A} ${B}`, transcript_start_ms: 99000, transcript_end_ms: 134000,
    tape_check: { start_ms: 99000, end_ms: 134000 } });
  assert.doesNotMatch(out, /already has timestamps/);
  assert.ok(Array.isArray(q.audio_segments) && q.audio_segments.length === 2, JSON.stringify(q.audio_segments));
  const cutFrom = q.audio_segments[0].end_ms, cutTo = q.audio_segments[1].start_ms;
  // the tangent runs 108.0 s (first word) to 123.9 s (last word ends): the cut is exactly it
  assert.ok(cutFrom <= 108000 && cutTo >= 123900, `cut [${cutFrom}, ${cutTo}] must cover the tangent`);
  assert.equal(q.words.length, `${A} ${B}`.split(' ').length, 'every word of both passages is captioned');
  assert.equal(q.words_timeline, 'local');
  const lastWord = q.words[q.words.length - 1];
  const keptMs = q.audio_segments.reduce((s, g) => s + (g.end_ms - g.start_ms), 0);
  assert.ok(lastWord.end_ms <= keptMs, `last caption ${lastWord.end_ms} ms is inside the ${keptMs} ms clip`);
});

// Toby, PR #86: the cases the first two don't reach.
const quoteSpan = (words, offset, n) => [words[offset], words[offset + n - 1]];

test("the model's guess ends early (E35 q03 shape): tape_check's span is searched, the quote ends on its last word", () => {
  const words = [...speak(BEFORE, 10), ...speak(QUOTE, 16), ...speak(AFTER, 26)];
  const [, last] = quoteSpan(words, BEFORE.split(' ').length, QUOTE.split(' ').length);
  // guess: 14–20 s, cuts the quote's back half off; tape_check: the segment, 15–34 s.
  const { q } = run(words, { id: 'q03', text: QUOTE, transcript_start_ms: 14000, transcript_end_ms: 20000,
    tape_check: { start_ms: 15000, end_ms: 34000 } });
  assert.equal(q.transcript_end_ms, Math.round(last.end * 1000));
});

test('no tape_check: a wrong guess is ignored and the episode is searched', () => {
  const words = [...speak(BEFORE, 10), ...speak(QUOTE, 16), ...speak(AFTER, 26)];
  const [first] = quoteSpan(words, BEFORE.split(' ').length, QUOTE.split(' ').length);
  const { q } = run(words, { id: 'q02', text: QUOTE, transcript_start_ms: 30000, transcript_end_ms: 36000 });
  assert.equal(q.transcript_start_ms, Math.round(first.start * 1000));
  assert.equal(q.words.length, QUOTE.split(' ').length);
});

test("a quote outside tape_check's span is found by searching the episode, and says so", () => {
  const words = [...speak(BEFORE, 10), ...speak(QUOTE, 16), ...speak(AFTER, 26)];
  const [first] = quoteSpan(words, BEFORE.split(' ').length, QUOTE.split(' ').length);
  const { q, out } = run(words, { id: 'q04', text: QUOTE, tape_check: { start_ms: 26000, end_ms: 33000 } });
  assert.equal(q.transcript_start_ms, Math.round(first.start * 1000));
  assert.match(out + '', /not found inside Phase 1's span|searching the episode/);
});

test('a quote not in the words at all is not rendered: times cleared, the reason named', () => {
  const words = [...speak(BEFORE, 10), ...speak(AFTER, 26)];
  const { q } = run(words, { id: 'q05', text: QUOTE, transcript_start_ms: 10000, transcript_end_ms: 33000,
    tape_check: { start_ms: 10000, end_ms: 33000 } });
  assert.equal(q.transcript_start_ms, 0);
  assert.match(q.reel_skip_reason || '', /could not find the quote's words/);
});

test('a tail phrase repeated later in the span does not stretch the window', () => {
  const Q = 'every rep you do tells your body to keep the metabolic machinery running';
  const LATER = 'we talked about a lot today but really it is about keeping the metabolic machinery running';
  const words = [...speak(Q, 100), ...speak(LATER, 110)];
  const last = words[Q.split(' ').length - 1];
  const { q } = run(words, { id: 'q01', text: Q, tape_check: { start_ms: 99000, end_ms: 128000 } });
  assert.equal(q.transcript_end_ms, Math.round(last.end * 1000));
});

test('a quote lookup could not find is never rendered, even when its reel is named (a per-quote run)', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'reel17-named-'));
  const brand = path.join(dir, 'brand');
  const repoBrand = path.join(path.dirname(LOOKUP), '..', 'BrandAssets');
  fs.mkdirSync(path.join(brand, 'fonts', 'ibm-plex'), { recursive: true });
  fs.copyFileSync(path.join(repoBrand, 'brand_colors.json'), path.join(brand, 'brand_colors.json'));
  fs.copyFileSync(path.join(repoBrand, 'fonts', 'ibm-plex', 'IBMPlexSans-SemiBold.ttf'),
    path.join(brand, 'fonts', 'ibm-plex', 'IBMPlexSans-SemiBold.ttf'));
  // existence is all the input checks need: the refusal comes before any ffmpeg
  for (const f of ['a.m4a', 'bg.jpg']) fs.writeFileSync(path.join(dir, f), '');
  fs.writeFileSync(path.join(brand, 'reel_closing_sequence.mp4'), '');
  const quote = { index: 2, id: 'q02', topic: 't', topic_slug: 't', quote_text_clean: 'x', words: [],
    transcript_start_ms: 0, transcript_end_ms: 0, reel_skip_reason: "lookup could not find the quote's words (score 0.10)" };
  fs.writeFileSync(path.join(dir, 'quotes.json'), JSON.stringify({ episode: { number: 0, slug: 'x' }, quotes: [quote] }));
  const r = spawnSync('node', [path.join(path.dirname(LOOKUP), 'render_reel.js'), '--quotes-json', path.join(dir, 'quotes.json'),
    '--audio', path.join(dir, 'a.m4a'), '--background', path.join(dir, 'bg.jpg'), '--output-dir', path.join(dir, 'reels'),
    '--brand-assets-dir', brand, '--reel', '02'], { encoding: 'utf8', env: { ...process.env, FFMPEG_BIN: '/usr/bin/true' } });
  assert.equal(r.status, 5, r.stdout + r.stderr);
  assert.match(r.stderr, /--reel 02 not rendered: lookup could not find/);
  assert.ok(!fs.existsSync(path.join(dir, 'reels', 'reel_02_t.mp4')));
});
