"""The candidate engines the gateway does not have yet, behind the gateway's two interfaces.

STT: transcribe(wav: bytes, language, prompt) -> str. TTS: synthesize(text, voice, speed) ->
mono int16 at TTS_SAMPLE_RATE, plus model_id. A candidate that wins moves to
colab/gateway/gateway/engines.py with its dependencies.
"""

import io
import os
import subprocess
import time
import wave
from pathlib import Path

import httpx
import numpy as np
import soxr

TTS_SAMPLE_RATE = 24000  # gateway.app.TTS_SAMPLE_RATE
# Hugging Face revisions measured in docs/model-bench-g4.md.
REVISIONS = {
    "third-intelligence/Haas-ja-v1.0": "660728d39019e5e065046154beca44ac9a66a540",
    "Qwen/Qwen3-ASR-1.7B-hf": "bcd2b5b7f32b480ab5790554cfa8347f246a14f3",
    "Aratako/Irodori-TTS-v4.1-Small-MF": "ccc78f5d480b6e51b69b2d5042a14c4da04fea6e",
}
# Irodori's voice, so that it does not change from one sentence to the next.
IRODORI_CAPTION = "落ち着いた、丁寧な話し方の若い女性。電話の受付担当。"
IRODORI_SEED = 1234
IRODORI_REFERENCE_TEXT = (
    "お電話ありがとうございます。担当の者が承ります。ご予約の変更やお問い合わせなど、どうぞお気軽にお申し付けください。"
)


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
    """bfloat16 where the GPU computes it natively (Ampere and later), else float16 (T4)."""
    import torch

    return torch.bfloat16 if torch.cuda.is_bf16_supported(including_emulation=False) else torch.float16


class HaasSTT:
    """Haas-ja-v1.0: NeMo FastConformer-TDT, Japanese only. The card's numbers are bfloat16."""

    def __init__(self, model_id: str) -> None:
        import haas_asr
        from huggingface_hub import snapshot_download

        self.model_id = model_id
        snapshot = Path(snapshot_download(model_id, revision=REVISIONS.get(model_id), allow_patterns=["*.nemo"]))
        self._model = haas_asr.load_model(next(snapshot.glob("*.nemo")), dtype=half_dtype())

    def transcribe(self, wav: bytes, language: str | None, prompt: str | None) -> str:
        return self._model.transcribe([pcm16k(wav)], verbose=False)[0].text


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


class IrodoriTTS:
    """Irodori-TTS through Irodori-TTS-Server (OpenAI /v1/audio/speech), which runs in its own venv.

    server_dir is a checkout of Aratako/Irodori-TTS-Server with `uv sync --extra cu128` done.
    """

    def __init__(self, checkpoint: str, server_dir: Path, cache: Path, port: int = 8088) -> None:
        from huggingface_hub import snapshot_download

        self.model_id = f"irodori:{checkpoint}"
        voices = cache / "irodori-voices"
        voices.mkdir(parents=True, exist_ok=True)
        # The server downloads the latest revision of a repo, so hand it the pinned file instead.
        # shortcut: the codec (Aratako/Semantic-DACVAE-Japanese-32dim) still loads its latest revision.
        snapshot = snapshot_download(
            checkpoint, revision=REVISIONS.get(checkpoint), allow_patterns=["model.safetensors", "tokenizer/*"]
        )
        env = {
            **os.environ,
            "IRODORI_CHECKPOINT": str(Path(snapshot) / "model.safetensors"),
            "IRODORI_PRELOAD": "true",
            "IRODORI_VOICES_DIR": str(voices),
            "IRODORI_DEFAULT_CHUNKING_ENABLED": "false",
        }
        self._log = (cache / "irodori-server.log").open("w")
        self._server = subprocess.Popen(
            [str(server_dir / ".venv/bin/python"), "-m", "irodori_openai_tts", "--host", "127.0.0.1", "--port", str(port)],
            cwd=server_dir, env=env, stdin=subprocess.DEVNULL, stdout=self._log, stderr=subprocess.STDOUT,
        )
        self._client = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=httpx.Timeout(600, connect=5))
        deadline = time.monotonic() + 900
        while not self._healthy():
            if self._server.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError(f"Irodori-TTS-Server did not come up; see {self._log.name}")
            time.sleep(2)
        # The voice is designed once from the caption, then every sentence copies it from this clip.
        reference = self._speech(IRODORI_REFERENCE_TEXT, "none", 1.0, caption=IRODORI_CAPTION)
        (voices / "agent.wav").write_bytes(reference)

    def _healthy(self) -> bool:
        try:
            return self._client.get("/health").status_code == 200
        except httpx.TransportError:
            return False

    def _speech(self, text: str, voice: str, speed: float, caption: str | None = None) -> bytes:
        body = {
            "model": "irodori-tts", "input": text, "voice": voice, "response_format": "wav", "speed": speed,
            "irodori": {"caption": caption, "seed": IRODORI_SEED},
        }
        response = self._client.post("/v1/audio/speech", json=body)
        response.raise_for_status()
        return response.content

    def synthesize(self, text: str, voice: str, speed: float) -> np.ndarray:
        import soundfile

        audio, rate = soundfile.read(io.BytesIO(self._speech(text, "agent", speed)), dtype="float32")
        return to_int16_24k(audio.mean(axis=1) if audio.ndim > 1 else audio, rate)

    def close(self) -> None:
        self._server.terminate()
        self._server.wait(30)
