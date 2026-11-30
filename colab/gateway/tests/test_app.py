"""The gateway's HTTP contract, with fake models and a fake Ollama (no GPU needed)."""

import io
import json
import wave

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from gateway.app import TTS_SAMPLE_RATE, create_app

API_KEY = "test-key"
AUTH = {"Authorization": f"Bearer {API_KEY}"}
SSE_LINES = [
    'data: {"choices":[{"index":0,"delta":{"role":"assistant","content":""}}]}',
    "",
    'data: {"choices":[{"index":0,"delta":{"content":"はい、"}}]}',
    "",
    'data: {"choices":[{"index":0,"delta":{"content":"承知しました。"}}]}',
    "",
    'data: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}',
    "",
    "data: [DONE]",
    "",
]


class FakeSTT:
    model_id = "fake-stt"

    def __init__(self) -> None:
        self.calls: list[tuple[int, str | None, str | None]] = []

    def transcribe(self, wav: bytes, language: str | None, prompt: str | None) -> str:
        self.calls.append((len(wav), language, prompt))
        return "こんにちは"


class FakeTTS:
    model_id = "fake-tts"
    voices = ("Neutral", "Happy")

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, float]] = []

    def synthesize(self, text: str, voice: str, speed: float) -> np.ndarray:
        self.calls.append((text, voice, speed))
        return np.full(TTS_SAMPLE_RATE // 2, 1000, dtype=np.int16)


@pytest.fixture
def ollama_requests() -> list[httpx.Request]:
    return []


@pytest.fixture
def client(ollama_requests):
    def ollama(request: httpx.Request) -> httpx.Response:
        ollama_requests.append(request)
        body = json.loads(request.content)
        if body["model"] != "fake-llm":
            return httpx.Response(404, json={"error": {"message": f"model '{body['model']}' not found"}})
        if body.get("stream"):
            text = "\n".join(SSE_LINES) + "\n"
            return httpx.Response(200, text=text, headers={"content-type": "text/event-stream"})
        message = {"role": "assistant", "content": "はい、承知しました。"}
        return httpx.Response(200, json={"choices": [{"index": 0, "message": message, "finish_reason": "stop"}]})

    stt, tts = FakeSTT(), FakeTTS()
    upstream = httpx.AsyncClient(transport=httpx.MockTransport(ollama), base_url="http://ollama")
    app = create_app(api_key=API_KEY, stt=stt, tts=tts, llm_model="fake-llm", ollama=upstream)
    with TestClient(app) as c:
        c.stt, c.tts = stt, tts
        yield c


def one_second_wav() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(np.zeros(16000, dtype=np.int16).tobytes())
    return buf.getvalue()


def logged(client: TestClient) -> list[dict]:
    return [json.loads(line) for line in client.get("/requests", headers=AUTH).text.splitlines()]


def transcribe(client: TestClient, **form: str) -> httpx.Response:
    files = {"file": ("file.wav", one_second_wav(), "audio/wav")}
    return client.post("/v1/audio/transcriptions", headers=AUTH, files=files, data={"model": "fake-stt", **form})


def speak(client: TestClient, **body) -> httpx.Response:
    defaults = {"model": "fake-tts", "voice": "Neutral", "input": "テストです。", "response_format": "wav"}
    return client.post("/v1/audio/speech", headers=AUTH, json={**defaults, **body})


def test_healthz_is_open_and_everything_else_needs_the_key(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/v1/models").status_code == 401
    wrong = client.get("/v1/models", headers={"Authorization": "Bearer nope"})
    assert wrong.status_code == 401
    assert wrong.json()["error"]["code"] == "invalid_api_key"


def test_models_lists_what_the_gateway_serves(client):
    ids = [m["id"] for m in client.get("/v1/models", headers=AUTH).json()["data"]]
    assert ids == ["fake-stt", "fake-llm", "fake-tts"]


def test_transcription_answers_json_or_text_and_logs_the_time(client):
    assert transcribe(client, language="ja", prompt="電話").json() == {"text": "こんにちは"}
    assert transcribe(client, response_format="text").text == "こんにちは"
    assert client.stt.calls[0][1:] == ("ja", "電話")
    entry = logged(client)[0]
    assert (entry["endpoint"], entry["text"], entry["audio_seconds"]) == ("stt", "こんにちは", 1.0)
    assert entry["seconds"] >= 0


@pytest.mark.parametrize(
    ("form", "status", "code"),
    [({"model": "whisper-1"}, 404, "model_not_found"), ({"response_format": "srt"}, 400, "unsupported_format")],
)
def test_transcription_rejects_an_unknown_model_or_format(client, form, status, code):
    response = transcribe(client, **form)
    assert (response.status_code, response.json()["error"]["code"]) == (status, code)
    assert client.stt.calls == []


def test_streamed_chat_is_relayed_line_for_line_and_timed(client, ollama_requests):
    body = {"model": "fake-llm", "stream": True, "messages": [{"role": "user", "content": "予約を"}]}
    response = client.post("/v1/chat/completions", headers=AUTH, json=body)
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.text.split("\n") == SSE_LINES + [""]
    assert json.loads(ollama_requests[0].content) == {**body, "reasoning_effort": "none"}
    entry = logged(client)[0]
    assert (entry["reply"], entry["messages"]) == ("はい、承知しました。", body["messages"])
    assert 0 <= entry["first_token_s"] <= entry["seconds"]


def test_chat_keeps_the_reasoning_effort_a_client_sets(client, ollama_requests):
    body = {"model": "fake-llm", "stream": True, "reasoning_effort": "low", "messages": []}
    client.post("/v1/chat/completions", headers=AUTH, json=body)
    assert json.loads(ollama_requests[0].content)["reasoning_effort"] == "low"


def test_unstreamed_chat_is_relayed(client):
    body = {"model": "fake-llm", "messages": [{"role": "user", "content": "予約を"}]}
    response = client.post("/v1/chat/completions", headers=AUTH, json=body)
    assert response.json()["choices"][0]["message"]["content"] == "はい、承知しました。"
    assert logged(client)[0]["reply"] == "はい、承知しました。"


def test_chat_errors_from_ollama_pass_through(client):
    body = {"model": "missing", "stream": True, "messages": []}
    response = client.post("/v1/chat/completions", headers=AUTH, json=body)
    assert response.status_code == 404
    assert "not found" in response.json()["error"]["message"]
    assert logged(client)[0]["status"] == 404


def test_speech_is_24khz_mono_wav_or_raw_pcm(client):
    wav = speak(client, speed=1.5)
    assert wav.headers["content-type"] == "audio/wav"
    with wave.open(io.BytesIO(wav.content)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (TTS_SAMPLE_RATE, 1, 2)
        assert w.getnframes() == TTS_SAMPLE_RATE // 2
    pcm = speak(client, response_format="pcm", voice="Happy")
    assert pcm.headers["content-type"] == "audio/pcm"
    assert len(pcm.content) == 2 * (TTS_SAMPLE_RATE // 2)
    assert client.tts.calls == [("テストです。", "Neutral", 1.5), ("テストです。", "Happy", 1.0)]
    entry = logged(client)[0]
    assert (entry["endpoint"], entry["input"], entry["audio_seconds"]) == ("tts", "テストです。", 0.5)
    assert entry["first_audio_s"] >= 0


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        ({"model": "tts-1"}, 404, "model_not_found"),
        ({"response_format": "mp3"}, 400, "unsupported_format"),
        ({"voice": "alloy"}, 400, "invalid_voice"),
        ({"input": "  "}, 400, "invalid_input"),
        ({"speed": 5}, 400, "invalid_speed"),
    ],
)
def test_speech_rejects_bad_requests_before_synthesizing(client, body, status, code):
    response = speak(client, **body)
    assert (response.status_code, response.json()["error"]["code"]) == (status, code)
    assert client.tts.calls == []


def test_request_log_is_in_arrival_order(client):
    transcribe(client)
    client.post("/v1/chat/completions", headers=AUTH, json={"model": "fake-llm", "stream": True, "messages": []})
    speak(client)
    assert [e["endpoint"] for e in logged(client)] == ["stt", "llm", "tts"]
