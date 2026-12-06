// REEL-14 — a long quote's caption filter never rides on ffmpeg's command line.
//
// Run:  node --test reels/reel14_filter_script.test.mjs
//
// E35 (2026-10-20): q02's accumulating captions made a ~150 KB -vf argument. Linux refuses an exec with any single
// argument over 128 KiB (E2BIG), so on the box ffmpeg never started and the job failed five times with "ffmpeg compose
// body failed (exit null)". The Mac has no per-argument cap and rendered it fine. These tests use the box's paths and a
// quote of E35 q02's size; `scripts/rehearse-render-linux.sh` is the end-to-end proof on Linux.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  buildCaptionPages, buildDrawtextFilter, bodyFilterGraph, composeBodyCommand, describeFailure, oversizedArg,
  MAX_ARG_BYTES,
} from './render_reel.js';

const BOX_FONT = '/opt/rockstar-pipeline/BrandAssets/fonts/ibm-plex/IBMPlexSans-SemiBold.ttf';
const BOX_TMP = '/var/tmp/rockstar-work/rockstar-E35-pf-zd0a17te/.render-tmp-AbC123';
const COLORS = { caption_text_color: '#FFFFFF', caption_text_outline_color: '#000000' };

function longGraph(n = 220) {
  const vocab = 'strength training will change how your body handles insulin and bone density as you get older'.split(' ');
  const words = [...Array(n)].map((_, i) => ({ word: vocab[i % vocab.length], start_ms: i * 370, end_ms: i * 370 + 330 }));
  const pages = buildCaptionPages({ words, quote_text_clean: '' }, 0, n * 0.37);
  return bodyFilterGraph(buildDrawtextFilter(pages, BOX_FONT, COLORS, BOX_TMP, '02', /* dryRun */ true));
}

test('the fixture is real: a 220-word quote makes a graph over the Linux argument limit', () => {
  assert.ok(Buffer.byteLength(longGraph(), 'utf8') > MAX_ARG_BYTES);
});

test('the compose command reads the graph from a file, and no argument is over the limit', () => {
  const cmd = composeBodyCommand(`${BOX_TMP}/../E35-reel-clara.jpg`, `${BOX_TMP}/clip_02.m4a`,
    `${BOX_TMP}/body_02.mp4.vf.txt`, `${BOX_TMP}/body_02.mp4`);
  assert.equal(cmd[cmd.indexOf('-/vf') + 1], `${BOX_TMP}/body_02.mp4.vf.txt`);
  assert.ok(!cmd.includes('-vf'), 'the graph must not be passed inline');
  assert.equal(oversizedArg(cmd), null);
});

test('an inline graph of that size is caught before exec, on any machine', () => {
  const big = oversizedArg(['ffmpeg', '-vf', longGraph()]);
  assert.ok(big && big.bytes > MAX_ARG_BYTES);
  assert.equal(oversizedArg(['ffmpeg', '-vf', 'x'.repeat(MAX_ARG_BYTES)]), null, 'the limit itself is allowed');
});

test('a failure says why: exec refusal, signal, or exit code — never "exit null"', () => {
  const e2big = Object.assign(new Error('spawnSync ffmpeg E2BIG'), { code: 'E2BIG' });
  assert.match(describeFailure({ status: null, signal: null, error: e2big }), /^E2BIG/);
  assert.equal(describeFailure({ status: null, signal: 'SIGKILL' }), 'killed by SIGKILL');
  assert.equal(describeFailure({ status: 1, signal: null }), 'exit 1');
});
