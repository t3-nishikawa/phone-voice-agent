"""Keeps POOL_SIZE idle WebSocket connections open to the relay; each one carries one call."""

import asyncio
import logging
from collections.abc import AsyncIterator

import aiohttp

from .call import CallSession, JoinLeg
from .config import Settings

log = logging.getLogger("bridge.pool")

MAX_BACKOFF_S = 10.0


async def _texts(first: str, ws: aiohttp.ClientWebSocketResponse) -> AsyncIterator[str]:
    yield first
    async for message in ws:
        if message.type == aiohttp.WSMsgType.TEXT:
            yield message.data
        elif message.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.ERROR):
            return


async def _serve_call(ws: aiohttp.ClientWebSocketResponse, first: str, settings: Settings, join: JoinLeg) -> None:
    session = CallSession(_texts(first, ws), ws.send_str, join, settings.outbound_lead_ms / 1000)
    try:
        await session.run()
    except Exception:
        log.exception("call failed")
    finally:
        await ws.close()


async def _keep_one_idle(settings: Settings, http: aiohttp.ClientSession, join: JoinLeg, calls: set[asyncio.Task[None]]) -> None:
    headers = {"Authorization": f"Bearer {settings.bridge_token}"}
    backoff = 0.5
    while True:
        try:
            ws = await http.ws_connect(settings.relay_url, headers=headers, heartbeat=20)
        except (aiohttp.ClientError, OSError) as e:
            log.warning("relay connection failed (%s); retrying in %.1fs", e, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, MAX_BACKOFF_S)
            continue
        backoff = 0.5
        first = await ws.receive()
        if first.type != aiohttp.WSMsgType.TEXT:
            log.info("idle relay connection closed (%s); reconnecting", first.type.name)
            await ws.close()
            continue
        call = asyncio.create_task(_serve_call(ws, first.data, settings, join))
        calls.add(call)
        call.add_done_callback(calls.discard)


async def run_pool(settings: Settings, join: JoinLeg) -> None:
    calls: set[asyncio.Task[None]] = set()
    async with aiohttp.ClientSession() as http:
        try:
            await asyncio.gather(*(_keep_one_idle(settings, http, join, calls) for _ in range(settings.pool_size)))
        finally:
            for call in calls:
                call.cancel()
            await asyncio.gather(*calls, return_exceptions=True)
