"""The engine adapters' own work, around a fake model (no GPU needed)."""

import io
import wave
from types import SimpleNamespace

import numpy as np
import torch

from gateway.engines import HaasSTT, WhisperSTT


class FakeNemoModel:
    def __init__(self) -> None:
        self.audio: list[np.ndarray] = []
        self.cudnn: list[bool] = []

    def transcribe(self, audio: list[np.ndarray], verbose: bool):
        self.audio += audio
        self.cudnn.append(torch.backends.cudnn.enabled)
        return [SimpleNamespace(text="紋服の初老の大男は文士")]


def wav(samples: np.ndarray, rate: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples.astype(np.int16).tobytes())
    return buf.getvalue()


def test_haas_gets_the_utterance_as_16khz_float_and_returns_its_text():
    model = FakeNemoModel()
    stt = HaasSTT("third-intelligence/Haas-ja-v1.0", model)
    assert stt.transcribe(wav(np.full(8000, 16384), 8000), "ja", None) == "紋服の初老の大男は文士"
    (audio,) = model.audio
    assert audio.dtype == np.float32 and len(audio) == 16000
    assert abs(float(np.median(audio)) - 0.5) < 0.01
    assert model.cudnn == [False] and torch.backends.cudnn.enabled  # off for the call only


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
