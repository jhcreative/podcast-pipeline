#!/usr/bin/env node

/**
 * test_clip_boundaries.js — failure matrix for the "stop counting, start finding"
 * clip-boundary logic in lookup_quote_timestamps.js.
 * v1.0 · 2026-06-22
 *
 * Born from ADR 0003 ("Reel clip boundaries frame a complete thought"). E27's
 * reels 1, 2, and 4 framed PARTIAL thoughts because the old clipper COUNTED the
 * out-point (bestI + baseLen) instead of FINDING it, and applied a blind fixed
 * lead-in that dragged in the previous sentence. Because the Brand Team CLEANS
 * quotes (removes host interjections + fillers, fixes transcription errors), the
 * cleaned `text` does not word-align to the raw transcript, so any count under- or
 * over-shoots. This matrix locks the find-based behavior against that drift.
 *
 * Each fixture is a tiny hand-built timeline (word + interpolated start/end) so the
 * assertions are exact and deterministic — no audio, no WhisperX, no network.
 *
 * The matrix (the three shapes ADR 0003 names):
 *   1. UNDERSHOOT  — cleaned text SHORTER than spoken span (dropped stutter/dup).
 *                    A forward count stops early; find must reach the real last word.
 *   2. OVERSHOOT/INTERJECTION — a host interjection sits INSIDE the raw span and was
 *                    cleaned out, so raw has MORE words than cleaned. The end must
 *                    still land on the guest's intended final word, not trail past it.
 *   3. PRIOR-THOUGHT BLEED at start — the coarse window opens early; the in-point
 *                    must anchor to the quote's first word, and the emitted lead-in
 *                    must be clamped so the clip cannot reach back into the prior word.
 *   4. REPEATED TAIL — the cleaned text repeats its own closing phrase; the end must
 *                    land on the LAST (true) occurrence, not the first echo (E27 q02).
 *
 * Zero dependencies — plain node, same loud PASS/FAIL + exit-code convention as
 * verify_reel_spec.js / test_speaker_role.js. Imports pure helpers from source.
 *
 * Usage:   node test_clip_boundaries.js
 * Exit:    0 = all cases pass · 1 = one or more failed
 */

import {
  findTimestamps, safeLeadInMs, buildTimeline, DEFAULT_LEAD_IN_MS, MIN_LEAD_IN_MS, attachSpeakers, stem,
  heardPlan, locateQuote, restoreSaid, safeTailMs, TAIL_GUARD_MS,
} from './lookup_quote_timestamps.js';

// ── fixture helpers ──────────────────────────────────────────────────────────

/**
 * Build a timeline from a list of words at a fixed cadence (ms per word),
 * mimicking buildTimeline's contiguous interpolation (prev.end === next.start).
 * Returns {timeline, indexOf(word, occurrence)} for readable assertions.
 */
function makeTimeline(words, msPerWord = 400) {
  const timeline = words.map((w, i) => ({
    word: w,
    start: (i * msPerWord) / 1000,
    end:  ((i + 1) * msPerWord) / 1000,
  }));
  return timeline;
}

let failed = 0;
function check(label, cond, detail) {
  if (cond) { console.log(`[bound] PASS  ${label}`); }
  else { failed++; console.error(`[bound] FAIL  ${label}`); if (detail) console.error(`[bound]   ✗ ${detail}`); }
}

// ── Case 1: UNDERSHOOT — cleaned shorter than spoken ─────────────────────────
// Spoken: "we will never finish the weeding when will we finish the weeding"
//         (the guest doubles "finish the weeding"). Cleaned text keeps both — but a
//         naive baseLen count from the start would stop ~6 words early, mid-clause.
// Expectation: end lands on the LAST "weeding" (the real resolution), not an early one.
(() => {
  const spoken = ('spring cleanup in my garden we will never finish the weeding ' +
                  'when will we finish the weeding and then we had tea').split(' ');
  const tl = makeTimeline(spoken);
  const cleaned = 'We will never finish the weeding. When will we finish the weeding?';
  const r = findTimestamps(cleaned, tl);
  // last "weeding" is the word immediately before "and" — index of 2nd "weeding"
  const lastThis = spoken.lastIndexOf('weeding');
  const expectedEndMs = Math.round(tl[lastThis].end * 1000);
  check('undershoot: end reaches the real last word, not a counted-short stop',
    r.end_ms === expectedEndMs,
    `expected end_ms=${expectedEndMs} (word "${spoken[lastThis]}"@${lastThis}), got ${r.end_ms}`);
  check('undershoot: end does NOT bleed into the next thought ("and then we had tea")',
    r.end_ms <= Math.round(tl[lastThis + 1].start * 1000),
    `next-word start=${Math.round(tl[lastThis+1].start*1000)}, end=${r.end_ms}`);
})();

// ── Case 2: OVERSHOOT / INTERJECTION — host words inside the raw span ─────────
// Raw span contains a host interjection ("heather were so early") that the Brand
// Team removed from the cleaned text. Cleaned therefore has FEWER words than the
// raw span between the same endpoints. The end must still land on the guest's
// intended final word ("again"), not count past it into "part of what i cover".
(() => {
  const spoken = ('felt the same as me too late to sow again heather were so early ' +
                  'we are not too late to sow again part of what i cover on').split(' ');
  const tl = makeTimeline(spoken);
  const cleaned = 'felt the same as me: too late to sow again. We are not too late to sow again.';
  const r = findTimestamps(cleaned, tl);
  const lastOver = spoken.lastIndexOf('again');
  const expectedEndMs = Math.round(tl[lastOver].end * 1000);
  check('interjection: end lands on guest final word despite cleaned-out host line',
    r.end_ms === expectedEndMs,
    `expected end_ms=${expectedEndMs} (word "${spoken[lastOver]}"@${lastOver}), got ${r.end_ms}`);
  check('interjection: end does not trail into the next thought ("part of what...")',
    r.end_ms <= Math.round(tl[lastOver + 1].start * 1000),
    `next-word start=${Math.round(tl[lastOver+1].start*1000)}, end=${r.end_ms}`);
})();

// ── Case 3: PRIOR-THOUGHT BLEED at start ─────────────────────────────────────
// The quote's true first word is preceded by an unrelated prior thought. The
// in-point must anchor to the first quote word, and safeLeadInMs must clamp so the
// clip cannot open inside the previous word. With a contiguous (gap-0) interpolated
// timeline the safe lead-in is 0; with a real gap it is the gap, capped at default.
(() => {
  const spoken = ('yes so the orchard was a midlife project for me ' +
                  'the first thing i noticed when my neighbour asked').split(' ');
  const tl = makeTimeline(spoken);
  const cleaned = 'The first thing I noticed when my neighbour asked';
  const r = findTimestamps(cleaned, tl);
  const firstIdx = spoken.indexOf('first');
  const expectedStartMs = Math.round(tl[firstIdx].start * 1000);
  check('prior-bleed: in-point anchors to the quote first word, not the prior thought',
    r.start_ms === expectedStartMs,
    `expected start_ms=${expectedStartMs} (word "first"@${firstIdx}), got ${r.start_ms}`);

  // Contiguous timeline → no gap before the first word → R1-13's floor: a small lead-in into the previous word's
  // second half, never past its midpoint (E18: a lead-in of 0 clipped first words).
  const leadContig = safeLeadInMs(tl, r.start_idx, DEFAULT_LEAD_IN_MS);
  const prevMid = (tl[r.start_idx - 1].start + tl[r.start_idx - 1].end) * 500;
  check('prior-bleed: a gap-0 start gets the floor lead-in (R1-13), not 0',
    leadContig === MIN_LEAD_IN_MS, `got leadIn=${leadContig}`);
  check('prior-bleed: the floor never reaches past the previous word\'s midpoint',
    r.start_ms - leadContig >= prevMid, `cut at ${r.start_ms - leadContig} < midpoint ${prevMid}`);
  const tiny = makeTimeline(spoken, 150);  // a 150 ms previous word: its second half is 75 ms
  const leadTiny = safeLeadInMs(tiny, firstIdx, DEFAULT_LEAD_IN_MS);
  check('prior-bleed: a short previous word caps the floor at its second half',
    leadTiny === 75, `got leadIn=${leadTiny}`);

  // Now inject a real 800ms silence gap before the first quote word and confirm
  // the lead-in is allowed up to that gap (but never past the previous word).
  const gapped = tl.map((w, i) => ({ ...w }));
  for (let i = firstIdx; i < gapped.length; i++) {
    gapped[i].start += 0.8; gapped[i].end += 0.8;     // shift the quote later by 800ms
  }
  const gap = Math.round(gapped[firstIdx].start * 1000 - gapped[firstIdx - 1].end * 1000); // 800
  const leadGapped = safeLeadInMs(gapped, firstIdx, DEFAULT_LEAD_IN_MS);
  check('prior-bleed: lead-in uses the real gap when one exists (here 800ms ≤ default)',
    leadGapped === gap, `expected leadIn=${gap}, got ${leadGapped}`);
  check('prior-bleed: lead-in never exceeds the gap to the previous word',
    leadGapped <= gap, `leadIn=${leadGapped} > gap=${gap}`);

  // And a gap larger than the default must cap at the default (the desired breath).
  const bigGap = tl.map((w, i) => ({ ...w }));
  for (let i = firstIdx; i < bigGap.length; i++) {
    bigGap[i].start += 3.0; bigGap[i].end += 3.0;     // 3s gap, > 1.5s default
  }
  const leadBig = safeLeadInMs(bigGap, firstIdx, DEFAULT_LEAD_IN_MS);
  check('prior-bleed: lead-in caps at the default even when the gap is larger',
    leadBig === DEFAULT_LEAD_IN_MS, `expected ${DEFAULT_LEAD_IN_MS}, got ${leadBig}`);
})();

// ── Case 4: tie-break — outward rounding never clips mid-clause ───────────────
// Sanity that the located end is always >= the located start and lands on a real
// word boundary (end_ms equals some word's end), proving we never stop "between"
// words or invert the span.
(() => {
  const spoken = 'if the soil is cold the seeds won t move so the beans took us two weeks'.split(' ');
  const tl = makeTimeline(spoken);
  const cleaned = 'If the soil is cold, the seeds won’t move. So the beans took us two weeks.';
  const r = findTimestamps(cleaned, tl);
  const ends = new Set(tl.map(w => Math.round(w.end * 1000)));
  check('tie-break: end_ms lands exactly on a word boundary (no mid-word stop)',
    ends.has(r.end_ms), `end_ms=${r.end_ms} not a word end`);
  check('tie-break: span is non-inverted (end >= start)',
    r.end_ms >= r.start_ms, `start=${r.start_ms} end=${r.end_ms}`);
})();

// ── Case 5 (R1-13, E18 q07): the last word misheard as its plural ────────────
// The quote ends "quiet season can be"; the aligned tape says "seasons". Every tail anchor ended on "season",
// none matched, and the counted fallback cut the reel 3 s short, mid-sentence.
(() => {
  const spoken = ('so planting these slow seeds in the cold months can pay off later but it ' +
                  'does not have to it really changes the meaning of what rest and quiet seasons can be ' +
                  'and then you can rest easy').split(' ');
  const tl = makeTimeline(spoken);
  const cleaned = 'Planting these slow seeds in the cold months can pay off later, but it does not have to. ' +
                  'It really changes the meaning of what rest and quiet season can be.';
  const r = findTimestamps(cleaned, tl);
  const beIdx = spoken.lastIndexOf('be');
  check('plural mishear: the out-point is the quote\'s last word ("be"), not a count',
    r.end_idx === beIdx, `expected end_idx=${beIdx} ("be"), got ${r.end_idx} ("${spoken[r.end_idx]}")`);
})();

// ── Case 6 (R1-13): the last significant word misheard outright ──────────────
// The tape has "reasons" where the quote has "season": no stem match. The anchor moves back one word and walks.
(() => {
  const spoken = ('it really changes uh you know the meaning of what rest and quiet reasons can be ' +
                  'and then you can rest easy').split(' ');
  const tl = makeTimeline(spoken);
  const cleaned = 'It really changes the meaning of what rest and quiet season can be.';
  const r = findTimestamps(cleaned, tl);
  const beIdx = spoken.indexOf('be');
  check('outright mishear: anchored on the words before it and walked to the last word',
    r.end_idx === beIdx, `expected end_idx=${beIdx} ("be"), got ${r.end_idx} ("${spoken[r.end_idx]}")`);
})();

// ── Case 7 (R1-13): short words never stem together ──────────────────────────
(() => {
  const spoken = 'we can see what it is and its use for us today then the rest'.split(' ');
  const tl = makeTimeline(spoken);
  const r = findTimestamps('We can see what it is and its use for us today.', tl);
  check('stems: "its"/"use"/"us" stay distinct words', spoken[r.end_idx] === 'today', `ended on "${spoken[r.end_idx]}"`);
})();

// ── Case 8 (Toby R1-13 #1): an echo with a plural never pulls the end past the quote ─
(() => {
  const spoken = 'we talk a lot about how quiet season matters right yes quiet seasons matter for everybody'.split(' ');
  const tl = makeTimeline(spoken);
  const r = findTimestamps('Quiet season matters.', tl);
  check('echo: the exact tail wins; a later plural echo is never the out-point',
    r.end_idx === spoken.indexOf('matters'), `ended on #${r.end_idx} "${spoken[r.end_idx]}"`);
})();

// ── Case 9 (Toby R1-13 #2): the walk never runs into the next speaker ───────
(() => {
  const spoken = 'it changes the meaning of what rest and quiet reasons can be host for sure you know'.split(' ');
  const tl = makeTimeline(spoken);
  const r = findTimestamps('It changes the meaning of what rest and quiet season can be for you.', tl);
  check('walk: a short word that does not match ends the walk; never "host for sure you"',
    r.end_idx <= spoken.indexOf('be'), `ended on #${r.end_idx} "${spoken[r.end_idx]}"`);
})();

// ── Case 10 (Toby R1-13 #3): no floor across a change of speaker, nor on interpolated timing ─
(() => {
  const tl = makeTimeline('so right the garden rests in winter'.split(' '), 300);
  tl.forEach((w, i) => { w.speaker = i <= 1 ? 'SPEAKER_01' : 'SPEAKER_00'; });
  const first = 2;  // "the", the guest's first word, straight after the host's "right"
  check('lead-in: no floor into another speaker\'s word (the host\'s "right")',
    safeLeadInMs(tl, first, DEFAULT_LEAD_IN_MS) === 0, `got ${safeLeadInMs(tl, first, DEFAULT_LEAD_IN_MS)}`);
  tl.forEach(w => { w.speaker = 'SPEAKER_00'; });
  check('lead-in: same speaker, aligned timing → the floor',
    safeLeadInMs(tl, first, DEFAULT_LEAD_IN_MS) === MIN_LEAD_IN_MS, `got ${safeLeadInMs(tl, first, DEFAULT_LEAD_IN_MS)}`);
  check('lead-in: interpolated timing (no real gaps) → no floor',
    safeLeadInMs(tl, first, DEFAULT_LEAD_IN_MS, false) === 0, `got ${safeLeadInMs(tl, first, DEFAULT_LEAD_IN_MS, false)}`);
  const lab = attachSpeakers(makeTimeline(['a', 'b', 'c']), [
    { start: 0, end: 0.8, speaker: 'SPEAKER_01' }, { start: 0.8, end: 1.2, speaker: 'SPEAKER_00' }]);
  check('attachSpeakers: each word takes its segment\'s label',
    lab.map(w => w.speaker).join() === 'SPEAKER_01,SPEAKER_01,SPEAKER_00', lab.map(w => w.speaker).join());
})();

// ── Case 11 (Toby R1-13 #4): the stem joins plurals and tenses, never -ss/-us/-is words ─
(() => {
  const same = [['practice', 'practices'], ['contact', 'contacts'], ['process', 'processes'], ['reach', 'reaches'],
                ['touched', 'touch']];
  const apart = [['process', 'proces'], ['focus', 'focu'], ['basis', 'basi'], ['thing', 'th']];
  check('stem: plurals and tenses meet', same.every(([a, b]) => stem(a) === stem(b)),
    same.filter(([a, b]) => stem(a) !== stem(b)).map(x => x.join('/')).join(', '));
  check('stem: -ss, -us, -is and short -ing words stay whole', apart.every(([a]) => stem(a) === a),
    apart.filter(([a]) => stem(a) !== a).map(([a]) => `${a}→${stem(a)}`).join(', '));
})();

// ── Case 12 (R1-14, E18 q04): a quote corrected on John's ear is found by what the tape heard ─
// The tape heard "restoring"; she said "rest and repair", the quote's last words. By the corrected text the end
// landed 12 s short on E18 (two words over in this fixture). The step itself (locateQuote) runs here, on word timing.
(() => {
  const spoken = ('a gardener can cut the roses in this way there is a whole method and technique and how to ' +
                  'water the bed so much that your soil naturally goes into this state of restoring so ' +
                  'that is what i mean').split(' ');
  const tl = makeTimeline(spoken);
  const text = 'A gardener can cut the roses in this way. There is a whole method and technique and how to water ' +
               'the bed so much that your soil naturally goes into this state of rest and repair.';
  const ri = spoken.indexOf('restoring');
  const old = findTimestamps(text, tl);
  check('heard: by the corrected text alone the end is wrong (the bug)', old.end_idx !== ri, `end_idx=${old.end_idx}`);
  const q = { index: 4, text, heard: [{ heard: 'state of restoring.', said: 'state of rest and repair.' }] };
  check('heard: the step finds the quote', locateQuote(q, tl, true, 0.5) === true);
  check('heard: the out-point is the tape\'s last word ("restoring")',
    q.transcript_end_ms === Math.round(tl[ri].end * 1000), `end_ms=${q.transcript_end_ms}`);
  const tail = q.words.slice(-3);
  check('heard: the karaoke ends on what she said', tail.map(w => w.word).join(' ') === 'rest and repair.',
    q.words.slice(-5).map(w => w.word).join(' '));
  const r0 = Math.round(tl[ri].start * 1000), r1 = Math.round(tl[ri].end * 1000);
  check('heard: the corrected words share "restoring"\'s time exactly, in order',
    tail[0].start_ms >= r0 - 1 && tail[2].end_ms <= r1 + 1 &&
      tail.every((w, n) => n === 0 || w.start_ms >= tail[n - 1].end_ms - 1), JSON.stringify(tail));
  const of = q.words[q.words.length - 4];
  const oi = spoken.lastIndexOf('of');
  check('heard: the context word around the mishear keeps its real time (Toby R1-14 #1)',
    of.word === 'of' && of.start_ms === Math.round(tl[oi].start * 1000), JSON.stringify(of));
  check('heard: no warning', q.heard_warnings === undefined, JSON.stringify(q.heard_warnings));
})();

// ── Case 13 (Toby R1-14 #1): the karaoke and the cut agree when a corrected word is also in the cut-out talk ───
(() => {
  const spoken = ('she said it came over the garden gently softly then oh and wow and that is so great and lovely really and ' +
                  'wonderful restoring came over the whole bed and stayed').split(' ');
  const tl = makeTimeline(spoken);
  const q = {
    index: 13,
    text: 'She said it came over the garden gently, softly, then rest and repair came over the whole bed and stayed.',
    heard: [{ heard: 'restoring', said: 'rest and repair' }],
  };
  check('excise: the step finds the quote', locateQuote(q, tl, true, 0.5) === true);
  check('excise: the talk between "then" and "restoring" is cut', q.audio_segments.length === 2,
    JSON.stringify(q.audio_segments));
  const w = q.words.map(x => x.word);
  const at = w.indexOf('rest');
  check('excise: the karaoke reads in order', w.slice(at - 1, at + 4).join(' ') === 'then rest and repair came',
    w.join(' '));
  const ok = q.words.every((x, n) => x.end_ms >= x.start_ms && (n === 0 || x.start_ms >= q.words[n - 1].start_ms));
  check('excise: no word starts before the one before it', ok, JSON.stringify(q.words.slice(at - 2, at + 4)));
  check('excise: each corrected word is on screen for more than a flash',
    q.words.slice(at, at + 3).every(x => x.end_ms - x.start_ms >= 100), JSON.stringify(q.words.slice(at, at + 3)));
})();

// ── Case 14 (Toby R1-14 #2, #3): whole tokens, one occurrence, case and punctuation don't matter, misses are said ─
(() => {
  const plan = (text, heard) => heardPlan({ text, heard });
  check('tokens: never inside another word',
    plan('the glowing glow.', [{ heard: 'blow', said: 'glow' }]).text === 'the glowing blow');
  check('tokens: case and punctuation don\'t matter',
    plan('into this State of rest and repair.', [{ heard: 'restoring', said: 'rest and repair,' }]).text ===
      'into this State of restoring');
  const twice = plan('I wanted rest. Then rest came.', [{ heard: 'restoring', said: 'rest' }]);
  check('tokens: twice without an occurrence is left out and said',
    twice.text === 'I wanted rest. Then rest came.' && /2 time/.test(twice.warnings[0] || ''), twice.warnings);
  check('tokens: an occurrence names which one',
    plan('I wanted rest. Then rest came.', [{ heard: 'restoring', said: 'rest', occurrence: 2 }]).text ===
      'I wanted rest. Then restoring came.');
  const miss = plan('state of grace.', [{ heard: 'state of restoring', said: 'state of rest' }]);
  check('tokens: a pair that matches nowhere is said', miss.text === 'state of grace.' && miss.warnings.length === 1);
  const lap = plan('a b c d', [{ heard: 'x', said: 'b c' }, { heard: 'y', said: 'c d' }]);
  check('tokens: overlapping pairs: the second is left out and said', lap.text === 'a x d' && lap.warnings.length === 1,
    lap);
  const ctx = heardPlan({ text: 'this state of rest and repair.',
    heard: [{ heard: 'state of restoring.', said: 'state of rest and repair.' }] });
  check('tokens: shared context is trimmed, only the differing words swap',
    ctx.text === 'this state of restoring.' && ctx.runs[0].at === 3 && ctx.runs[0].said.join(' ') === 'rest and repair.',
    ctx);
  const same = plan('state of grace.', [{ heard: 'state of grace', said: 'State of grace.' }]);
  check('tokens: a pair that changes nothing is left out and said', same.text === 'state of grace.' &&
    same.warnings.length === 1, same);
  const q = { index: 1, text: 'x', heard_warnings: ['old'] };
  locateQuote(q, makeTimeline(['y']), true, 0.5);
  check('tokens: an old warning is cleared on the next run (Toby R1-14 #3)', q.heard_warnings === undefined, q);
  const um = heardPlan({ text: 'state of grace.', heard: [{ heard: 'state of um grace', said: 'state of grace' }] });
  check('tokens: a heard word she didn\'t say is the only swap; "grace" keeps its time (final #1)',
    um.text === 'state of um grace.' && um.runs[0].at === 2 && um.runs[0].len === 1 && um.runs[0].said.length === 0,
    um);
  const tl2 = makeTimeline('state of um grace'.split(' '));
  const kept = restoreSaid([0, 1, 2, 3].map(n => ({ word: ['state', 'of', 'um', 'grace.'][n],
    start_ms: tl2[n].start * 1000, end_ms: tl2[n].end * 1000 })), um.runs);
  check('tokens: the deleted word leaves the karaoke', kept.map(w => w.word).join(' ') === 'state of grace.' &&
    kept[2].start_ms === 1200, kept);
  const noop = plan('this state of rest now', [{ heard: 'state of', said: 'state of' },
    { heard: 'of restoring', said: 'of rest' }]);
  check('tokens: a no-op pair never blocks the next (final #2)', noop.text === 'this state of restoring now', noop);
  const none = plan('state of grace.', undefined);
  check('tokens: no pairs, the text', none.text === 'state of grace.' && !none.runs.length && !none.warnings.length);
})();

// ── Case 15 (R1-15, E18 run 3): the breath after the last word stops before the next word ─
// The flat 500 ms tail played "they" after q06's "grow" (a 100 ms gap) and "and" after q03/q08. On aligned timing the
// tail now ends TAIL_GUARD_MS before the next word; with room, it's the full breath; interpolated timing keeps it flat.
(() => {
  const tl = [
    { word: 'slowly', start: 1.0, end: 1.5 }, { word: 'grow', start: 1.5, end: 2.0 },
    { word: 'they', start: 2.1, end: 2.4 }, { word: 'rest', start: 3.4, end: 3.9 },
  ];
  check('tail: a 100 ms gap gives 60 ms', safeTailMs(tl, 1, 500, true) === 100 - TAIL_GUARD_MS, safeTailMs(tl, 1, 500, true));
  check('tail: a 1 s gap keeps the full 500 ms', safeTailMs(tl, 2, 500, true) === 500);
  const touching = [{ word: 'restoring', start: 0, end: 0.99 }, { word: 'so', start: 1.0, end: 1.2 }];
  check('tail: a 10 ms gap cuts at the word\'s end, never negative', safeTailMs(touching, 0, 500, true) === 0);
  check('tail: the episode\'s last word keeps the full tail', safeTailMs(tl, 3, 500, true) === 500);
  check('tail: interpolated timing keeps the flat tail', safeTailMs(tl, 1, 500, false) === 500);
  const q = { index: 6, text: 'Like our roses slowly grow.' };
  const tl2 = makeTimeline('so like our roses slowly grow they rest'.split(' '));
  tl2[6].start = tl2[5].end + 0.1;   // "they" 100 ms after "grow"
  locateQuote(q, tl2, true, 0.5);
  const last = q.audio_segments[q.audio_segments.length - 1];
  check('tail: the step\'s audio ends before "they"', last.end_ms <= Math.round(tl2[6].start * 1000) - TAIL_GUARD_MS &&
    q.tail_ms === 60, JSON.stringify({ tail: q.tail_ms, last }));
})();

// ── summary ──────────────────────────────────────────────────────────────────
console.log(`[bound] done — ${failed === 0 ? 'all checks passed' : failed + ' check(s) FAILED'}`);
process.exit(failed === 0 ? 0 : 1);

// buildTimeline is imported only to keep it covered by the import surface (it is the
// production timeline builder the fixtures emulate); referenced here to avoid an
// unused-import lint and to fail loudly if its export is ever removed.
void buildTimeline;
