"""Fetch a public-domain Japanese speech sample and cut the E2E utterance from it.

Source: LibriVox "グッド・バイ" (太宰治), chapter 1, dedicated to the public domain (CC0).
https://archive.org/details/good-bye_um_librivox

The download is untrusted data: it is checked against the archive's SHA-1 and only
ever decoded as audio. Rerunning is safe; an existing verified download is reused.

    uv run python -I fetch_speech.py
"""

import argparse
import hashlib
import sys
import urllib.request
import wave
from pathlib import Path

import av
import numpy as np

URL = "https://archive.org/download/good-bye_um_librivox/goodbye_01_dazai_64kb.mp3"
SHA1 = "b911f120ef10c05e44fe45b65ceaa0e3a8e0887a"
SAMPLE_RATE = 8000
# A stretch of continuous narration that ends on a pause, picked with check_vad.py --scan.
CLIP_START_S = 41.2
CLIP_SECONDS = 2.96

DATA_DIR = Path(__file__).resolve().parent / ".data"


def download(dest: Path) -> None:
    if dest.exists() and hashlib.sha1(dest.read_bytes()).hexdigest() == SHA1:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(URL, timeout=60) as response:
        data = response.read()
    digest = hashlib.sha1(data).hexdigest()
    if digest != SHA1:
        sys.exit(f"checksum mismatch for {URL}: {digest} != {SHA1}")
    dest.write_bytes(data)


def decode_mono_8k(path: Path) -> np.ndarray:
    resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
    chunks = []
    with av.open(str(path), mode="r") as container:
        for frame in container.decode(audio=0):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray().reshape(-1))
    return np.concatenate(chunks).astype(np.int16)


def write_wav(path: Path, samples: np.ndarray) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(samples.tobytes())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    args = parser.parse_args()

    source = args.data_dir / "source" / "goodbye_01_dazai_64kb.mp3"
    download(source)
    full = decode_mono_8k(source)
    write_wav(args.data_dir / "speech_full_8k.wav", full)
    start = int(CLIP_START_S * SAMPLE_RATE)
    clip = full[start : start + int(CLIP_SECONDS * SAMPLE_RATE)]
    write_wav(args.data_dir / "speech_8k.wav", clip)
    print(f"wrote {args.data_dir / 'speech_8k.wav'} ({len(clip) / SAMPLE_RATE:.2f}s)")


if __name__ == "__main__":
    main()
