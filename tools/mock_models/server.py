"""OpenAI-compatible mock of the model gateway: STT, streaming chat, and TTS.

Every request is appended to a JSON Lines log, served at GET /requests, so the E2E can
check what was called, in what order, and with what input.
"""

import hmac
import io
import json
import os
import time
import uuid
import wave
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse, Response, StreamingResponse

TRANSCRIPT = "明日の天気を教えてください。"
TTS_SAMPLE_RATE = 24000
SECONDS_PER_CHAR = 0.12
SPEECH_MIME_TYPES = {"wav": "audio/wav", "pcm": "audio/pcm"}

API_KEY = os.environ["MODELS_API_KEY"]
LOG_PATH = Path(os.environ.get("MOCK_LOG_PATH", "requests.jsonl"))

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


def reply_for(user_text: str) -> str:
    return (
        f"「{user_text}」とおっしゃいましたね。こちらはモックの応答です。"
        "割り込みを確かめられるように、少し長めにお話ししています。"
    )


def record(endpoint: str, **fields: Any) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.time(), "endpoint": endpoint, **fields}, ensure_ascii=False))
        f.write("\n")


def openai_error(status: int, message: str, code: str) -> JSONResponse:
    body = {"error": {"message": message, "type": "invalid_request_error", "code": code}}
    return JSONResponse(body, status_code=status)


@app.middleware("http")
async def require_api_key(request: Request, call_next):  # type: ignore[no-untyped-def]
    if request.url.path == "/healthz":
        return await call_next(request)
    presented = request.headers.get("authorization", "").encode()
    if not hmac.compare_digest(presented, f"Bearer {API_KEY}".encode()):
        return openai_error(401, "Incorrect API key provided.", "invalid_api_key")
    response = await call_next(request)
    response.headers["x-request-id"] = f"req_{uuid.uuid4().hex}"
    return response


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/requests")
async def requests_log() -> PlainTextResponse:
    text = LOG_PATH.read_text(encoding="utf-8") if LOG_PATH.exists() else ""
    return PlainTextResponse(text, media_type="application/x-ndjson")


@app.get("/v1/models")
async def models() -> dict[str, Any]:
    ids = ["mock-stt", "mock-llm", "mock-tts"]
    return {
        "object": "list",
        "data": [{"id": i, "object": "model", "created": 0, "owned_by": "mock"} for i in ids],
    }


def wav_seconds(data: bytes) -> float:
    try:
        with wave.open(io.BytesIO(data)) as w:
            return w.getnframes() / w.getframerate()
    except (wave.Error, EOFError):
        return 0.0


@app.post("/v1/audio/transcriptions")
async def transcriptions(
    file: UploadFile,
    model: str = Form(),
    language: str | None = Form(None),
    response_format: str = Form("json"),
) -> Response:
    audio = await file.read()
    record(
        "stt",
        model=model,
        language=language,
        audio_bytes=len(audio),
        audio_seconds=round(wav_seconds(audio), 3),
        text=TRANSCRIPT,
    )
    if response_format == "text":
        return PlainTextResponse(TRANSCRIPT)
    return JSONResponse({"text": TRANSCRIPT})


def text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(p.get("text", "") for p in content if isinstance(p, dict))
    return ""


def chunk(completion_id: str, model: str, delta: dict[str, Any], finish: str | None) -> str:
    body = {
        "id": completion_id,
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "model": model,
        "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
    }
    return f"data: {json.dumps(body, ensure_ascii=False)}\n\n"


@app.post("/v1/chat/completions")
async def chat_completions(request: Request) -> Response:
    body = await request.json()
    model = body.get("model", "mock-llm")
    messages = body.get("messages", [])
    user_texts = [text_of(m.get("content")) for m in messages if m.get("role") == "user"]
    last_user = user_texts[-1] if user_texts else ""
    reply = reply_for(last_user)
    record("llm", model=model, stream=bool(body.get("stream")), messages=messages, reply=reply)

    completion_id = f"chatcmpl-{uuid.uuid4().hex}"
    usage = {"prompt_tokens": 1, "completion_tokens": len(reply), "total_tokens": 1 + len(reply)}
    if not body.get("stream"):
        return JSONResponse(
            {
                "id": completion_id,
                "object": "chat.completion",
                "created": int(time.time()),
                "model": model,
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": reply},
                        "finish_reason": "stop",
                    }
                ],
                "usage": usage,
            }
        )

    include_usage = bool((body.get("stream_options") or {}).get("include_usage"))

    async def events() -> AsyncIterator[str]:
        yield chunk(completion_id, model, {"role": "assistant", "content": ""}, None)
        for i in range(0, len(reply), 6):
            yield chunk(completion_id, model, {"content": reply[i : i + 6]}, None)
        yield chunk(completion_id, model, {}, "stop")
        if include_usage:
            final = {
                "id": completion_id,
                "object": "chat.completion.chunk",
                "created": int(time.time()),
                "model": model,
                "choices": [],
                "usage": usage,
            }
            yield f"data: {json.dumps(final)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")


def synthesize(text: str, speed: float) -> np.ndarray:
    """Syllable-like voiced bursts, one per character, so the result is clearly audible."""
    char_samples = int(TTS_SAMPLE_RATE * SECONDS_PER_CHAR / max(speed, 0.25))
    t = np.arange(char_samples) / TTS_SAMPLE_RATE
    envelope = np.sin(np.pi * np.arange(char_samples) / char_samples) ** 2
    bursts = []
    for i, ch in enumerate(text or " "):
        if ch.isspace() or ch in "、。，．,.!?！？「」":
            bursts.append(np.zeros(char_samples))
            continue
        f0 = 170 + 40 * np.sin(i * 0.9)
        voiced = sum(np.sin(2 * np.pi * f0 * k * t) / k for k in range(1, 6))
        bursts.append(envelope * voiced)
    audio = np.concatenate(bursts)
    return (0.3 * 32767 * audio / np.max(np.abs(audio) + 1e-9)).astype(np.int16)


def wav_bytes(pcm: np.ndarray) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TTS_SAMPLE_RATE)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


@app.post("/v1/audio/speech")
async def speech(request: Request) -> Response:
    body = await request.json()
    text = body.get("input", "")
    response_format = body.get("response_format", "mp3")
    if response_format not in SPEECH_MIME_TYPES:
        record("tts", model=body.get("model"), input=text, response_format=response_format, error=True)
        supported = ", ".join(SPEECH_MIME_TYPES)
        return openai_error(400, f"response_format must be one of: {supported}", "unsupported_format")

    pcm = synthesize(text, float(body.get("speed") or 1.0))
    record(
        "tts",
        model=body.get("model"),
        voice=body.get("voice"),
        input=text,
        response_format=response_format,
        audio_seconds=round(len(pcm) / TTS_SAMPLE_RATE, 3),
    )
    data = wav_bytes(pcm) if response_format == "wav" else pcm.tobytes()
    return Response(content=data, media_type=SPEECH_MIME_TYPES[response_format])
