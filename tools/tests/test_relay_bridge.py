"""Fake Twilio <-> real relay (subprocess) <-> real bridge pool, with LiveKit replaced by an echo.

Everything on the Twilio side of the bridge runs for real; the agent room is an echo leg
that plays the caller's audio straight back, so audio has to cross the whole path twice.
"""

import asyncio
import contextlib
import os
import socket
import subprocess
from pathlib import Path

import aiohttp
import numpy as np
import pytest

from bridge.call import LegEvents
from bridge.config import Settings
from bridge.events import Start
from bridge.pool import run_pool
from fake_twilio.client import FakeTwilioCall, stream_url_from_twiml, twilio_signature

RELAY_DIR = Path(__file__).resolve().parents[2] / "relay"
TOKEN = "integration-token"
TWILIO_AUTH_TOKEN = "integration-twilio-auth-token"
POOL_SIZE = 2


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def idle_bridges(http: aiohttp.ClientSession, relay_url: str) -> int:
    async with http.get(f"{relay_url}/healthz") as response:
        return (await response.json())["idle_bridges"]


async def wait_for_idle(http: aiohttp.ClientSession, relay_url: str, expected: int, timeout: float = 10) -> None:
    async with asyncio.timeout(timeout):
        while await idle_bridges(http, relay_url) != expected:
            await asyncio.sleep(0.05)


@contextlib.asynccontextmanager
async def running_relay(**env: str):
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        ["uv", "run", "--frozen", "uvicorn", "app.main:create_app_from_env", "--factory", "--port", str(port)],
        cwd=RELAY_DIR,
        env={**os.environ, "BRIDGE_TOKEN": TOKEN, "RELAY_ACQUIRE_TIMEOUT_S": "2", **env},
    )
    async with aiohttp.ClientSession() as http:
        async with asyncio.timeout(30):
            while True:
                try:
                    await idle_bridges(http, url)
                    break
                except aiohttp.ClientError:
                    await asyncio.sleep(0.1)
    try:
        yield url
    finally:
        proc.terminate()
        proc.wait(timeout=10)


@pytest.fixture
async def relay_url():
    async with running_relay() as url:
        yield url


class EchoLeg:
    def __init__(self, events: LegEvents, closed: list[str], call_sid: str) -> None:
        self.events = events
        self.closed = closed
        self.call_sid = call_sid

    async def send_caller_audio(self, samples: np.ndarray) -> None:
        self.events.agent_audio(samples)

    async def close(self) -> None:
        self.closed.append(self.call_sid)


async def test_a_call_crosses_relay_and_bridge_both_ways_and_the_pool_refills(relay_url):
    joined: list[str] = []
    closed: list[str] = []

    async def join(start: Start, events: LegEvents) -> EchoLeg:
        joined.append(start.call_sid)
        return EchoLeg(events, closed, start.call_sid)

    ws_url = relay_url.replace("http://", "ws://") + "/bridge"
    settings = Settings(
        relay_url=ws_url, bridge_token=TOKEN, livekit_url="", livekit_api_key="", livekit_api_secret="",
        pool_size=POOL_SIZE,
    )
    bridge = asyncio.create_task(run_pool(settings, join))
    async with aiohttp.ClientSession() as http:
        await wait_for_idle(http, relay_url, POOL_SIZE)

        call = FakeTwilioCall(http, relay_url)
        stream_url = stream_url_from_twiml(await call.twiml())
        assert stream_url == relay_url.replace("http://", "ws://") + "/twilio"
        await call.connect(stream_url)
        await wait_for_idle(http, relay_url, POOL_SIZE)

        t = np.arange(8000) / 8000
        spoken_at = await call.say((6000 * np.sin(2 * np.pi * 300 * t)).astype(np.int16))
        await asyncio.sleep(0.3)
        echoed = call.voiced()
        assert 45 <= len(echoed) <= 50
        assert echoed[-1].at - spoken_at < 0.2

        await call.stop()
        async with asyncio.timeout(5):
            while closed != [call.call_sid]:
                await asyncio.sleep(0.05)
        await wait_for_idle(http, relay_url, POOL_SIZE)

    assert joined == [call.call_sid]
    bridge.cancel()
    await asyncio.gather(bridge, return_exceptions=True)


async def test_a_call_is_hung_up_when_the_bridge_pool_is_empty(relay_url):
    async with aiohttp.ClientSession() as http:
        call = FakeTwilioCall(http, relay_url)
        await call.connect(stream_url_from_twiml(await call.twiml()))
        async with asyncio.timeout(5):
            await call.closed.wait()
        assert call.received == []
        await call.stop()


def test_signature_matches_twilio_documented_example():
    # The vector relay/tests/test_relay.py checks the relay's validator against.
    # https://www.twilio.com/docs/usage/security#validating-requests
    params = {
        "CallSid": "CA1234567890ABCDE",
        "Caller": "+12349013030",
        "Digits": "1234",
        "From": "+12349013030",
        "To": "+18005551212",
    }
    assert twilio_signature("12345", "https://mycompany.com/myapp.php?foo=1&bar=2", params) == "0/KCTR6DLpKmkAf8muzZqo1nDgQ="


async def test_a_relay_that_checks_signatures_takes_signed_calls_only():
    # Without RELAY_PUBLIC_URL the relay checks against the URL it was reached at, as a client signs it.
    async with running_relay(TWILIO_AUTH_TOKEN=TWILIO_AUTH_TOKEN) as url, aiohttp.ClientSession() as http:
        signed = FakeTwilioCall(http, url, TWILIO_AUTH_TOKEN)
        stream_url = stream_url_from_twiml(await signed.twiml())
        await signed.connect(stream_url)  # accepted; with no bridge in the pool the relay then hangs up
        async with asyncio.timeout(5):
            await signed.closed.wait()
        await signed.stop()

        for call in (FakeTwilioCall(http, url), FakeTwilioCall(http, url, "another-account-token")):
            with pytest.raises(aiohttp.ClientResponseError) as webhook:
                await call.twiml()
            assert webhook.value.status == 403
            with pytest.raises(aiohttp.WSServerHandshakeError):
                await call.connect(stream_url)
