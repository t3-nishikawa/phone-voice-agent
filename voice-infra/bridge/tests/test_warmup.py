import asyncio

import numpy as np

from bridge.warmup import warm_up


class Leg:
    closed = False

    async def send_caller_audio(self, samples: np.ndarray) -> None:
        pass

    async def close(self) -> None:
        self.closed = True


def joining(audio: list[np.ndarray], leg: Leg):
    async def join(start, events):
        async def speak():
            for samples in audio:
                await asyncio.sleep(0.01)
                events.agent_audio(samples)

        asyncio.get_running_loop().create_task(speak())
        return leg

    return join


async def test_returns_once_the_agent_speaks_and_hangs_up():
    leg = Leg()
    silence, voice = np.zeros(160, np.int16), np.full(160, 8000, np.int16)
    assert await warm_up(joining([silence, silence, voice], leg), timeout=5)
    assert leg.closed


async def test_silence_times_out_and_still_hangs_up():
    leg = Leg()
    assert not await warm_up(joining([np.zeros(160, np.int16)] * 3, leg), timeout=0.2)
    assert leg.closed
