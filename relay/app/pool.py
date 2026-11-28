import asyncio
from collections import deque
from dataclasses import dataclass, field

from fastapi import WebSocket


def _new_future() -> asyncio.Future[WebSocket]:
    return asyncio.get_running_loop().create_future()


@dataclass(eq=False)
class IdleBridge:
    ws: WebSocket
    peer: asyncio.Future[WebSocket] = field(default_factory=_new_future)


class BridgePool:
    """FIFO of idle bridge connections. The only owner of idle bridges."""

    def __init__(self) -> None:
        self._idle: deque[IdleBridge] = deque()
        self._waiters: deque[asyncio.Future[IdleBridge]] = deque()

    def __len__(self) -> int:
        return len(self._idle)

    def add(self, bridge: IdleBridge) -> None:
        while self._waiters:
            waiter = self._waiters.popleft()
            if not waiter.done():
                waiter.set_result(bridge)
                return
        self._idle.append(bridge)

    def discard(self, bridge: IdleBridge) -> None:
        if bridge in self._idle:
            self._idle.remove(bridge)

    async def acquire(self, timeout: float) -> IdleBridge | None:
        if self._idle:
            return self._idle.popleft()
        waiter: asyncio.Future[IdleBridge] = asyncio.get_running_loop().create_future()
        self._waiters.append(waiter)
        await asyncio.wait([waiter], timeout=timeout)
        if waiter.done():
            return waiter.result()
        waiter.cancel()
        self._waiters.remove(waiter)
        return None
