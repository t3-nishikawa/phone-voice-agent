"""One phone call: Twilio events from the relay on one side, the agent's room on the other."""

import asyncio
import contextlib
import enum
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Protocol

import numpy as np

from .events import Connected, Dtmf, InvalidEvent, Mark, Media, Start, Stop, TwilioEvent, parse_event
from .outbound import Outbound, Send
from .ulaw import ulaw_decode

log = logging.getLogger("bridge.call")


class State(enum.Enum):
    AWAITING_START = "awaiting_start"
    JOINING = "joining"
    ACTIVE = "active"
    ENDED = "ended"


class LegEvents(Protocol):
    """What the agent side reports back to the call."""

    def agent_audio(self, samples: np.ndarray) -> None: ...
    def clear(self) -> None: ...
    def ended(self, reason: str) -> None: ...


class AgentLeg(Protocol):
    async def send_caller_audio(self, samples: np.ndarray) -> None: ...
    async def close(self) -> None: ...


JoinLeg = Callable[[Start, LegEvents], Awaitable[AgentLeg]]


class CallSession:
    def __init__(self, incoming: AsyncIterator[str], send: Send, join: JoinLeg, lead_s: float):
        self._incoming = incoming
        self._send = send
        self._join = join
        self._lead_s = lead_s
        self.state = State.AWAITING_START
        self._ended = asyncio.Event()
        self._leg: AgentLeg | None = None
        self._outbound: Outbound | None = None
        self._tasks: list[asyncio.Task[None]] = []
        self.call_sid = ""
        self.dropped_frames = 0

    async def run(self) -> None:
        self._spawn(self._read())
        try:
            await self._ended.wait()
        finally:
            self.state = State.ENDED
            for task in self._tasks:
                task.cancel()
            await asyncio.gather(*self._tasks, return_exceptions=True)
            if self._leg is not None:
                await self._leg.close()
            log.info("call %s ended (dropped %d frames while joining)", self.call_sid, self.dropped_frames)

    # LegEvents

    def agent_audio(self, samples: np.ndarray) -> None:
        if self.state is State.ACTIVE and self._outbound is not None:
            self._outbound.push_audio(samples)

    def clear(self) -> None:
        if self.state is State.ACTIVE and self._outbound is not None:
            self._outbound.clear()

    def ended(self, reason: str) -> None:
        if not self._ended.is_set():
            log.info("call %s ending: %s", self.call_sid, reason)
            self._ended.set()

    # Twilio side

    def _spawn(self, coro: Awaitable[None]) -> None:
        self._tasks.append(asyncio.ensure_future(coro))

    async def _read(self) -> None:
        async for text in self._incoming:
            try:
                event = parse_event(text)
            except InvalidEvent as e:
                log.warning("ignoring %s", e)
                continue
            if event is None:
                log.debug("ignoring unknown Twilio event: %.120s", text)
                continue
            await self._handle(event)
        self.ended("relay connection closed")

    async def _handle(self, event: TwilioEvent) -> None:
        match self.state, event:
            case _, Stop():
                self.ended("stop")
            case State.AWAITING_START, Start():
                self.call_sid = event.call_sid
                self.state = State.JOINING
                self._outbound = Outbound(self._send, event.stream_sid, self._lead_s)
                self._spawn(self._outbound.run())
                self._spawn(self._join_agent(event))
            case State.ACTIVE, Media(payload=payload):
                assert self._leg is not None
                await self._leg.send_caller_audio(ulaw_decode(payload))
            case State.JOINING, Media():
                self.dropped_frames += 1
            case _, Connected():
                pass
            case _, Mark(name=name):
                log.debug("mark %s", name)
            case _, Dtmf(digit=digit):
                log.info("call %s dtmf %s", self.call_sid, digit)
            case state, _:
                log.warning("ignoring %s in state %s", type(event).__name__, state.value)

    async def _join_agent(self, start: Start) -> None:
        try:
            leg = await self._join(start, self)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("joining the agent room failed for call %s", start.call_sid)
            self.ended("join failed")
            return
        if self.state is State.ENDED:
            with contextlib.suppress(Exception):
                await leg.close()
            return
        self._leg = leg
        self.state = State.ACTIVE
        log.info("call %s active", start.call_sid)
