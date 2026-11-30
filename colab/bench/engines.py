"""The candidate engines the gateway does not have yet, behind the gateway's two interfaces.

STT: transcribe(wav: bytes, language, prompt) -> str. TTS: synthesize(text, voice, speed) ->
mono int16 at TTS_SAMPLE_RATE, plus model_id. A candidate that wins moves to
colab/gateway/gateway/engines.py with its dependencies.
"""

import io
import wave

import numpy as np
import soxr

TTS_SAMPLE_RATE = 24000  # gateway.app.TTS_SAMPLE_RATE
# Hugging Face revisions measured in docs/model-bench-g4.md.
REVISIONS = {
    "Qwen/Qwen3-ASR-1.7B-hf": "bcd2b5b7f32b480ab5790554cfa8347f246a14f3",
}


def pcm16k(wav: bytes) -> np.ndarray:
    """A mono 16-bit WAV as float32 at 16 kHz, the rate both ASR models read."""
    with wave.open(io.BytesIO(wav)) as w:
        rate = w.getframerate()
        samples = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    return soxr.resample(samples.astype(np.float32) / 32768, rate, 16000).astype(np.float32)


def to_int16_24k(audio: np.ndarray, rate: int) -> np.ndarray:
    audio = soxr.resample(np.asarray(audio, dtype=np.float32).reshape(-1), rate, TTS_SAMPLE_RATE)
    return (np.clip(audio, -1, 1) * 32767).astype(np.int16)


def half_dtype():
    """bfloat16 where the GPU computes it natively (Ampere and later), else float16 (T4), as start.py."""
    import torch

    return torch.bfloat16 if torch.cuda.is_bf16_supported(including_emulation=False) else torch.float16


class QwenASR:
    """Qwen3-ASR through transformers' own implementation (the -hf repos)."""

    def __init__(self, model_id: str) -> None:
        from transformers import AutoModelForMultimodalLM, AutoProcessor

        self.model_id = model_id
        revision = REVISIONS.get(model_id)
        self._processor = AutoProcessor.from_pretrained(model_id, revision=revision)
        self._model = AutoModelForMultimodalLM.from_pretrained(model_id, revision=revision, dtype=half_dtype()).to("cuda")

    def transcribe(self, wav: bytes, language: str | None, prompt: str | None) -> str:
        # Qwen3-ASR names the language in English; the agent sends ISO 639-1.
        language = {"ja": "Japanese"}.get(language or "", language)
        inputs = self._processor.apply_transcription_request(audio=pcm16k(wav), language=language)
        inputs = inputs.to(self._model.device, self._model.dtype)
        output = self._model.generate(**inputs, max_new_tokens=256)
        new = output[:, inputs["input_ids"].shape[1] :]
        return self._processor.decode(new, return_format="transcription_only")[0]


class SupertonicTTS:
    """Supertonic 3: a 99M-parameter ONNX model that runs on the CPU."""

    def __init__(self, voice: str) -> None:
        from supertonic import TTS

        self.model_id = f"supertonic:{voice}"
        self._tts = TTS(auto_download=True)
        self._style = self._tts.get_voice_style(voice_name=voice)

    def synthesize(self, text: str, voice: str, speed: float) -> np.ndarray:
        audio, _ = self._tts.synthesize(text, voice_style=self._style, lang="ja")
        return to_int16_24k(audio, self._tts.sample_rate)
