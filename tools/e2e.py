"""Local E2E for milestone 1: phone calls through the whole stack, judged by five predicates.

    docker compose -f compose.local.yml up -d --build
    cd tools && uv run python fetch_speech.py && uv run python e2e.py

See docs/milestone-1.md for the predicates. Exits non-zero if any call fails one.
"""

import argparse
import asyncio
import json
import re
import statistics
import sys
import time
import wave
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import aiohttp
import numpy as np
from livekit import api

from fake_twilio.client import FakeTwilioCall, stream_url_from_twiml

GREETING_DEADLINE_S = 5.0
GREETING_MIN_VOICED_S = 1.0
REPLY_DEADLINE_S = 10.0
CLEAR_DEADLINE_S = 5.0
TEARDOWN_DEADLINE_S = 15.0
FRAME_S = 0.02


@dataclass
class CallResult:
    checks: list[tuple[str, bool, str]] = field(default_factory=list)
    reply_latency_s: float | None = None
    clear_latency_s: float | None = None
    breakdown: dict[str, float] = field(default_factory=dict)

    def check(self, name: str, ok: bool, detail: str) -> bool:
        self.checks.append((name, ok, detail))
        return ok

    @property
    def passed(self) -> bool:
        return all(ok for _, ok, _ in self.checks)


async def wait_until(condition: Callable[[], bool], timeout: float, poll: float = 0.01) -> bool:
    deadline = asyncio.get_running_loop().time() + timeout
    while not condition():
        if asyncio.get_running_loop().time() > deadline:
            return False
        await asyncio.sleep(poll)
    return True


async def idle_bridges(http: aiohttp.ClientSession, relay_url: str) -> int:
    async with http.get(f"{relay_url}/healthz") as response:
        return (await response.json())["idle_bridges"]


async def wait_for_pool(http: aiohttp.ClientSession, relay_url: str, size: int, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if await idle_bridges(http, relay_url) == size:
                return True
        except aiohttp.ClientError:
            pass
        await asyncio.sleep(0.2)
    return False


async def room_exists(lk: api.LiveKitAPI, name: str) -> bool:
    rooms = await lk.room.list_rooms(api.ListRoomsRequest(names=[name]))
    return any(r.name == name for r in rooms.rooms)


async def mock_requests(http: aiohttp.ClientSession, args: argparse.Namespace) -> list[dict]:
    headers = {"Authorization": f"Bearer {args.models_api_key}"}
    async with http.get(f"{args.mock_url}/requests", headers=headers) as response:
        response.raise_for_status()
        return [json.loads(line) for line in (await response.text()).splitlines()]


def model_calls_in_order(records: list[dict]) -> tuple[bool, str, dict | None, dict | None, dict | None]:
    stt = next((r for r in records if r["endpoint"] == "stt"), None)
    llm = next((r for r in records if r["endpoint"] == "llm" and stt and r["ts"] >= stt["ts"]), None)
    tts = next((r for r in records if r["endpoint"] == "tts" and llm and r["ts"] >= llm["ts"]), None)
    if not (stt and llm and tts):
        sequence = " -> ".join(r["endpoint"] for r in records) or "nothing"
        return False, f"expected stt -> llm -> tts, log has {sequence}", stt, llm, tts
    quoted = any(stt["text"] in json.dumps(m, ensure_ascii=False) for m in llm["messages"] if m.get("role") == "user")
    detail = f"stt -> llm -> tts; LLM input {'contains' if quoted else 'lacks'} {stt['text']!r}"
    return quoted, detail, stt, llm, tts


async def one_call(args: argparse.Namespace, http: aiohttp.ClientSession, lk: api.LiveKitAPI, speech: np.ndarray) -> CallResult:
    result = CallResult()
    loop = asyncio.get_running_loop()
    wall_minus_loop = time.time() - loop.time()
    call = FakeTwilioCall(http, args.relay_url)

    twiml = await call.twiml()
    stream_url = stream_url_from_twiml(twiml)
    if not result.check("1 twiml", bool(re.fullmatch(r"wss?://[^/]+/twilio", stream_url)), f"Stream url={stream_url}"):
        return result

    await call.connect(stream_url)
    t0 = call.started_at
    enough = int(GREETING_MIN_VOICED_S / FRAME_S)
    await wait_until(lambda: len(call.voiced(t0, t0 + GREETING_DEADLINE_S)) >= enough, GREETING_DEADLINE_S + 0.1)
    greeting = call.voiced(t0, t0 + GREETING_DEADLINE_S)
    timing = (
        f"first voiced frame {greeting[0].at - t0:.2f}s after start, "
        f"{GREETING_MIN_VOICED_S:.0f}s of voiced audio by {greeting[enough - 1].at - t0:.2f}s"
        if len(greeting) >= enough
        else f"only {len(greeting) * FRAME_S:.2f}s voiced within {GREETING_DEADLINE_S:.0f}s"
    )
    if not result.check("2 greeting", len(greeting) >= enough, timing):
        await call.stop()
        return result

    await wait_until(lambda: loop.time() - call.voiced()[-1].at > 1.0, 30)
    greeting_clears = len(call.events("clear"))

    room = f"call-{call.call_sid}"
    room_was_live = await room_exists(lk, room)

    offset = len(await mock_requests(http, args))
    spoken_end = await call.say(speech)
    replied = await wait_until(lambda: bool(call.voiced(after=spoken_end)), REPLY_DEADLINE_S)
    if replied:
        first_reply = call.voiced(after=spoken_end)[0].at
        result.reply_latency_s = first_reply - spoken_end
    await asyncio.sleep(0.2)
    ordered, order_detail, stt, llm, tts = model_calls_in_order((await mock_requests(http, args))[offset:])
    latency = f"{result.reply_latency_s:.3f}s" if replied else f"none within {REPLY_DEADLINE_S:.0f}s"
    result.check("3 reply", replied and ordered, f"end of speech -> first reply frame {latency}; {order_detail}")
    if replied and stt and llm and tts:
        spoken_wall = spoken_end + wall_minus_loop
        result.breakdown = {
            "speech end -> STT request": stt["ts"] - spoken_wall,
            "STT request -> LLM request": llm["ts"] - stt["ts"],
            "LLM request -> TTS request": tts["ts"] - llm["ts"],
            "TTS request -> first reply frame": first_reply + wall_minus_loop - tts["ts"],
        }

    if replied:
        await wait_until(lambda: len(call.voiced(after=first_reply)) >= 50, 10)
        barge_at = loop.time()
        speaking = bool(call.voiced(after=barge_at - 0.2))
        call.say(speech)
        cleared = await wait_until(lambda: bool(call.events("clear", after=barge_at)), CLEAR_DEADLINE_S)
        if cleared:
            result.clear_latency_s = call.events("clear", after=barge_at)[0].at - barge_at
        detail = (
            f"agent {'was' if speaking else 'was NOT'} speaking at barge-in; "
            + (f"clear {result.clear_latency_s:.3f}s after barge-in" if cleared else "no clear")
            + f"; clears when the greeting ended on its own: {greeting_clears}"
        )
        result.check("4 barge-in clear", speaking and cleared and greeting_clears == 0, detail)

    await call.stop()
    room_gone = await wait_until_async(lambda: room_exists(lk, room), False, TEARDOWN_DEADLINE_S)
    pool_back = await wait_for_pool(http, args.relay_url, args.pool_size, TEARDOWN_DEADLINE_S)
    result.check(
        "5 teardown", room_was_live and room_gone and pool_back,
        f"room {room} live before stop: {room_was_live}, deleted after: {room_gone}; "
        f"idle bridges back to {args.pool_size}: {pool_back}",
    )
    return result


async def wait_until_async(probe, expected: bool, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if await probe() == expected:
            return True
        await asyncio.sleep(0.2)
    return False


def read_speech(path: Path) -> np.ndarray:
    if not path.exists():
        sys.exit(f"{path} is missing; run `uv run python -I fetch_speech.py` first")
    with wave.open(str(path)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)


def summarize(name: str, values: list[float]) -> str:
    if not values:
        return f"{name}: no samples"
    if len(values) == 1:
        return f"{name}: {values[0]:.3f}s (1 call)"
    return (
        f"{name}: median {statistics.median(values):.3f}s, min {min(values):.3f}s, "
        f"max {max(values):.3f}s over {len(values)} calls"
    )


async def main_async(args: argparse.Namespace) -> int:
    speech = read_speech(args.speech)
    async with aiohttp.ClientSession() as http, api.LiveKitAPI(
        args.livekit_url, args.livekit_api_key, args.livekit_api_secret
    ) as lk:
        if not await wait_for_pool(http, args.relay_url, args.pool_size, args.ready_timeout):
            print(f"stack not ready: relay at {args.relay_url} never reported {args.pool_size} idle bridges")
            return 1
        results = []
        for n in range(1, args.calls + 1):
            result = await one_call(args, http, lk, speech)
            results.append(result)
            print(f"call {n}: {'PASS' if result.passed else 'FAIL'}")
            for name, ok, detail in result.checks:
                print(f"  [{'ok' if ok else 'NG'}] {name}: {detail}")
            for stage, seconds in result.breakdown.items():
                print(f"       {stage}: {seconds:.3f}s")

    print(summarize("end of speech -> first reply frame", [r.reply_latency_s for r in results if r.reply_latency_s is not None]))
    print(summarize("barge-in -> clear", [r.clear_latency_s for r in results if r.clear_latency_s is not None]))
    passed = all(r.passed for r in results)
    print("PASS" if passed else "FAIL")
    return 0 if passed else 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--relay-url", default="http://localhost:8080")
    parser.add_argument("--livekit-url", default="http://localhost:7880")
    parser.add_argument("--livekit-api-key", default="devkey")
    parser.add_argument("--livekit-api-secret", default="devsecret-for-local-e2e-only-0000")
    parser.add_argument("--pool-size", type=int, default=2)
    parser.add_argument("--mock-url", default="http://localhost:8090")
    parser.add_argument("--models-api-key", default="dev-models-key")
    parser.add_argument("--speech", type=Path, default=Path(__file__).resolve().parent / ".data" / "speech_8k.wav")
    parser.add_argument("--calls", type=int, default=1, help="calls to place one after another")
    parser.add_argument("--ready-timeout", type=float, default=120)
    sys.exit(asyncio.run(main_async(parser.parse_args())))


if __name__ == "__main__":
    main()
