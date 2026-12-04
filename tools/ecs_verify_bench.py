"""Benchmark a dedicated relay with one ECS task and no other bridge clients."""

import argparse
import asyncio
import base64
import math
import os
import sys
import time
import uuid
from urllib.parse import urlsplit

import aiohttp
import numpy as np

from fake_twilio.client import stream_url_from_twiml, twilio_signature

HTTP_SAMPLES = 30
RTT_SAMPLES = 50
FRAME_COUNT = 250
FRAME_INTERVAL = 0.020
HEARTBEAT_INTERVAL = 20
IO_TIMEOUT = 10
SILENCE = base64.b64encode(b"\xff" * 160).decode("ascii")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def show_percentiles(label, seconds):
    if not len(seconds):
        print(f"{label}: no samples")
        return
    p50, p95, p99 = np.percentile(seconds, [50, 95, 99]) * 1_000
    print(f"{label} (N={len(seconds)}): p50 {p50:.2f} ms, p95 {p95:.2f} ms, p99 {p99:.2f} ms")


async def http_checks(http, url, twilio_token, call_sid, stream_url):
    twiml_url = f"{url}/twiml?ecs_verify=1"
    form = {"CallSid": call_sid, "AccountSid": "AC" + "0" * 32}
    signature = twilio_signature(twilio_token, twiml_url, form)
    wrong_signature = ("A" if signature[0] != "A" else "B") + signature[1:]
    cases = [
        ("GET /healthz", "GET", f"{url}/healthz", None, 200),
        ("POST /twiml signed", "POST", twiml_url, signature, 200),
        ("POST /twiml bad signature", "POST", twiml_url, wrong_signature, 403),
    ]
    for label, method, endpoint, signed, expected_status in cases:
        samples = []
        for _ in range(HTTP_SAMPLES):
            options = {"data": form, "headers": {"X-Twilio-Signature": signed}} if signed else {}
            started = time.perf_counter()
            async with http.request(method, endpoint, allow_redirects=False, **options) as response:
                samples.append(time.perf_counter() - started)
                require(response.status == expected_status, f"{label}: HTTP {response.status}, expected {expected_status}")
                if method == "GET":
                    health = await response.json()
                    require(isinstance(health, dict) and health.get("status") == "ok", "Invalid /healthz JSON")
                elif expected_status == 200:
                    require(stream_url_from_twiml(await response.text()) == stream_url, "Unexpected TwiML Stream URL")
                else:
                    await response.read()
        show_percentiles(f"{label} HTTPS TTFB through response headers", samples)


def media_frame(stream_sid, index):
    return {
        "event": "media",
        "streamSid": stream_sid,
        "sequenceNumber": str(index + 2),
        "media": {"track": "inbound", "chunk": str(index), "timestamp": str(index * 20), "payload": SILENCE},
    }


async def media_jitter(twilio, bridge, stream_sid):
    loop = asyncio.get_running_loop()
    start = loop.time()
    arrivals = {}
    indices = range(RTT_SAMPLES + 1, RTT_SAMPLES + FRAME_COUNT + 1)

    async def send_frames():
        for offset, index in enumerate(indices):
            await asyncio.sleep(max(0, start + offset * FRAME_INTERVAL - loop.time()))
            await twilio.send_json(media_frame(stream_sid, index))

    async def receive_frames():
        try:
            async with asyncio.timeout_at(start + FRAME_COUNT * FRAME_INTERVAL + 2):
                while len(arrivals) < FRAME_COUNT:
                    frame = await bridge.receive_json()
                    received_at = loop.time()
                    index = int(frame["media"]["chunk"])
                    require(index in indices and frame == media_frame(stream_sid, index), "Unexpected jitter frame")
                    arrivals.setdefault(index, received_at)
        except TimeoutError:
            pass

    async with asyncio.TaskGroup() as group:
        group.create_task(send_frames())
        group.create_task(receive_frames())

    gaps = np.diff(list(arrivals.values()))
    jitter = np.abs(gaps - FRAME_INTERVAL)
    missing = FRAME_COUNT - len(arrivals)
    show_percentiles("Twilio -> bridge receive jitter |gap - 20 ms|", jitter)
    print(f"Jitter > 40 ms: {np.count_nonzero(jitter > 0.040)}, "
          f"receive gaps > 40 ms: {np.count_nonzero(gaps > 0.040)}, missing: {missing}/{FRAME_COUNT}")
    require(missing == 0, "Media frames were lost")


async def websocket_checks(http, ws_url, stream_url, call_sid, bridge_token, twilio_token, browser_key):
    wrong_token = "invalid-token" if bridge_token != "invalid-token" else "wrong-token"
    try:
        async with http.ws_connect(f"{ws_url}/bridge", headers={"Authorization": f"Bearer {wrong_token}"}):
            raise RuntimeError("/bridge accepted the wrong bearer token")
    except aiohttp.WSServerHandshakeError as error:
        require(error.status == 403, f"Wrong /bridge token returned HTTP {error.status}, expected 403")
    print("Wrong /bridge bearer token: HTTP 403")

    bridge_headers = {"Authorization": f"Bearer {bridge_token}"}
    twilio_headers = {"X-Twilio-Signature": twilio_signature(twilio_token, stream_url)}
    stream_sid = "MZ" + uuid.uuid4().hex
    connected = {"event": "connected", "protocol": "Call", "version": "1.0.0"}
    start = {
        "event": "start",
        "sequenceNumber": "1",
        "streamSid": stream_sid,
        "start": {
            "accountSid": "AC" + "0" * 32,
            "streamSid": stream_sid,
            "callSid": call_sid,
            "tracks": ["inbound"],
            "customParameters": {},
            "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1},
        },
    }
    async with (
        http.ws_connect(f"{ws_url}/bridge", headers=bridge_headers) as bridge,
        http.ws_connect(stream_url, headers=twilio_headers) as twilio,
    ):
        for opening in (connected, start):
            await twilio.send_json(opening)
        for opening in (connected, start):
            require(await bridge.receive_json(timeout=IO_TIMEOUT) == opening, "Wrong Twilio opening event")

        samples = []
        for index in range(1, RTT_SAMPLES + 1):
            frame = media_frame(stream_sid, index)
            started = time.perf_counter()
            await twilio.send_json(frame)
            forwarded = await bridge.receive_json(timeout=IO_TIMEOUT)
            require(forwarded == frame, "Unexpected inbound echo frame")
            reply = {"event": "media", "streamSid": stream_sid, "media": {"payload": forwarded["media"]["payload"]}}
            await bridge.send_json(reply)
            echoed = await twilio.receive_json(timeout=IO_TIMEOUT)
            samples.append(time.perf_counter() - started)
            require(echoed == reply, "Wrong outbound echo frame")
        show_percentiles("Twilio -> bridge -> Twilio WebSocket echo RTT", samples)
        await media_jitter(twilio, bridge, stream_sid)

    async with (
        http.ws_connect(f"{ws_url}/bridge", headers=bridge_headers) as bridge,
        http.ws_connect(f"{ws_url}/browser/ws") as browser,
    ):
        await browser.send_json({"event": "auth", "key": browser_key})
        require(await bridge.receive_json(timeout=IO_TIMEOUT) == connected, "Wrong browser opening event")
        start = await browser.receive_json(timeout=IO_TIMEOUT)
        require(start.get("event") == "start", "/browser/ws did not start a call")
        require(await bridge.receive_json(timeout=IO_TIMEOUT) == start, "Browser and bridge received different start events")
    print("BROWSER_KEY: /browser/ws paired with /bridge")


async def handle_idle_message(ws, message):
    if message.type == aiohttp.WSMsgType.PING:
        await ws.pong(message.data)
    else:
        require(message.type == aiohttp.WSMsgType.PONG, f"Idle /bridge received {message.type.name}")


async def idle_check(http, ws_url, bridge_token, seconds):
    headers = {"Authorization": f"Bearer {bridge_token}"}
    async with http.ws_connect(f"{ws_url}/bridge", headers=headers, autoping=False) as ws:
        loop = asyncio.get_running_loop()
        started = loop.time()
        end = started + seconds
        next_ping = started + HEARTBEAT_INTERVAL
        count = 0
        while True:
            deadline = min(next_ping, end)
            while (remaining := deadline - loop.time()) > 0:
                try:
                    message = await ws.receive(timeout=remaining)
                except TimeoutError:
                    break
                await handle_idle_message(ws, message)

            # Send a final ping even when the duration falls between scheduled heartbeats.
            count += 1
            payload = str(count).encode("ascii")
            await ws.ping(payload)
            async with asyncio.timeout(IO_TIMEOUT):
                while True:
                    message = await ws.receive()
                    if message.type == aiohttp.WSMsgType.PONG and message.data == payload:
                        break
                    await handle_idle_message(ws, message)
            if deadline == end:
                break
            next_ping += HEARTBEAT_INTERVAL
        print(f"Idle /bridge stayed open for {loop.time() - started:.2f} s with {count} heartbeat PONGs")


async def benchmark(url, bridge_token, twilio_token, browser_key, idle_seconds):
    ws_url = "wss://" + urlsplit(url).netloc
    stream_url = f"{ws_url}/twilio"
    call_sid = "CA" + uuid.uuid4().hex
    timeout = aiohttp.ClientTimeout(total=IO_TIMEOUT)
    async with aiohttp.ClientSession(timeout=timeout) as http:
        await http_checks(http, url, twilio_token, call_sid, stream_url)
        await websocket_checks(http, ws_url, stream_url, call_sid, bridge_token, twilio_token, browser_key)
        await idle_check(http, ws_url, bridge_token, idle_seconds)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cloudfront_url", help="HTTPS URL of the verification distribution")
    parser.add_argument("--idle-seconds", type=float, default=65, help="idle test duration (default: 65)")
    args = parser.parse_args()
    parts = urlsplit(args.cloudfront_url)
    if (
        parts.scheme != "https" or not parts.hostname or parts.username is not None
        or parts.path not in ("", "/") or parts.query or parts.fragment
    ):
        parser.error("cloudfront_url must be an HTTPS origin URL")
    if not math.isfinite(args.idle_seconds) or args.idle_seconds <= 0:
        parser.error("--idle-seconds must be a positive finite number")
    names = ("BRIDGE_TOKEN", "TWILIO_AUTH_TOKEN", "BROWSER_KEY")
    secrets = [os.environ.get(name) for name in names]
    missing = [name for name, value in zip(names, secrets) if not value]
    if missing:
        parser.error("Missing environment variables: " + ", ".join(missing))
    try:
        asyncio.run(benchmark(args.cloudfront_url.rstrip("/"), *secrets, args.idle_seconds))
    except Exception as error:
        print(f"Benchmark failed: {error or type(error).__name__}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
