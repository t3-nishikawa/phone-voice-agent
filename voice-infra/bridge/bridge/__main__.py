import asyncio
import functools
import logging
import signal

from livekit import api

from . import livekit_leg
from .config import Settings
from .pool import run_pool
from .warmup import warm_up


async def main() -> None:
    settings = Settings.from_env()
    task = asyncio.current_task()
    assert task is not None
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, task.cancel)
    async with api.LiveKitAPI(settings.livekit_url, settings.livekit_api_key, settings.livekit_api_secret) as lkapi:
        join = functools.partial(livekit_leg.join, settings, lkapi)
        await warm_up(join)
        await run_pool(settings, join)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("bridge").setLevel(logging.INFO)
    try:
        asyncio.run(main())
    except asyncio.CancelledError:
        pass
