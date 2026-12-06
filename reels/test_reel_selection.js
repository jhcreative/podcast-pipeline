#!/usr/bin/env node

/**
 * test_reel_selection.js — the reel selection contract. v2.0 · 2026-10-23 (R1-10; v1.0 was REEL-06).
 *
 * John, 2026-10-23 (E18 gave 2 reels from 4 quotes): "if you have 5 quote sources you should have 5 reels".
 *
 *   1. explicit false            → rendered anyway, and the editor's note is logged
 *   2. field absent              → rendered
 *   3. explicit --reel NN        → renders just that reel
 *   4. lookup's skip             → the only thing that holds a reel back, and it is reported
 *   5. below minReelCount (4)    → warns on the count to render
 *
 * Runs render_reel.js as a subprocess in --dry-run, so no ffmpeg, no audio, no assets.
 *
 * Usage:   node test_reel_selection.js
 * Exit:    0 = all cases pass · 1 = one or more failed
 */

import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const RENDER = path.join(HERE, 'render_reel.js');

let failures = 0;
function check(name, cond, detail) {
  if (cond) console.log(`  ✓ ${name}`);
  else { failures++; console.log(`  ✗ ${name}${detail ? `\n      ${detail}` : ''}`); }
}

function quote(index, candidate, extra = {}) {
  const q = {
    id: `q0${index}`,
    index,
    topic: `topic ${index}`,
    topic_slug: `topic-${index}`,
    text: `Sentence number ${index} for the reel.`,
    quote_text_clean: `Sentence number ${index} for the reel.`,
    speaker: 'Guest Person',
    speaker_role: 'guest',
    transcript_start_ms: index * 10000,
    transcript_end_ms: index * 10000 + 8000,
    ...extra,
  };
  if (candidate !== undefined) q.reel_candidate = candidate;
  return q;
}

/** Run render_reel.js --dry-run against a fixture; return combined output. */
function run(quotes, reelArg) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'reelsel-'));
  const quotesPath = path.join(dir, 'quotes.json');
  fs.writeFileSync(quotesPath, JSON.stringify({
    episode: { number: 99, title: 'Test Episode | Selection', slug: 'test' },
    quotes,
  }, null, 2));

  // --dry-run validates and logs without invoking ffmpeg, so these paths need only exist.
  const audio = path.join(dir, 'audio.m4a'); fs.writeFileSync(audio, '');
  const bg = path.join(dir, 'bg.jpg'); fs.writeFileSync(bg, '');

  const args = [RENDER, '--quotes-json', quotesPath, '--audio', audio,
                '--background', bg, '--output-dir', path.join(dir, 'out'),
                '--dry-run', '--verbose'];
  if (reelArg) args.push('--reel', reelArg);

  const r = spawnSync('node', args, { encoding: 'utf8' });
  fs.rmSync(dir, { recursive: true, force: true });
  return (r.stdout || '') + (r.stderr || '');
}

const rendered = (out, idx) =>
  new RegExp(`Rendering reel_${String(idx).padStart(2, '0')}\\b`).test(out);

// ── Case 1 — explicit false renders (R1-10) ──────────────────────────────────
console.log('\nCase 1 — reel_candidate: false still gets its reel');
{
  const out = run([
    quote(1, true), quote(2, true), quote(3, true), quote(4, true),
    quote(5, false, { lisa_note: 'opens too quietly to stop a scroll' }),
  ]);
  check('all 5 rendered', [1, 2, 3, 4, 5].every(i => rendered(out, i)));
  check("the editor's note is logged", /reel_05 is marked reel_candidate: false.*opens too quietly/.test(out));
}

// ── Case 2 — absent field renders ─────────────────────────────────────────────
console.log('\nCase 2 — quotes predating the field are unaffected');
{
  const out = run([quote(1), quote(2), quote(3), quote(4)]);
  check('all 4 rendered', [1, 2, 3, 4].every(i => rendered(out, i)));
  check('nothing reported as skipped', !/Skipping reel_/.test(out));
}

// ── Case 3 — explicit --reel NN renders just that one ────────────────────────
console.log('\nCase 3 — a named reel renders alone');
{
  const out = run([quote(1, true), quote(2, true), quote(3, true), quote(5, false)], '05');
  check('reel_05 rendered', rendered(out, 5));
  check('no other reel rendered', ![1, 2, 3].some(i => rendered(out, i)));
}

// ── Case 4 — lookup's skip is the only hold, and it is reported ──────────────
console.log("\nCase 4 — a quote lookup couldn't find is skipped, loudly");
{
  const out = run([
    quote(1), quote(2), quote(3), quote(4),
    quote(5, true, { reel_skip_reason: 'lookup could not find the quote\'s words (score 0.41)' }),
  ]);
  check('reel_05 NOT rendered', !rendered(out, 5));
  check('the skip is reported with its reason', /Skipping reel_05.*could not find/.test(out));
}

// ── Case 5 — under minReelCount warns ────────────────────────────────────────
console.log('\nCase 5 — fewer than 4 to render is reported');
{
  const out = run([quote(1), quote(2), quote(3)]);
  check('all 3 rendered', [1, 2, 3].every(i => rendered(out, i)));
  check('under-minimum warning emitted', /minimum is 4/.test(out),
    out.split('\n').filter(l => /minimum/.test(l)).join(' | ') || '(no warning)');
}

console.log(
  failures === 0
    ? '\n✅ reel selection: all cases pass\n'
    : `\n❌ reel selection: ${failures} check(s) failed\n`
);
process.exit(failures === 0 ? 0 : 1);
