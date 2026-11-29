// 8 kHz μ-law, the audio that Twilio Media Streams carries and the bridge expects.
// Imported by the audio worklet (phone-worklet.js) and by the tests.

export const RATE = 8000;
export const FRAME_SAMPLES = 160; // 20 ms: one media message

const BIAS = 0x84;
const SEGMENT_ENDS = [0x3f, 0x7f, 0xff, 0x1ff, 0x3ff, 0x7ff, 0xfff, 0x1fff];

/** A float sample (full scale ±1) to a μ-law byte, bit-exact with audioop.lin2ulaw and the bridge. */
export function ulawEncode(x) {
  const pcm = Math.max(-32768, Math.min(32767, Math.round(x * 32768))) >> 2;
  const mask = pcm < 0 ? 0x7f : 0xff;
  const magnitude = Math.min(Math.abs(pcm), 8159) + (BIAS >> 2);
  const segment = SEGMENT_ENDS.findIndex((end) => magnitude <= end);
  return (segment === -1 ? 0x7f : (segment << 4) | ((magnitude >> (segment + 1)) & 0x0f)) ^ mask;
}

/** A μ-law byte to a float sample: audioop.ulaw2lin's int16 value over 32768. */
export function ulawDecode(code) {
  const u = ~code & 0xff;
  const t = (((u & 0x0f) << 3) + BIAS) << ((u & 0x70) >> 4);
  return (u & 0x80 ? BIAS - t : t - BIAS) / 32768;
}

/**
 * Linear-interpolation resampler over a stream that arrives in blocks of any size.
 * Low-pass the input first when downsampling; interpolation alone does not stop aliasing.
 */
export class Resampler {
  constructor(from, to) {
    this.step = from / to;
    this.at = 0; // where the next output sample falls, in input samples from the current block's start
    this.last = 0; // the previous block's last sample, at index -1
  }

  /** Calls emit(sample) for every output sample that falls within this block. */
  push(block, emit) {
    const end = block.length - 1;
    while (this.at <= end) {
      const i = Math.floor(this.at);
      const a = i < 0 ? this.last : block[i];
      const b = i < end ? block[i + 1] : a;
      emit(a + (b - a) * (this.at - i));
      this.at += this.step;
    }
    this.at -= block.length;
    this.last = block[end];
  }
}

/**
 * The agent's 8 kHz audio on its way to the speaker: a FIFO that waits for `prebuffer` samples
 * before playing (and again after running dry), drops its oldest audio past `capacity`,
 * and upsamples by interpolation as fill() asks for output at the device rate.
 */
export class JitterBuffer {
  constructor(outputRate, prebuffer, capacity) {
    this.samples = new Float32Array(capacity);
    this.prebuffer = prebuffer;
    this.head = 0;
    this.size = 0;
    this.playing = false;
    this.step = RATE / outputRate;
    this.t = 1; // output falls between prev and next, at t (0..1)
    this.prev = 0;
    this.next = 0;
  }

  /** @param {Uint8Array} codes μ-law bytes */
  push(codes) {
    const capacity = this.samples.length;
    for (const code of codes) {
      if (this.size === capacity) {
        this.head = (this.head + 1) % capacity;
        this.size--;
      }
      this.samples[(this.head + this.size) % capacity] = ulawDecode(code);
      this.size++;
    }
  }

  /** Barge-in: what is queued is never played. */
  clear() {
    this.size = 0;
    this.playing = false;
    this.prev = this.next = 0;
  }

  /** Writes one render quantum into out; silence while buffering. */
  fill(out) {
    if (!this.playing && this.size >= this.prebuffer) this.playing = true;
    for (let k = 0; k < out.length; k++) {
      if (!this.playing) {
        out[k] = 0;
        continue;
      }
      for (; this.t >= 1; this.t -= 1) {
        this.prev = this.next;
        this.next = this.take();
      }
      out[k] = this.prev + (this.next - this.prev) * this.t;
      this.t += this.step;
    }
  }

  take() {
    if (this.size === 0) {
      this.playing = false;
      return 0;
    }
    const sample = this.samples[this.head];
    this.head = (this.head + 1) % this.samples.length;
    this.size--;
    return sample;
  }
}
