// r115_audio_clip.test.mjs — R1-15 (Toby #1): the speech clip is cut by real ffmpeg and measured, on both paths.
// The end fade was computed in clip time while the single-segment cut seeked on the OUTPUT side, so the filters saw
// episode time and every unexcised reel came out silent. A 20 s tone stands in for an episode.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { extractAudioClip, END_FADE_MS } from './render_reel.js';

const FF = process.env.FFMPEG_BIN || 'ffmpeg';
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'r115-'));
const tone = path.join(dir, 'tone.m4a');
execFileSync(FF, ['-v', 'error', '-y', '-f', 'lavfi', '-i', 'sine=frequency=440:duration=20', '-c:a', 'aac', tone]);

// Mean level in dB of [ss, ss + t) of `file` (volumedetect reports on stderr).
function meanDb(file, ss, t) {
  const err = spawnSync(FF, ['-hide_banner', '-ss', String(ss), '-t', String(t), '-i', file, '-af', 'volumedetect',
    '-f', 'null', '-'], { encoding: 'utf8' }).stderr;
  const m = /mean_volume:\s*(-inf|-?[\d.]+)\s*dB/.exec(err);
  assert.ok(m, `no level measured:\n${err.slice(-400)}`);
  return m[1] === '-inf' ? -Infinity : Number(m[1]);
}

test('single segment: a clip cut from the middle of the episode is audible, not silenced by the fade', () => {
  const out = path.join(dir, 'one.m4a');
  extractAudioClip(tone, [{ start_ms: 10000, end_ms: 13000 }], out, false);
  const body = meanDb(out, 0.2, 2.5);
  assert.ok(body > -40, `body ${body} dB`);
  const tail = meanDb(out, 3 - END_FADE_MS / 2000, END_FADE_MS / 2000);
  assert.ok(tail < body - 3, `the last ${END_FADE_MS / 2} ms (${tail} dB) fade below the body (${body} dB)`);
  const before = meanDb(out, 3 - 0.1, 0.06);   // [end-100, end-40) ms: the fade hasn't started (Toby R1-15 r2 #3)
  assert.ok(before > body - 1.5, `before the fade ${before} dB vs body ${body} dB`);
});

test('two segments (excision): audible, and fades at the end', () => {
  const out = path.join(dir, 'two.m4a');
  extractAudioClip(tone, [{ start_ms: 5000, end_ms: 6500 }, { start_ms: 10000, end_ms: 11500 }], out, false);
  const body = meanDb(out, 0.2, 2.4);
  assert.ok(body > -40, `body ${body} dB`);
  const end = 3 - 0.03;   // two 1.5 s spans less one 30 ms stitch
  const tail = meanDb(out, end - END_FADE_MS / 2000, END_FADE_MS / 2000);
  assert.ok(tail < body - 3, `tail ${tail} dB vs body ${body} dB`);
});
