"""The real models behind the gateway's SpeechToText and TextToSpeech. start.py loads them."""

import io
from typing import TYPE_CHECKING

import numpy as np
import soxr

from .app import TTS_SAMPLE_RATE

if TYPE_CHECKING:
    from faster_whisper import WhisperModel
    from style_bert_vits2.tts_model import TTSModel


class WhisperSTT:
    def __init__(self, model_id: str, model: "WhisperModel", beam_size: int = 5) -> None:
        self.model_id = model_id
        self._model = model
        self._beam_size = beam_size

    def transcribe(self, wav: bytes, language: str | None, prompt: str | None) -> str:
        # The agent sends one VAD-cut utterance at a time, so no VAD or cross-window context here.
        segments, _ = self._model.transcribe(
            io.BytesIO(wav),
            language=language,
            initial_prompt=prompt,
            beam_size=self._beam_size,
            condition_on_previous_text=False,
            without_timestamps=True,
            vad_filter=False,
        )
        return "".join(s.text for s in segments).strip()


class StyleBertVits2TTS:
    def __init__(self, model_id: str, model: "TTSModel") -> None:
        self.model_id = model_id
        self._model = model
        self.voices = tuple(model.hyper_parameters.data.style2id)

    def synthesize(self, text: str, voice: str, speed: float) -> np.ndarray:
        from style_bert_vits2.constants import Languages

        sample_rate, audio = self._model.infer(text=text, language=Languages.JP, style=voice, length=1 / speed)
        return soxr.resample(audio, sample_rate, TTS_SAMPLE_RATE)
