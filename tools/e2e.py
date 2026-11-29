"""E2E: phone calls through the whole stack, judged by five predicates.

    docker compose -f compose.local.yml up -d --build
    cd tools && uv run python fetch_speech.py && uv run python e2e.py

Against real models (compose.models.yml --profile gpu, or the Colab VM that colab/ops/ops.py e2e
starts), pass --expect-words so predicate 3 also checks what STT heard. Against the production
relay, set TWILIO_AUTH_TOKEN so the calls carry X-Twilio-Signature. See docs/milestone-1.md and
docs/milestone-2.md for the predicates. Exits non-zero if any call fails one.
"""

import argparse
import asyncio
import json
import os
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
    reply: str = ""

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


async def model_requests(http: aiohttp.ClientSession, args: argparse.Namespace) -> list[dict]:
    headers = {"Authorization": f"Bearer {args.models_api_key}"}
    async with http.get(f"{args.models_url}/requests", headers=headers) as response:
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


def heard(stt: dict | None, words: list[str]) -> tuple[bool, str]:
    if not words:
        return True, ""
    text = stt["text"] if stt else ""
    missing = [w for w in words if w not in text]
    return not missing, f"; transcript {'lacks ' + ', '.join(missing) if missing else 'has ' + ', '.join(words)}"


def stage_split(speech_end: float, first_reply: float, stt: dict, llm: dict, tts: dict) -> dict[str, float]:
    """Where the time from end of speech to the first reply frame went (wall-clock seconds).

    The gateway logs how long each model took inside its request, so those stages do not depend
    on the two clocks agreeing; the stages between them are the agent, the network and the phone
    leg. The mock logs only when each request arrived.
    """
    if not all(k in r for r, k in ((stt, "seconds"), (llm, "first_token_s"), (tts, "first_audio_s"))):
        return {
            "speech end -> STT request": stt["ts"] - speech_end,
            "STT request -> LLM request": llm["ts"] - stt["ts"],
            "LLM request -> TTS request": tts["ts"] - llm["ts"],
            "TTS request -> first reply frame": first_reply - tts["ts"],
        }
    return {
        "speech end -> STT request (VAD silence)": stt["ts"] - speech_end,
        "STT (gateway)": stt["seconds"],
        "STT done -> LLM request (end of turn)": llm["ts"] - stt["ts"] - stt["seconds"],
        "LLM first token (gateway)": llm["first_token_s"],
        "LLM first token -> TTS request (first sentence)": tts["ts"] - llm["ts"] - llm["first_token_s"],
        "TTS first audio (gateway)": tts["first_audio_s"],
        "TTS audio -> first reply frame": first_reply - tts["ts"] - tts["first_audio_s"],
    }


async def one_call(args: argparse.Namespace, http: aiohttp.ClientSession, lk: api.LiveKitAPI, speech: np.ndarray) -> CallResult:
    result = CallResult()
    loop = asyncio.get_running_loop()
    wall_minus_loop = time.time() - loop.time()
    call = FakeTwilioCall(http, args.relay_url, os.environ.get("TWILIO_AUTH_TOKEN") or None)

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

    # Barge in on the greeting: its length is fixed, while a reply's length is up to the LLM.
    barge_at = loop.time()
    speaking = bool(call.voiced(after=barge_at - 0.2))
    barge_end = call.say(speech)
    cleared = await wait_until(lambda: bool(call.events("clear", after=barge_at)), CLEAR_DEADLINE_S)
    if cleared:
        result.clear_latency_s = call.events("clear", after=barge_at)[0].at - barge_at
    # The agent answers the barge-in; that answer must end on its own without a clear.
    answer_from = (await barge_end) + 0.1
    answered = await wait_until(lambda: bool(call.voiced(after=answer_from)), REPLY_DEADLINE_S)
    await wait_until(lambda: loop.time() - call.voiced()[-1].at > 1.0, 30)
    answer_clears = len(call.events("clear", after=answer_from))
    detail = (
        f"agent {'was' if speaking else 'was NOT'} speaking at barge-in; "
        + (f"clear {result.clear_latency_s:.3f}s after barge-in" if cleared else "no clear")
        + f"; answer to the barge-in {'played' if answered else 'did NOT play'}, clears when it ended on its own: {answer_clears}"
    )
    result.check("4 barge-in clear", speaking and cleared and answered and answer_clears == 0, detail)

    room = f"call-{call.call_sid}"
    room_was_live = await room_exists(lk, room)

    offset = len(await model_requests(http, args))
    spoken_end = await call.say(speech)
    replied = await wait_until(lambda: bool(call.voiced(after=spoken_end)), REPLY_DEADLINE_S)
    if replied:
        first_reply = call.voiced(after=spoken_end)[0].at
        result.reply_latency_s = first_reply - spoken_end
    await asyncio.sleep(0.2)
    ordered, order_detail, stt, llm, tts = model_calls_in_order((await model_requests(http, args))[offset:])
    words_ok, words_detail = heard(stt, args.expect_words)
    latency = f"{result.reply_latency_s:.3f}s" if replied else f"none within {REPLY_DEADLINE_S:.0f}s"
    result.check(
        "3 reply", replied and ordered and words_ok,
        f"end of speech -> first reply frame {latency}; {order_detail}{words_detail}",
    )
    if replied and stt and llm and tts:
        result.breakdown = stage_split(spoken_end + wall_minus_loop, first_reply + wall_minus_loop, stt, llm, tts)
        result.reply = llm.get("reply", "")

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


async def models_ready(http: aiohttp.ClientSession, models_url: str, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            async with http.get(f"{models_url}/healthz") as response:
                if response.status == 200:
                    return True
        except aiohttp.ClientError:
            pass
        await asyncio.sleep(1)
    return False


async def main_async(args: argparse.Namespace) -> int:
    speech = read_speech(args.speech)
    async with aiohttp.ClientSession() as http, api.LiveKitAPI(
        args.livekit_url, args.livekit_api_key, args.livekit_api_secret
    ) as lk:
        if not await wait_for_pool(http, args.relay_url, args.pool_size, args.ready_timeout):
            print(f"stack not ready: relay at {args.relay_url} never reported {args.pool_size} idle bridges")
            return 1
        if not await models_ready(http, args.models_url, args.ready_timeout):
            print(f"models not ready: {args.models_url}/healthz did not answer 200")
            return 1
        results = []
        for n in range(1, args.calls + 1):
            result = await one_call(args, http, lk, speech)
            results.append(result)
            print(f"call {n}: {'PASS' if result.passed else 'FAIL'}")
            for name, ok, detail in sorted(result.checks):
                print(f"  [{'ok' if ok else 'NG'}] {name}: {detail}")
            for stage, seconds in result.breakdown.items():
                print(f"       {stage}: {seconds:.3f}s")
            if result.reply:
                print(f"       reply: {result.reply!r}")

    print(summarize("end of speech -> first reply frame", [r.reply_latency_s for r in results if r.reply_latency_s is not None]))
    for stage in dict.fromkeys(s for r in results for s in r.breakdown):
        print("  " + summarize(stage, [r.breakdown[stage] for r in results if stage in r.breakdown]))
    print(summarize("barge-in -> clear", [r.clear_latency_s for r in results if r.clear_latency_s is not None]))
    passed = all(r.passed for r in results)
    print("PASS" if passed else "FAIL")
    return 0 if passed else 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--relay-url", default="http://localhost:8080")
    parser.add_argument("--livekit-url", default="http://localhost:7880")
    parser.add_argument("--livekit-api-key", default=os.environ.get("LIVEKIT_API_KEY", "devkey"))
    parser.add_argument("--livekit-api-secret", default=os.environ.get("LIVEKIT_API_SECRET", "devsecret-for-local-e2e-only-0000"))
    parser.add_argument("--pool-size", type=int, default=2)
    parser.add_argument("--models-url", default="http://localhost:8090", help="the mock or the gateway, without /v1")
    parser.add_argument("--models-api-key", default=os.environ.get("MODELS_API_KEY", "dev-models-key"))
    parser.add_argument("--speech", type=Path, default=Path(__file__).resolve().parent / ".data" / "speech_8k.wav")
    parser.add_argument("--calls", type=int, default=1, help="calls to place one after another")
    parser.add_argument(
        "--expect-words", nargs="+", default=[], metavar="WORD",
        help="words the speech sample's transcript must contain (real STT; the mock's is fixed)",
    )
    parser.add_argument("--ready-timeout", type=float, default=120)
    sys.exit(asyncio.run(main_async(parser.parse_args())))


if __name__ == "__main__":
    main()
