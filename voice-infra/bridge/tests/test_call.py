import asyncio
import base64
import json

import numpy as np
import pytest

from bridge.call import CallSession, LegEvents, State
from bridge.events import Start
from bridge.ulaw import ulaw_decode, ulaw_encode

CONNECTED = json.dumps({"event": "connected", "protocol": "Call", "version": "1.0.0"})
START = json.dumps(
    {
        "event": "start",
        "start": {
            "accountSid": "AC1",
            "streamSid": "MZ1",
            "callSid": "CA1",
            "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1},
        },
        "streamSid": "MZ1",
    }
)
STOP = json.dumps({"event": "stop", "streamSid": "MZ1", "stop": {"callSid": "CA1"}})


def media(payload: bytes) -> str:
    return json.dumps({"event": "media", "media": {"payload": base64.b64encode(payload).decode()}})


class FakeLeg:
    def __init__(self) -> None:
        self.caller_audio: list[np.ndarray] = []
        self.closed = False

    async def send_caller_audio(self, samples: np.ndarray) -> None:
        self.caller_audio.append(samples)

    async def close(self) -> None:
        self.closed = True


class Call:
    """A CallSession wired to a scripted relay connection and a fake agent leg."""

    def __init__(self, *, fail_join: bool = False) -> None:
        self.inbox: asyncio.Queue[str | None] = asyncio.Queue()
        self.sent: list[dict] = []
        self.leg = FakeLeg()
        self.joined: list[Start] = []
        self.events: LegEvents | None = None
        self.release_join = asyncio.Event()
        self.fail_join = fail_join
        self.session = CallSession(self._incoming(), self._send, self._join, lead_s=0.06)
        self.task = asyncio.create_task(self.session.run())

    async def _incoming(self):
        while (item := await self.inbox.get()) is not None:
            yield item

    async def _send(self, text: str) -> None:
        self.sent.append(json.loads(text))

    async def _join(self, start: Start, events: LegEvents) -> FakeLeg:
        self.joined.append(start)
        self.events = events
        await self.release_join.wait()
        if self.fail_join:
            raise RuntimeError("livekit unavailable")
        return self.leg

    async def feed(self, *messages: str | None) -> None:
        for m in messages:
            await self.inbox.put(m)
        await asyncio.sleep(0.02)

    async def activate(self) -> None:
        await self.feed(CONNECTED, START)
        self.release_join.set()
        await asyncio.sleep(0.01)
        assert self.session.state is State.ACTIVE

    def sent_events(self) -> list[str]:
        return [m["event"] for m in self.sent]

    async def ended(self) -> bool:
        await asyncio.wait_for(asyncio.shield(self.task), timeout=1)
        return True


async def test_start_joins_the_agent_room_for_that_call():
    call = Call()
    await call.feed(CONNECTED, START)
    assert [s.call_sid for s in call.joined] == ["CA1"]
    assert call.session.state is State.JOINING


async def test_caller_audio_is_dropped_while_joining_and_decoded_to_the_agent_once_active():
    call = Call()
    await call.feed(CONNECTED, START, media(b"\x00" * 160))
    call.release_join.set()
    await asyncio.sleep(0.01)
    payload = bytes(range(160))
    await call.feed(media(payload))
    assert len(call.leg.caller_audio) == 1
    np.testing.assert_array_equal(call.leg.caller_audio[0], ulaw_decode(payload))
    assert call.session.dropped_frames == 1


async def test_agent_audio_reaches_twilio_as_160_byte_ulaw_frames_for_the_stream():
    call = Call()
    await call.activate()
    samples = (np.arange(480) * 37 % 20000 - 10000).astype(np.int16)
    call.events.agent_audio(samples[:300])
    call.events.agent_audio(samples[300:])
    await asyncio.sleep(0.02)
    frames = [m for m in call.sent if m["event"] == "media"]
    assert [m["streamSid"] for m in frames] == ["MZ1"] * 3
    assert b"".join(base64.b64decode(m["media"]["payload"]) for m in frames) == ulaw_encode(samples)


async def test_clear_from_the_agent_sends_clear_and_drops_audio_not_yet_sent():
    call = Call()
    await call.activate()
    call.events.agent_audio(np.full(8000, 3000, dtype=np.int16))
    await asyncio.sleep(0.1)
    call.events.clear()
    await asyncio.sleep(0.2)
    assert call.sent_events()[-1] == "clear"
    assert call.sent_events().count("media") < 15


@pytest.mark.parametrize(
    "end",
    [
        lambda call: call.feed(STOP),
        lambda call: call.feed(None),
        lambda call: asyncio.sleep(0, call.events.ended("agent left the room")),
    ],
    ids=["twilio-stop", "relay-closed", "agent-left"],
)
async def test_call_ends_and_closes_the_agent_leg(end):
    call = Call()
    await call.activate()
    await end(call)
    assert await call.ended()
    assert call.leg.closed
    assert call.session.state is State.ENDED


async def test_a_failed_join_ends_the_call():
    call = Call(fail_join=True)
    await call.feed(CONNECTED, START)
    call.release_join.set()
    assert await call.ended()


async def test_stop_while_joining_ends_the_call_without_waiting_for_the_room():
    call = Call()
    await call.feed(CONNECTED, START, STOP)
    assert await call.ended()
    assert not call.leg.closed, "the leg was never handed over, so there is nothing to close"


async def test_unknown_and_malformed_messages_do_not_end_the_call():
    call = Call()
    await call.activate()
    await call.feed(json.dumps({"event": "future-event"}), "{not json", media(bytes(160)))
    assert call.session.state is State.ACTIVE
    assert len(call.leg.caller_audio) == 1
