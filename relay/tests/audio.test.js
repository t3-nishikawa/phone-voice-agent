import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import test from 'node:test';

import { JitterBuffer, RATE, Resampler, ulawDecode, ulawEncode } from '../app/static/audio.js';

const sha256 = (bytes) => createHash('sha256').update(bytes).digest('hex');

// sha256 of audioop.lin2ulaw over every int16 (-32768..32767) and of audioop.ulaw2lin over every code,
// the same oracle the bridge's μ-law tests use.
const LIN2ULAW_SHA256 = '81d633c9e6972a18c74a58720b96cb8ca0bdd096d4060b646dd708c3b846019a';
const ULAW2LIN_SHA256 = '3dab54339e520bb2c924826e3b72a917a2b612e9fd12fc867500f1d983a75827';

test('encoding matches audioop.lin2ulaw for every int16 sample', () => {
  const codes = new Uint8Array(65536);
  for (let s = -32768; s < 32768; s++) codes[s + 32768] = ulawEncode(s / 32768);
  assert.equal(sha256(codes), LIN2ULAW_SHA256);
});

test('decoding matches audioop.ulaw2lin for every code', () => {
  const samples = new Int16Array(256).map((_, code) => ulawDecode(code) * 32768);
  assert.equal(sha256(new Uint8Array(samples.buffer)), ULAW2LIN_SHA256);
});

test('floats beyond full scale clip instead of wrapping', () => {
  assert.equal(ulawEncode(1.5), ulawEncode(32767 / 32768));
  assert.equal(ulawEncode(-1.5), ulawEncode(-1));
});

/** Feeds `seconds` of a tone at `from` Hz through the resampler in 128-sample render quanta. */
function resampleTone(from, to, seconds, hz = 440) {
  const resampler = new Resampler(from, to);
  const out = [];
  const total = Math.round(from * seconds);
  for (let start = 0; start < total; start += 128) {
    const block = Float32Array.from({ length: Math.min(128, total - start) }, (_, i) => Math.sin((2 * Math.PI * hz * (start + i)) / from));
    resampler.push(block, (x) => out.push(x));
  }
  return out;
}

for (const from of [48000, 44100]) {
  test(`one second at ${from} Hz becomes 8000 samples of the same tone, across block edges`, () => {
    const out = resampleTone(from, RATE, 1);
    assert.ok(Math.abs(out.length - RATE) <= 1, `${out.length} samples`);
    const worst = Math.max(...out.map((x, n) => Math.abs(x - Math.sin((2 * Math.PI * 440 * n) / RATE))));
    assert.ok(worst < 0.01, `worst error ${worst}`);
  });
}

const LOUD = ulawEncode(0.5);

/** Renders quanta from the buffer until `quanta` have been written; returns every output sample. */
function render(buffer, quanta) {
  const out = [];
  for (let q = 0; q < quanta; q++) {
    const block = new Float32Array(128);
    buffer.fill(block);
    out.push(...block);
  }
  return out;
}

test('playback waits for the prebuffer, then plays 8 kHz audio at the device rate', () => {
  const buffer = new JitterBuffer(48000, 800, 8000);
  buffer.push(new Uint8Array(799).fill(LOUD));
  assert.ok(render(buffer, 4).every((x) => x === 0), 'silent below the prebuffer');
  buffer.push(new Uint8Array(1).fill(LOUD));
  const played = render(buffer, 375); // 375 quanta of 128 = 1 s at 48 kHz
  const loud = played.filter((x) => Math.abs(x - ulawDecode(LOUD)) < 1e-6).length;
  assert.ok(Math.abs(loud - 800 * 6) <= 12, `${loud} output samples for 800 input samples`);
  assert.ok(played.slice(-1000).every((x) => x === 0), 'silent once it has run dry');
});

test('after running dry it waits for the prebuffer again', () => {
  const buffer = new JitterBuffer(48000, 800, 8000);
  buffer.push(new Uint8Array(800).fill(LOUD));
  render(buffer, 100);
  buffer.push(new Uint8Array(400).fill(LOUD));
  assert.ok(render(buffer, 10).every((x) => x === 0));
});

test('clear drops what is queued at once (barge-in)', () => {
  const buffer = new JitterBuffer(48000, 800, 8000);
  buffer.push(new Uint8Array(4000).fill(LOUD));
  assert.ok(render(buffer, 2).some((x) => x !== 0));
  buffer.clear();
  assert.ok(render(buffer, 50).every((x) => x === 0));
});

test('past its capacity the oldest audio is dropped', () => {
  const buffer = new JitterBuffer(8000, 1, 160);
  buffer.push(new Uint8Array(160).fill(ulawEncode(-0.5)));
  buffer.push(new Uint8Array(160).fill(LOUD));
  const out = render(buffer, 2).slice(0, 160);
  assert.ok(out.slice(1).every((x) => x > 0), 'only the newest 160 samples remain');
});
