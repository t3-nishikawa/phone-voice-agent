"""The engine adapters' own work, around a fake model (no GPU needed)."""

import io
import wave
from types import SimpleNamespace

import numpy as np

from gateway.engines import WhisperSTT


def wav(samples: np.ndarray, rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples.astype(np.int16).tobytes())
    return buf.getvalue()


class FakeWhisperModel:
    def __init__(self) -> None:
        self.calls: list[tuple[np.ndarray, dict]] = []

    def transcribe(self, audio: np.ndarray, **options):
        self.calls.append((audio, options))
        return iter([SimpleNamespace(text=" 紋服の"), SimpleNamespace(text="初老の大男は文士 ")]), None


def test_whisper_gets_the_utterance_as_16khz_float_with_the_agents_options():
    model = FakeWhisperModel()
    stt = WhisperSTT("dropbox-dash/faster-whisper-large-v3-turbo", model)
    assert stt.transcribe(wav(np.full(8000, 16384), 8000), "ja", "電話") == "紋服の初老の大男は文士"
    ((audio, options),) = model.calls
    assert audio.dtype == np.float32 and len(audio) == 16000
    assert (options["language"], options["initial_prompt"], options["beam_size"]) == ("ja", "電話", 5)
