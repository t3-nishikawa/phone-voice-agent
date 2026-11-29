"""One call into the agent before the bridge takes real ones.

A fresh bridge process pays WebRTC's setup on its first join, and a fresh agent its cold path on
its first reply: measured on Colab, that made the first call's greeting about 2 s late. The
warm-up call pays both, and the pool opens only after it.
"""

import asyncio
import logging
import uuid

import numpy as np

from .call import JoinLeg
from .events import Start

log = logging.getLogger("bridge.warmup")

VOICED_PEAK = 1000  # int16; the agent's track carries zeros until it speaks


class _Greeting:
    """LegEvents that wait for the agent's first voiced audio."""

    def __init__(self) -> None:
        self.done = asyncio.Event()
        self.heard = False
        self.reason = ""

    def agent_audio(self, samples: np.ndarray) -> None:
        if np.abs(samples).max(initial=0) > VOICED_PEAK:
            self.heard = True
            self.done.set()

    def clear(self) -> None:
        pass

    def ended(self, reason: str) -> None:
        self.reason = reason
        self.done.set()


async def warm_up(join: JoinLeg, timeout: float = 60) -> bool:
    """Place one call, wait for the agent's greeting, hang up. Returns whether it was heard."""
    greeting = _Greeting()
    leg = await join(Start(stream_sid="", call_sid=f"warmup-{uuid.uuid4().hex}", account_sid=""), greeting)
    try:
        await asyncio.wait_for(greeting.done.wait(), timeout)
    except TimeoutError:
        greeting.reason = f"nothing within {timeout:.0f}s"
    finally:
        await leg.close()
    if greeting.heard:
        log.info("warm-up call heard the agent's greeting")
    else:
        log.warning("warm-up call did not hear the agent's greeting: %s", greeting.reason)
    return greeting.heard
