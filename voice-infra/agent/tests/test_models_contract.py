"""The real livekit-plugins-openai clients against the running mock model server."""

import json
import os
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

import numpy as np
import pytest
from livekit import rtc
from livekit.agents import Agent, APIStatusError, llm
from livekit.plugins import openai, silero

from agent.config import Settings
from agent.session import build_session

MOCK_DIR = Path(__file__).resolve().parents[3] / "tools" / "mock_models"
API_KEY = "contract-test-key"
TRANSCRIPT = "明日の天気を教えてください。"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def mock_server(tmp_path_factory):
    log_path = tmp_path_factory.mktemp("mock") / "requests.jsonl"
    port = free_port()
    proc = subprocess.Popen(
        ["uv", "run", "--frozen", "uvicorn", "server:app", "--port", str(port)],
        cwd=MOCK_DIR,
        env={**os.environ, "MODELS_API_KEY": API_KEY, "MOCK_LOG_PATH": str(log_path)},
    )
    deadline = time.monotonic() + 30
    while True:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=1)
            break
        except OSError:
            assert proc.poll() is None and time.monotonic() < deadline, "mock server did not start"
            time.sleep(0.2)
    yield f"http://127.0.0.1:{port}/v1", log_path
    proc.terminate()
    proc.wait(timeout=10)


def logged(log_path: Path, endpoint: str) -> list[dict]:
    lines = log_path.read_text(encoding="utf-8").splitlines()
    return [r for r in map(json.loads, lines) if r["endpoint"] == endpoint]


def speech_frame(seconds: float, sample_rate: int = 16000) -> rtc.AudioFrame:
    t = np.arange(int(seconds * sample_rate)) / sample_rate
    samples = (5000 * np.sin(2 * np.pi * 220 * t)).astype(np.int16)
    return rtc.AudioFrame(samples.tobytes(), sample_rate, 1, len(samples))


async def test_stt_posts_wav_with_the_language_and_gets_the_transcript(mock_server):
    base_url, log_path = mock_server
    stt = openai.STT(model="mock-stt", language="ja", base_url=base_url, api_key=API_KEY)
    event = await stt.recognize(buffer=[speech_frame(1.0)])
    assert event.alternatives[0].text == TRANSCRIPT
    request = logged(log_path, "stt")[-1]
    assert (request["model"], request["language"]) == ("mock-stt", "ja")
    assert request["audio_seconds"] == pytest.approx(1.0, abs=0.01)


async def test_stt_with_a_wrong_api_key_fails_with_401(mock_server):
    base_url, _ = mock_server
    stt = openai.STT(model="mock-stt", language="ja", base_url=base_url, api_key="wrong")
    with pytest.raises(APIStatusError) as err:
        await stt.recognize(buffer=[speech_frame(0.2)])
    assert err.value.status_code == 401


async def test_llm_streams_a_reply_that_quotes_the_last_user_turn(mock_server):
    base_url, log_path = mock_server
    model = openai.LLM(model="mock-llm", base_url=base_url, api_key=API_KEY)
    chat_ctx = llm.ChatContext()
    chat_ctx.add_message(role="user", content=TRANSCRIPT)
    chunks = [c async for c in model.chat(chat_ctx=chat_ctx)]
    text = "".join(c.delta.content for c in chunks if c.delta and c.delta.content)
    assert f"「{TRANSCRIPT}」" in text
    assert len([c for c in chunks if c.delta and c.delta.content]) > 1
    assert any(c.usage for c in chunks)
    assert logged(log_path, "llm")[-1]["stream"] is True


@pytest.mark.parametrize("response_format", ["wav", "pcm"])
async def test_tts_returns_audio_whose_length_follows_the_text(mock_server, response_format):
    base_url, log_path = mock_server
    tts = openai.TTS(
        model="mock-tts", voice="default", response_format=response_format,
        base_url=base_url, api_key=API_KEY,
    )
    text = "テストの音声です。"
    frames = [ev.frame async for ev in tts.synthesize(text)]
    samples = np.concatenate([np.frombuffer(f.data, dtype=np.int16) for f in frames])
    assert {f.sample_rate for f in frames} == {24000}
    assert len(samples) / 24000 == pytest.approx(len(text) * 0.12, abs=0.05)
    assert np.sqrt(np.mean(samples.astype(np.float64) ** 2)) > 1000
    assert logged(log_path, "tts")[-1]["response_format"] == response_format


async def test_tts_with_an_unsupported_format_is_rejected(mock_server):
    base_url, _ = mock_server
    tts = openai.TTS(model="mock-tts", response_format="mp3", base_url=base_url, api_key=API_KEY)
    with pytest.raises(APIStatusError) as err:
        [ev async for ev in tts.synthesize("テスト")]
    assert err.value.status_code == 400


async def test_agent_session_answers_a_text_turn_through_the_mock(mock_server):
    # MultilingualModel needs the worker's inference executor, so only the E2E covers it.
    base_url, log_path = mock_server
    settings = Settings(models_base_url=base_url, models_api_key=API_KEY, turn_detection="vad")
    async with build_session(settings, silero.VAD.load()) as session:
        await session.start(Agent(instructions="test"))
        result = await session.run(user_input="こんにちは")
    result.expect.next_event().is_message(role="assistant")
    assert "「こんにちは」" in logged(log_path, "llm")[-1]["reply"]


def test_worker_module_registers_the_named_rtc_session(monkeypatch):
    monkeypatch.setenv("MODELS_BASE_URL", "http://mock:8000/v1")
    monkeypatch.setenv("MODELS_API_KEY", API_KEY)
    monkeypatch.setenv("AGENT_NAME", "contract-agent")
    import agent.main

    assert agent.main.server._agent_name == "contract-agent"
