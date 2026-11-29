// The call's audio thread. 'mic' turns the microphone into 20 ms μ-law frames at 8 kHz, one per
// 20 ms of audio, like a phone line. 'speaker' plays the agent's frames through a small jitter buffer.
import { FRAME_SAMPLES, JitterBuffer, RATE, Resampler, ulawEncode } from './audio.js';

// Wait for this much of the agent's audio before playing, so network jitter does not cut it up.
const PREBUFFER_SAMPLES = 0.1 * RATE;
// Past this much the oldest audio is dropped, which bounds how far playback can lag.
const MAX_BUFFER_SAMPLES = 1 * RATE;
const LEVEL_EVERY_S = 0.05;

class Mic extends AudioWorkletProcessor {
  resampler = new Resampler(sampleRate, RATE);
  frame = new Uint8Array(FRAME_SAMPLES);
  filled = 0;
  silence = new Float32Array(128);

  process([input]) {
    // No channels while the source is not yet flowing; send silence then, as a phone line does.
    this.resampler.push(input[0] ?? this.silence, (x) => {
      this.frame[this.filled++] = ulawEncode(x);
      if (this.filled === FRAME_SAMPLES) {
        this.port.postMessage(this.frame, [this.frame.buffer]);
        this.frame = new Uint8Array(FRAME_SAMPLES);
        this.filled = 0;
      }
    });
    return true;
  }
}

class Speaker extends AudioWorkletProcessor {
  buffer = new JitterBuffer(sampleRate, PREBUFFER_SAMPLES, MAX_BUFFER_SAMPLES);
  energy = 0;
  counted = 0;

  constructor() {
    super();
    this.port.onmessage = ({ data }) => (data === 'clear' ? this.buffer.clear() : this.buffer.push(data));
  }

  process(_inputs, [[out]]) {
    this.buffer.fill(out);
    for (const x of out) this.energy += x * x;
    this.counted += out.length;
    if (this.counted >= LEVEL_EVERY_S * sampleRate) {
      this.port.postMessage(Math.sqrt(this.energy / this.counted));
      this.energy = this.counted = 0;
    }
    return true;
  }
}

registerProcessor('mic', Mic);
registerProcessor('speaker', Speaker);
