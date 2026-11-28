"""Drives the relay the way Twilio does: webhook, then a Media Streams WebSocket.

Like Twilio, it sends one 20 ms μ-law frame every 20 ms for the whole call (silence
unless speech is queued), and it records every message it receives with its arrival time.
"""

import asyncio
import base64
import json
import uuid
import xml.etree.ElementTree as ET
from collections import deque
from dataclasses import dataclass

import aiohttp
import numpy as np

from bridge.ulaw import ulaw_decode, ulaw_encode

FRAME_SAMPLES = 160
FRAME_SECONDS = 0.02
VOICED_RMS = 300.0
SILENCE = ulaw_encode(np.zeros(FRAME_SAMPLES, dtype=np.int16))


@dataclass(frozen=True)
class Received:
    at: float
    event: str
    voiced: bool = False


def is_voiced(payload: bytes) -> bool:
    samples = ulaw_decode(payload).astype(np.float64)
    return bool(np.sqrt(np.mean(samples**2)) > VOICED_RMS)


def stream_url_from_twiml(twiml: str) -> str:
    stream = ET.fromstring(twiml).find("./Connect/Stream")
    if stream is None or "url" not in stream.attrib:
        raise ValueError(f"TwiML has no <Connect><Stream url>: {twiml}")
    return stream.attrib["url"]


class FakeTwilioCall:
    def __init__(self, http: aiohttp.ClientSession, relay_url: str) -> None:
        self.http = http
        self.relay_url = relay_url.rstrip("/")
        self.call_sid = "CA" + uuid.uuid4().hex
        self.stream_sid = "MZ" + uuid.uuid4().hex
        self.received: list[Received] = []
        self.started_at = 0.0
        self.closed = asyncio.Event()
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._outgoing: deque[bytes] = deque()
        self._spoken: deque[asyncio.Future[float]] = deque()
        self._tasks: list[asyncio.Task[None]] = []
        self._sequence = 0

    async def twiml(self) -> str:
        form = {"CallSid": self.call_sid, "AccountSid": "AC" + "0" * 32, "From": "+815000000000", "To": "+815011112222"}
        async with self.http.post(f"{self.relay_url}/twiml", data=form) as response:
            response.raise_for_status()
            return await response.text()

    async def connect(self, stream_url: str) -> None:
        self._ws = await self.http.ws_connect(stream_url)
        await self._send({"event": "connected", "protocol": "Call", "version": "1.0.0"})
        await self._send(
            {
                "event": "start",
                "start": {
                    "accountSid": "AC" + "0" * 32,
                    "streamSid": self.stream_sid,
                    "callSid": self.call_sid,
                    "tracks": ["inbound"],
                    "customParameters": {},
                    "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1},
                },
            }
        )
        self.started_at = asyncio.get_running_loop().time()
        self._tasks = [asyncio.create_task(self._send_media()), asyncio.create_task(self._receive())]

    def say(self, samples: np.ndarray) -> "asyncio.Future[float]":
        """Queue 8 kHz speech; resolves with the time its last frame was sent."""
        whole = len(samples) - len(samples) % FRAME_SAMPLES
        for i in range(0, whole, FRAME_SAMPLES):
            self._outgoing.append(ulaw_encode(samples[i : i + FRAME_SAMPLES]))
        done: asyncio.Future[float] = asyncio.get_running_loop().create_future()
        self._spoken.append(done)
        self._outgoing.append(b"")
        return done

    async def stop(self) -> None:
        if not self.closed.is_set():
            await self._send({"event": "stop", "stop": {"accountSid": "AC" + "0" * 32, "callSid": self.call_sid}})
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        if self._ws is not None:
            await self._ws.close()

    def events(self, name: str, after: float = 0.0) -> list[Received]:
        return [r for r in self.received if r.event == name and r.at >= after]

    def voiced(self, after: float = 0.0, before: float = float("inf")) -> list[Received]:
        return [r for r in self.received if r.voiced and after <= r.at < before]

    async def _send(self, message: dict) -> None:
        assert self._ws is not None
        await self._ws.send_str(json.dumps({**message, "streamSid": self.stream_sid, "sequenceNumber": str(self._sequence)}))
        self._sequence += 1

    async def _send_media(self) -> None:
        loop = asyncio.get_running_loop()
        chunk = 0
        while not self.closed.is_set():
            payload = self._outgoing.popleft() if self._outgoing else SILENCE
            if payload == b"":
                self._spoken.popleft().set_result(loop.time())
                continue
            media = {"track": "inbound", "chunk": str(chunk), "timestamp": str(chunk * 20), "payload": base64.b64encode(payload).decode()}
            try:
                await self._send({"event": "media", "media": media})
            except aiohttp.ClientConnectionResetError:
                return
            chunk += 1
            await asyncio.sleep(max(0.0, self.started_at + chunk * FRAME_SECONDS - loop.time()))

    async def _receive(self) -> None:
        assert self._ws is not None
        loop = asyncio.get_running_loop()
        try:
            async for message in self._ws:
                if message.type != aiohttp.WSMsgType.TEXT:
                    break
                data = json.loads(message.data)
                voiced = data["event"] == "media" and is_voiced(base64.b64decode(data["media"]["payload"]))
                self.received.append(Received(loop.time(), data["event"], voiced))
        finally:
            self.closed.set()
