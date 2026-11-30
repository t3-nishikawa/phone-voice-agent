"""OpenAI-compatible model gateway: STT and TTS in process, chat completions proxied to Ollama.

The contract is the one tools/mock_models serves (docs/milestone-1.md), so the agent switches
between them by MODELS_BASE_URL and the model names alone. Each request is also kept in a
bounded in-memory log, served at GET /requests, with the time its model took; the E2E reads it
to split the reply latency by stage.
"""

import asyncio
import hmac
import io
import json
import time
import uuid
import wave
from collections import deque
from collections.abc import AsyncIterator, Callable
from typing import Any, Protocol

import httpx
import numpy as np
from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse, Response, StreamingResponse

# livekit-plugins-openai reads raw pcm as 24 kHz; wav is resampled anyway, so both use it.
TTS_SAMPLE_RATE = 24000
SPEECH_MIME_TYPES = {"wav": "audio/wav", "pcm": "audio/pcm"}
TRANSCRIPTION_FORMATS = ("json", "text")
LOG_SIZE = 500


class SpeechToText(Protocol):
    model_id: str

    def transcribe(self, wav: bytes, language: str | None, prompt: str | None) -> str: ...


class TextToSpeech(Protocol):
    model_id: str
    voices: tuple[str, ...]

    def synthesize(self, text: str, voice: str, speed: float) -> np.ndarray:
        """Mono int16 samples at TTS_SAMPLE_RATE."""
        ...


class RequestLog:
    """The last LOG_SIZE requests. An entry is added when a request arrives and filled in as it runs."""

    def __init__(self, size: int = LOG_SIZE) -> None:
        self._entries: deque[dict[str, Any]] = deque(maxlen=size)

    def start(self, endpoint: str, **fields: Any) -> dict[str, Any]:
        entry = {"ts": time.time(), "endpoint": endpoint, **fields}
        self._entries.append(entry)
        return entry

    def ndjson(self) -> str:
        return "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in self._entries)


def openai_error(status: int, message: str, code: str) -> JSONResponse:
    body = {"error": {"message": message, "type": "invalid_request_error", "code": code}}
    return JSONResponse(body, status_code=status)


def wav_seconds(data: bytes) -> float:
    try:
        with wave.open(io.BytesIO(data)) as w:
            return w.getnframes() / w.getframerate()
    except (wave.Error, EOFError):
        return 0.0


def wav_bytes(pcm: np.ndarray) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TTS_SAMPLE_RATE)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def ollama_chat_body(body: dict[str, Any]) -> dict[str, Any]:
    """The chat request as Ollama gets it: thinking off unless the client asked for it.

    A thinking model (Gemma 4, Qwen 3.5 and later) otherwise reasons for seconds before its
    first word. Ollama's OpenAI endpoint reads `reasoning_effort` ("none" turns thinking off
    and models without thinking accept it); it ignores `think`.
    """
    return {"reasoning_effort": "none", **body}


def content_delta(sse_line: str) -> str:
    if not sse_line.startswith("data: ") or sse_line == "data: [DONE]":
        return ""
    choices = json.loads(sse_line[6:]).get("choices") or [{}]
    return (choices[0].get("delta") or {}).get("content") or ""


def create_app(
    *, api_key: str, stt: SpeechToText, tts: TextToSpeech, llm_model: str, ollama: httpx.AsyncClient
) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    log = RequestLog()
    stt_lock, tts_lock = asyncio.Lock(), asyncio.Lock()

    async def on_gpu(lock: asyncio.Lock, fn: Callable[..., Any], *args: Any) -> tuple[Any, float]:
        """Run one model call off the event loop, one at a time per model; returns (result, seconds)."""
        async with lock:
            started = time.perf_counter()
            result = await asyncio.to_thread(fn, *args)
            return result, time.perf_counter() - started

    @app.middleware("http")
    async def require_api_key(request: Request, call_next):  # type: ignore[no-untyped-def]
        if request.url.path == "/healthz":
            return await call_next(request)
        presented = request.headers.get("authorization", "").encode()
        if not hmac.compare_digest(presented, f"Bearer {api_key}".encode()):
            return openai_error(401, "Incorrect API key provided.", "invalid_api_key")
        response = await call_next(request)
        response.headers["x-request-id"] = f"req_{uuid.uuid4().hex}"
        return response

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/requests")
    async def requests_log() -> PlainTextResponse:
        return PlainTextResponse(log.ndjson(), media_type="application/x-ndjson")

    @app.get("/v1/models")
    async def models() -> dict[str, Any]:
        ids = [stt.model_id, llm_model, tts.model_id]
        return {
            "object": "list",
            "data": [{"id": i, "object": "model", "created": 0, "owned_by": "gateway"} for i in ids],
        }

    @app.post("/v1/audio/transcriptions")
    async def transcriptions(
        file: UploadFile,
        model: str = Form(),
        language: str | None = Form(None),
        prompt: str | None = Form(None),
        response_format: str = Form("json"),
    ) -> Response:
        if model != stt.model_id:
            return openai_error(404, f"The model {model!r} does not exist.", "model_not_found")
        if response_format not in TRANSCRIPTION_FORMATS:
            supported = ", ".join(TRANSCRIPTION_FORMATS)
            return openai_error(400, f"response_format must be one of: {supported}", "unsupported_format")
        audio = await file.read()
        entry = log.start("stt", model=model, language=language, audio_seconds=round(wav_seconds(audio), 3))
        text, seconds = await on_gpu(stt_lock, stt.transcribe, audio, language, prompt)
        entry.update(text=text, seconds=round(seconds, 4))
        if response_format == "text":
            return PlainTextResponse(text)
        return JSONResponse({"text": text})

    @app.post("/v1/chat/completions")
    async def chat_completions(request: Request) -> Response:
        body = await request.json()
        stream = bool(body.get("stream"))
        entry = log.start(
            "llm", model=body.get("model"), stream=stream, messages=body.get("messages", []), reply=""
        )
        started = time.perf_counter()
        upstream = await ollama.send(
            ollama.build_request("POST", "/v1/chat/completions", json=ollama_chat_body(body)), stream=True
        )

        if not stream or upstream.status_code != 200:
            content = await upstream.aread()
            await upstream.aclose()
            if upstream.status_code == 200:
                message = (json.loads(content).get("choices") or [{}])[0].get("message") or {}
                entry["reply"] = message.get("content") or ""
            entry.update(status=upstream.status_code, seconds=round(time.perf_counter() - started, 4))
            media_type = upstream.headers.get("content-type", "application/json")
            return Response(content, status_code=upstream.status_code, media_type=media_type)

        async def relay() -> AsyncIterator[str]:
            try:
                async for line in upstream.aiter_lines():
                    delta = content_delta(line)
                    if delta and "first_token_s" not in entry:
                        entry["first_token_s"] = round(time.perf_counter() - started, 4)
                    entry["reply"] += delta
                    yield line + "\n"
            finally:
                entry["seconds"] = round(time.perf_counter() - started, 4)
                await upstream.aclose()

        return StreamingResponse(relay(), media_type="text/event-stream")

    @app.post("/v1/audio/speech")
    async def speech(request: Request) -> Response:
        body = await request.json()
        model, text, voice = body.get("model"), (body.get("input") or "").strip(), body.get("voice")
        response_format = body.get("response_format", "mp3")
        speed = float(body.get("speed") or 1.0)
        if model != tts.model_id:
            return openai_error(404, f"The model {model!r} does not exist.", "model_not_found")
        if response_format not in SPEECH_MIME_TYPES:
            supported = ", ".join(SPEECH_MIME_TYPES)
            return openai_error(400, f"response_format must be one of: {supported}", "unsupported_format")
        if voice not in tts.voices:
            return openai_error(400, f"voice must be one of: {', '.join(tts.voices)}", "invalid_voice")
        if not text:
            return openai_error(400, "input must not be empty", "invalid_input")
        if not 0.25 <= speed <= 4.0:
            return openai_error(400, "speed must be between 0.25 and 4.0", "invalid_speed")

        entry = log.start("tts", model=model, voice=voice, input=text, response_format=response_format)
        pcm, seconds = await on_gpu(tts_lock, tts.synthesize, text, voice, speed)
        entry.update(first_audio_s=round(seconds, 4), audio_seconds=round(len(pcm) / TTS_SAMPLE_RATE, 3))
        data = wav_bytes(pcm) if response_format == "wav" else pcm.tobytes()
        return Response(content=data, media_type=SPEECH_MIME_TYPES[response_format])

    return app
