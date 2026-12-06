// REEL-16 — the closing music always comes from the same place in the theme, on the bar grid.
//
// Run:  node --test reels/reel16_closing_music.test.mjs
//
// E35 reel 01 (2026-10-21, John): the music came back late, abruptly, and "sounds like a different audio track". The
// theme ran from reel time 0, so a 95 s reel returned to it ~95 s in, a different section of the 4½-minute song than
// the ~46 s E23's approved reel returned to. Checked by cross-correlation on a rendered mix: reel 89 s now plays theme
// 49.04 s (corr 0.995, 0 ms off); the old position, theme 89 s, does not correlate (−0.07).

import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { buildMusicMixGraph, closingThemeShiftSec, RENDER_CONFIG } from './render_reel.js';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const BPM = JSON.parse(fs.readFileSync(path.join(HERE, '..', 'BrandAssets', 'audio', 'theme_bpm.json'), 'utf8'));
const BAR = BPM.bar_period_sec;
const TARGET = RENDER_CONFIG.music.closingThemeAtSec;

for (const speechEnd of [20.0, TARGET, 52.0, 86.0, 170.0]) {
  test(`speech ending at ${speechEnd}s: the closing returns to the theme near ${TARGET}s, shifted by whole bars`, () => {
    const shift = closingThemeShiftSec(speechEnd, BPM);
    const bars = shift / BAR;
    assert.ok(Math.abs(bars - Math.round(bars)) < 1e-9, `shift ${shift} is not whole bars`);
    assert.ok(Math.abs(speechEnd + shift - TARGET) <= BAR / 2 + 1e-9, `theme at speech end ${speechEnd + shift}`);
  });
}

test('the closing fades in over closingFadeInSec from the last word, and the intro is silent after speech starts', () => {
  const g = buildMusicMixGraph(4.0, 86.0, 95.0, BPM);
  const fi = RENDER_CONFIG.music.closingFadeInSec;
  assert.equal(fi, 1.5);
  assert.match(g, new RegExp(`if\\(lt\\(t,86\\.000\\),0,if\\(lt\\(t,${(86 + fi).toFixed(3).replace('.', '\\.')}\\)`));
  assert.match(g, /\[mi\].*,if\(lt\(t,4\.000\),0\.8\*\(1-\(t-3\.500\)\/0\.5\),0\)\)/);
  assert.match(g, /amix=inputs=3:normalize=0/);
});

test('a reel longer than the target delays the theme; a shorter one starts it later in', () => {
  assert.match(buildMusicMixGraph(4.0, 86.0, 95.0, BPM), /\[mc\]adelay=delays=\d+:all=1/);
  assert.match(buildMusicMixGraph(4.0, 30.0, 40.0, BPM), /\[mc\]atrim=start=\d+\.\d{3}/);
});
