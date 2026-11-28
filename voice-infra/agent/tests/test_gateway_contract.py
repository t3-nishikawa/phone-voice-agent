"""The real livekit-plugins-openai clients against a running model gateway (colab/gateway).

Opt in with the agent's own settings, so this proves the env-only switch:

    MODELS_BASE_URL=http://localhost:8090/v1 MODELS_API_KEY=dev-models-key \\
    STT_MODEL=dropbox-dash/faster-whisper-large-v3-turbo LLM_MODEL=gemma3:4b \\
    TTS_MODEL=koharune-ami TTS_VOICE=Neutral uv run pytest tests/test_gateway_contract.py

Real models answer differently each time, so the checks are the contract and what the known
speech sample says, never exact replies.
"""

import dataclasses
import os
import re
import wave
from pathlib import Path

import numpy as np
import pytest
from livekit import rtc
from livekit.agents import Agent, APIStatusError, llm
from livekit.plugins import openai, silero

from agent.config import Settings
from agent.session import LANGUAGE, build_session

pytestmark = pytest.mark.skipif(
    "MODELS_BASE_URL" not in os.environ, reason="set MODELS_BASE_URL and the model names to a running gateway"
)

SPEECH = Path(__file__).resolve().parents[3] / "tools" / ".data" / "speech_8k.wav"
# The sample says 「紋服の初老の大男は、文士。」; both STT candidates get 大男 right.
SPEECH_WORD = "大男"
JAPANESE = re.compile(r"[぀-ヿ一-鿿]")


@pytest.fixture(scope="module")
def settings() -> Settings:
    return Settings.from_env()


def endpoint(settings: Settings, api_key: str | None = None) -> dict[str, str]:
    return {"base_url": settings.models_base_url, "api_key": api_key or settings.models_api_key}


def speech_sample() -> rtc.AudioFrame:
    assert SPEECH.exists(), f"{SPEECH} is missing; run `uv run python -I fetch_speech.py` in tools/"
    with wave.open(str(SPEECH)) as w:
        data, rate = w.readframes(w.getnframes()), w.getframerate()
    return rtc.AudioFrame(data, rate, 1, len(data) // 2)


async def test_stt_transcribes_the_speech_sample(settings):
    stt = openai.STT(model=settings.stt_model, language=LANGUAGE, **endpoint(settings))
    event = await stt.recognize(buffer=[speech_sample()])
    assert SPEECH_WORD in event.alternatives[0].text


async def test_a_wrong_api_key_fails_with_401(settings):
    stt = openai.STT(model=settings.stt_model, language=LANGUAGE, **endpoint(settings, api_key="wrong"))
    with pytest.raises(APIStatusError) as err:
        await stt.recognize(buffer=[speech_sample()])
    assert err.value.status_code == 401


async def test_llm_streams_a_japanese_reply_with_usage(settings):
    model = openai.LLM(model=settings.llm_model, **endpoint(settings))
    chat_ctx = llm.ChatContext()
    chat_ctx.add_message(role="user", content="営業時間を教えてください。")
    chunks = [c async for c in model.chat(chat_ctx=chat_ctx)]
    text = "".join(c.delta.content for c in chunks if c.delta and c.delta.content)
    assert JAPANESE.search(text), text
    assert len([c for c in chunks if c.delta and c.delta.content]) > 1
    assert any(c.usage for c in chunks)


@pytest.mark.parametrize("response_format", ["wav", "pcm"])
async def test_tts_returns_audible_24khz_speech(settings, response_format):
    tts = openai.TTS(
        model=settings.tts_model, voice=settings.tts_voice, response_format=response_format, **endpoint(settings)
    )
    frames = [ev.frame async for ev in tts.synthesize("テストの音声です。")]
    samples = np.concatenate([np.frombuffer(f.data, dtype=np.int16) for f in frames])
    assert {f.sample_rate for f in frames} == {24000}
    assert 0.5 < len(samples) / 24000 < 5
    assert np.sqrt(np.mean(samples.astype(np.float64) ** 2)) > 300


async def test_tts_with_an_unsupported_format_is_rejected(settings):
    tts = openai.TTS(model=settings.tts_model, voice=settings.tts_voice, response_format="mp3", **endpoint(settings))
    with pytest.raises(APIStatusError) as err:
        [ev async for ev in tts.synthesize("テスト")]
    assert err.value.status_code == 400


async def test_agent_session_answers_a_text_turn_through_the_gateway(settings):
    # MultilingualModel needs the worker's inference executor, so only the E2E covers it.
    vad_settings = dataclasses.replace(settings, turn_detection="vad")
    async with build_session(vad_settings, silero.VAD.load()) as session:
        await session.start(Agent(instructions="test"))
        result = await session.run(user_input="こんにちは")
    result.expect.next_event().is_message(role="assistant")
