"""Agent audio toward Twilio: 20 ms μ-law frames, paced in real time."""

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable

import numpy as np

from .events import clear_message, media_message
from .ulaw import ulaw_encode

FRAME_SAMPLES = 160
FRAME_SECONDS = FRAME_SAMPLES / 8000

Send = Callable[[str], Awaitable[None]]


class Rechunker:
    """Regroups int16 samples of any frame size into FRAME_SAMPLES-long frames."""

    def __init__(self) -> None:
        self._rest = np.empty(0, dtype=np.int16)

    def push(self, samples: np.ndarray) -> list[np.ndarray]:
        buffered = np.concatenate([self._rest, samples.astype(np.int16, copy=False)])
        whole = len(buffered) - len(buffered) % FRAME_SAMPLES
        self._rest = buffered[whole:]
        return [buffered[i : i + FRAME_SAMPLES] for i in range(0, whole, FRAME_SAMPLES)]

    def reset(self) -> None:
        self._rest = np.empty(0, dtype=np.int16)


class Outbound:
    """Owns everything sent to Twilio, so media and clear go out in order.

    Twilio plays what it receives and buffers the rest, so frames are released at the
    playback rate and never more than `lead_s` ahead. That keeps the phone-side buffer
    small enough that a barge-in only has to drop what is still queued here.
    """

    def __init__(self, send: Send, stream_sid: str, lead_s: float) -> None:
        self._send = send
        self._stream_sid = stream_sid
        self._lead_s = lead_s
        self._rechunker = Rechunker()
        self._frames: deque[bytes] = deque()
        self._clear_pending = False
        self._wake = asyncio.Event()
        self._playhead: float | None = None
        self._generation = 0

    def push_audio(self, samples: np.ndarray) -> None:
        for frame in self._rechunker.push(samples):
            self._frames.append(ulaw_encode(frame))
        self._wake.set()

    def clear(self) -> None:
        self._frames.clear()
        self._rechunker.reset()
        self._playhead = None
        self._generation += 1
        self._clear_pending = True
        self._wake.set()

    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            if self._clear_pending:
                self._clear_pending = False
                await self._send(clear_message(self._stream_sid))
                continue
            if not self._frames:
                self._wake.clear()
                await self._wake.wait()
                continue
            generation = self._generation
            now = loop.time()
            playhead = now if self._playhead is None else max(self._playhead, now)
            delay = playhead - self._lead_s - now
            if delay > 0:
                await asyncio.sleep(delay)
                if generation != self._generation:
                    continue
            await self._send(media_message(self._stream_sid, self._frames.popleft()))
            if generation == self._generation:
                self._playhead = playhead + FRAME_SECONDS
