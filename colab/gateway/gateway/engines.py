"""The real models behind the gateway's SpeechToText and TextToSpeech. start.py loads them."""

import io
import wave
from typing import TYPE_CHECKING, Any

import httpx
import numpy as np
import soxr

from .app import TTS_SAMPLE_RATE

if TYPE_CHECKING:
    from faster_whisper import WhisperModel
    from style_bert_vits2.tts_model import TTSModel


def read_wav(wav: bytes) -> tuple[np.ndarray, int]:
    """A 16-bit WAV's first channel and its sample rate."""
    with wave.open(io.BytesIO(wav)) as w:
        rate, channels = w.getframerate(), w.getnchannels()
        samples = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    return np.ascontiguousarray(samples[::channels]), rate


def pcm16k(wav: bytes) -> np.ndarray:
    """A mono 16-bit WAV as float32 at 16 kHz, what both STT engines read."""
    samples, rate = read_wav(wav)
    return soxr.resample(samples.astype(np.float32) / 32768, rate, 16000).astype(np.float32)


class WhisperSTT:
    def __init__(self, model_id: str, model: "WhisperModel", beam_size: int = 5) -> None:
        self.model_id = model_id
        self._model = model
        self._beam_size = beam_size

    def transcribe(self, wav: bytes, language: str | None, prompt: str | None) -> str:
        # The agent sends one VAD-cut utterance at a time, so no VAD or cross-window context here.
        # faster-whisper's own decoding (decode_audio) runs gc.collect() on every call, which takes
        # 0.1 s and more once a process holds as many objects as this one; the WAV needs none of it.
        segments, _ = self._model.transcribe(
            pcm16k(wav),
            language=language,
            initial_prompt=prompt,
            beam_size=self._beam_size,
            condition_on_previous_text=False,
            without_timestamps=True,
            vad_filter=False,
        )
        return "".join(s.text for s in segments).strip()


class HaasSTT:
    """Haas-ja-v1.0 (NeMo FastConformer-TDT, Japanese only); the model is haas_asr.load_model's."""

    def __init__(self, model_id: str, model: Any) -> None:
        self.model_id = model_id
        self._model = model

    def transcribe(self, wav: bytes, language: str | None, prompt: str | None) -> str:
        import torch

        # Japanese only, and no prompt: NeMo's phrase boosting is a different mechanism.
        # Without cuDNN: in float16 (the T4) it builds a convolution plan for every utterance length
        # it has not seen, 0.3-1 s each, and every call has a new length. PyTorch's kernels build none.
        with torch.backends.cudnn.flags(enabled=False):
            return self._model.transcribe([pcm16k(wav)], verbose=False)[0].text


class StyleBertVits2TTS:
    def __init__(self, model_id: str, model: "TTSModel") -> None:
        self.model_id = model_id
        self._model = model
        self.voices = tuple(model.hyper_parameters.data.style2id)

    def synthesize(self, text: str, voice: str, speed: float) -> np.ndarray:
        from style_bert_vits2.constants import Languages

        sample_rate, audio = self._model.infer(text=text, language=Languages.JP, style=voice, length=1 / speed)
        return soxr.resample(audio, sample_rate, TTS_SAMPLE_RATE)


class IrodoriTTS:
    """Irodori-TTS through Irodori-TTS-Server, an OpenAI-compatible server on this machine (start.py runs it).

    It has one voice: a clip start.py designs once from a caption, which every sentence copies.
    """

    voices = ("agent",)

    def __init__(self, model_id: str, client: httpx.Client, seed: int = 1234) -> None:
        self.model_id = model_id
        self._client = client
        self._seed = seed

    def speech(self, text: str, voice: str, speed: float, caption: str | None = None) -> bytes:
        body = {
            "model": "irodori-tts", "input": text, "voice": voice, "response_format": "wav", "speed": speed,
            "irodori": {"caption": caption, "seed": self._seed},
        }
        response = self._client.post("/v1/audio/speech", json=body)
        response.raise_for_status()
        return response.content

    def synthesize(self, text: str, voice: str, speed: float) -> np.ndarray:
        samples, rate = read_wav(self.speech(text, voice, speed))
        return soxr.resample(samples, rate, TTS_SAMPLE_RATE)
