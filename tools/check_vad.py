"""Prove silero VAD (the agent's VAD, default settings) fires on the E2E speech sample.

The sample goes through the same phone line the call uses first: 8 kHz μ-law encode and
decode with the bridge's codec. Exits non-zero when VAD finds no speech.

    uv run python -I check_vad.py                 # the clip the E2E sends
    uv run python -I check_vad.py --scan FILE     # list segments, to pick a clip
"""

import argparse
import asyncio
import sys
import wave
from pathlib import Path

import numpy as np
from livekit import rtc
from livekit.agents.vad import VADEventType
from livekit.plugins import silero

from bridge.ulaw import ulaw_decode, ulaw_encode

SAMPLE_RATE = 8000
FRAME = 160
DEFAULT_CLIP = Path(__file__).resolve().parent / ".data" / "speech_8k.wav"


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path)) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (SAMPLE_RATE, 1, 2):
            sys.exit(f"{path} must be 8 kHz mono 16-bit")
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)


async def speech_segments(samples: np.ndarray) -> list[tuple[float, float]]:
    phone_line = ulaw_decode(ulaw_encode(samples))
    padded = np.concatenate([phone_line, np.zeros(SAMPLE_RATE, dtype=np.int16)])
    stream = silero.VAD.load().stream()
    for i in range(0, len(padded) - FRAME + 1, FRAME):
        chunk = padded[i : i + FRAME]
        stream.push_frame(rtc.AudioFrame(chunk.tobytes(), SAMPLE_RATE, 1, FRAME))
    stream.end_input()

    segments: list[tuple[float, float]] = []
    started: float | None = None
    async for event in stream:
        position = event.samples_index / 16000
        if event.type == VADEventType.START_OF_SPEECH:
            started = position - event.speech_duration
        elif event.type == VADEventType.END_OF_SPEECH and started is not None:
            segments.append((started, position - event.silence_duration))
            started = None
    await stream.aclose()
    return segments


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("wav", nargs="?", type=Path, default=DEFAULT_CLIP)
    parser.add_argument("--scan", action="store_true", help="print every segment")
    args = parser.parse_args()

    samples = read_wav(args.wav)
    segments = asyncio.run(speech_segments(samples))
    shown = segments if args.scan else segments[:10]
    for start, end in shown:
        print(f"speech {start:7.2f}s - {end:7.2f}s ({end - start:.2f}s)")
    total = sum(end - start for start, end in segments)
    print(f"{len(segments)} segment(s), {total:.2f}s of speech in {len(samples) / SAMPLE_RATE:.2f}s")
    if not segments:
        sys.exit("VAD found no speech")


if __name__ == "__main__":
    main()
