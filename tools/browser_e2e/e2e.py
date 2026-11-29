"""Browser E2E: a headless Chromium calls the agent through the relay's page, with a WAV file as its mic.

    docker compose -f ../../compose.local.yml up -d --build --wait
    uv run playwright install chromium        # once
    uv run python e2e.py --screenshots /tmp/browser-shots

The page is a phone to the relay, so the checks read the Twilio Media Streams messages on its
WebSocket: the greeting arrives as voiced media, the caller's speech (the WAV, sent while the
greeting plays) brings a clear and then a reply, the page sends one 160-byte frame per 20 ms, and
hanging up gives the bridge back to the relay's pool. --expect-error runs one failing call instead;
produce the failure first (no-bridge: stop the bridge container; mic-denied blocks the mic itself;
wrong-key sends a wrong key). Against production, pass --url https://<CloudFront>/browser/ and the
key in BROWSER_KEY. Exits non-zero if a check fails.
"""

import argparse
import asyncio
import base64
import json
import math
import os
import sys
import tempfile
import time
import wave
from array import array
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import urlopen

from playwright.async_api import Browser, Page, WebSocket, async_playwright

RATE = 48000
FRAME_S = 0.02
VOICED_RMS = 300.0  # as tools/fake_twilio/client.py judges a frame
GREETING_DEADLINE_S = 5.0
GREETING_MIN_VOICED_S = 1.0
CLEAR_DEADLINE_S = 5.0
REPLY_DEADLINE_S = 10.0
TEARDOWN_DEADLINE_S = 15.0
VIEWPORTS = {"desktop": {"width": 1280, "height": 800}, "mobile": {"width": 390, "height": 844}}

# Records every value #app's data-speaking takes, so a short stretch of agent audio is not missed.
RECORD_SPEAKING = """
window.__speaking = [];
new MutationObserver(() => {
  const s = document.getElementById('app')?.dataset.speaking;
  if (s && s !== window.__speaking.at(-1)?.[1]) window.__speaking.push([performance.timeOrigin + performance.now(), s]);
}).observe(document, { subtree: true, attributes: true, attributeFilter: ['data-speaking'] });
"""


def _ulaw_to_linear(code: int) -> int:
    u = ~code & 0xFF
    t = (((u & 0x0F) << 3) + 0x84) << ((u & 0x70) >> 4)
    return 0x84 - t if u & 0x80 else t - 0x84


ULAW = [_ulaw_to_linear(code) for code in range(256)]


@dataclass(frozen=True)
class Frame:
    at: float  # wall clock, like the page's performance.timeOrigin + now()
    sent: bool
    event: str
    size: int = 0
    voiced: bool = False


class Wire:
    """Every Media Streams message on the page's WebSocket to the relay, with its time."""

    def __init__(self) -> None:
        self.frames: list[Frame] = []

    def attach(self, ws: WebSocket) -> None:
        if ws.url.endswith("/browser/ws"):
            ws.on("framesent", lambda payload: self._record(payload, sent=True))
            ws.on("framereceived", lambda payload: self._record(payload, sent=False))

    def _record(self, payload: str | bytes, sent: bool) -> None:
        message = json.loads(payload)
        event = message.get("event", "")
        if event != "media":
            self.frames.append(Frame(time.time(), sent, event))
            return
        audio = base64.b64decode(message["media"]["payload"])
        rms = math.sqrt(sum(ULAW[b] ** 2 for b in audio) / max(1, len(audio)))
        self.frames.append(Frame(time.time(), sent, event, len(audio), rms > VOICED_RMS))

    def select(self, *, sent: bool, event: str = "media", after: float = 0.0, before: float = math.inf) -> list[Frame]:
        return [f for f in self.frames if f.sent == sent and f.event == event and after <= f.at < before]

    def voiced(self, *, sent: bool, after: float = 0.0, before: float = math.inf) -> list[Frame]:
        return [f for f in self.select(sent=sent, after=after, before=before) if f.voiced]


def fake_mic(speech: Path, lead_s: float, tail_s: float) -> Path:
    """Silence, the speech sample upsampled to 48 kHz by linear interpolation, silence."""
    with wave.open(str(speech)) as w:
        rate, samples = w.getframerate(), array("h", w.readframes(w.getnframes()))
    out = array("h", bytes(2 * int(lead_s * RATE)))
    step = rate / RATE
    for i in range(int(len(samples) / step) - 1):
        x = i * step
        j = int(x)
        out.append(int(samples[j] + (samples[min(j + 1, len(samples) - 1)] - samples[j]) * (x - j)))
    out.extend(bytes(2 * int(tail_s * RATE)))
    path = Path(tempfile.mkstemp(suffix=".wav")[1])
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(out.tobytes())
    return path


class Checks:
    def __init__(self) -> None:
        self.failed = False

    def check(self, name: str, ok: bool, detail: str) -> bool:
        print(f"  [{'ok' if ok else 'NG'}] {name}: {detail}")
        self.failed |= not ok
        return ok


def idle_bridges(args: argparse.Namespace) -> int:
    with urlopen(urljoin(args.url, "/healthz"), timeout=5) as response:
        return json.load(response)["idle_bridges"]


async def wait_for(condition, timeout: float, poll: float = 0.05) -> bool:
    """Polls condition(), which may return a bool or an awaitable of one."""
    deadline = time.monotonic() + timeout
    while True:
        ok = condition()
        if asyncio.iscoroutine(ok):
            ok = await ok
        if ok:
            return True
        if time.monotonic() > deadline:
            return False
        await asyncio.sleep(poll)


async def shoot(page: Page, out: Path | None, name: str) -> None:
    if out is None:
        return
    out.mkdir(parents=True, exist_ok=True)
    for scheme in ("light", "dark"):
        await page.emulate_media(color_scheme=scheme)
        for label, size in VIEWPORTS.items():
            await page.set_viewport_size(size)
            await page.wait_for_timeout(350)
            await page.screenshot(path=out / f"{name}-{scheme}-{label}.png")
    await page.emulate_media(color_scheme="light")
    await page.set_viewport_size(VIEWPORTS["desktop"])


async def speaking_since(page: Page, at: float) -> bool:
    return any(t >= at and s == "true" for t, s in await page.evaluate("window.__speaking"))


async def call(page: Page, wire: Wire, args: argparse.Namespace, checks: Checks) -> None:
    await shoot(page, args.screenshots, "idle")
    await page.get_by_label("接続キー").fill(args.key)
    await page.get_by_role("button", name="通話を始める").click()
    clicked = time.time()
    await page.wait_for_selector("#app[data-phase='in-call']", timeout=20_000)
    start = wire.select(sent=False, event="start")
    t0 = start[0].at if start else time.time()
    checks.check("1 in-call", bool(start), f"relay's start {t0 - clicked:.2f}s after the click")

    # 2. The greeting: a second of voiced audio within 5 s, and the page shows the agent speaking.
    enough = int(GREETING_MIN_VOICED_S / FRAME_S)
    await wait_for(lambda: len(wire.voiced(sent=False, after=t0)) >= enough, GREETING_DEADLINE_S)
    greeting = wire.voiced(sent=False, after=t0, before=t0 + GREETING_DEADLINE_S)
    shown = await wait_for(lambda: speaking_since(page, t0), 2)
    checks.check(
        "2 greeting", len(greeting) >= enough and shown,
        (f"first voiced frame {greeting[0].at - t0:.2f}s after start" if greeting else "no voiced frame")
        + f", {len(greeting) * FRAME_S:.2f}s voiced within {GREETING_DEADLINE_S:.0f}s; page showed speaking: {shown}",
    )
    await shoot(page, args.screenshots, "in-call")

    # 3. Barge-in: the WAV's speech goes out while the greeting plays, and the bridge sends clear.
    if not await wait_for(lambda: bool(wire.voiced(sent=True, after=t0)), args.lead + 10):
        checks.check("3 barge-in clear", False, "the page never sent voiced audio")
        return
    spoke = wire.voiced(sent=True, after=t0)[0].at
    agent_was_speaking = bool(wire.voiced(sent=False, after=spoke - 0.3, before=spoke))
    cleared = await wait_for(lambda: bool(wire.select(sent=False, event="clear", after=spoke)), CLEAR_DEADLINE_S)
    clear_at = wire.select(sent=False, event="clear", after=spoke)
    checks.check(
        "3 barge-in clear", agent_was_speaking and cleared,
        f"agent {'was' if agent_was_speaking else 'was NOT'} speaking when the caller spoke "
        f"{spoke - t0:.2f}s into the call; " + (f"clear {clear_at[0].at - spoke:.3f}s after" if cleared else "no clear"),
    )

    # 4. The reply to what the caller said: voiced audio after the speech ends, and no clear of it.
    await wait_for(lambda: time.time() - wire.voiced(sent=True)[-1].at > 1.0, 15)
    spoken_end = wire.voiced(sent=True)[-1].at
    # The WAV's speech should leave the page in real time: about its own length of voiced frames.
    print(f"       caller's speech went out over {spoken_end - spoke:.2f}s ({len(wire.voiced(sent=True))} voiced frames)")
    replied = await wait_for(lambda: bool(wire.voiced(sent=False, after=spoken_end)), REPLY_DEADLINE_S)
    reply_latency = wire.voiced(sent=False, after=spoken_end)[0].at - spoken_end if replied else math.nan
    shown = await wait_for(lambda: speaking_since(page, spoken_end), 3)
    await wait_for(lambda: time.time() - wire.voiced(sent=False)[-1].at > 1.0, 30)
    clears = len(wire.select(sent=False, event="clear", after=spoken_end))
    checks.check(
        "4 reply", replied and shown and clears == 0,
        f"end of speech -> first reply frame {reply_latency:.3f}s; page showed speaking: {shown}; clears of the reply: {clears}",
    )

    # 5. Mute keeps the line open: frames keep flowing, as silence.
    mute = page.get_by_role("button", name="ミュート")
    await mute.click()
    pressed = await mute.get_attribute("aria-pressed")
    muted_at = time.time()
    await asyncio.sleep(1)
    while_muted = wire.select(sent=True, after=muted_at)
    await mute.click()
    checks.check(
        "5 mute", pressed == "true" and await mute.get_attribute("aria-pressed") == "false" and len(while_muted) >= 40
        and not any(f.voiced for f in while_muted),
        f"toggled on and off; {len(while_muted)} silent frames sent in the muted second",
    )

    # 6. Cadence: one 160-byte frame per 20 ms from the start of the call.
    sent = wire.select(sent=True)
    span = sent[-1].at - sent[0].at
    sizes = sorted({f.size for f in sent})
    rate = len(sent) / (span / FRAME_S + 1)
    checks.check("6 cadence", sizes == [160] and 0.97 <= rate <= 1.03, f"{len(sent)} frames over {span:.2f}s ({rate:.3f} of one per 20 ms), sizes {sizes}")

    # 7. Hanging up sends stop and gives the bridge back to the relay's pool.
    await page.get_by_role("button", name="通話を終了").click()
    await page.wait_for_selector("#app[data-phase='ended']", timeout=5_000)
    stopped = bool(wire.select(sent=True, event="stop"))
    pool_back = await wait_for(lambda: asyncio.to_thread(lambda: idle_bridges(args) == args.pool_size), TEARDOWN_DEADLINE_S, 0.2)
    checks.check("7 hang up", stopped and pool_back, f"stop sent: {stopped}; idle bridges back to {args.pool_size}: {pool_back}")
    await shoot(page, args.screenshots, "ended")


async def failing_call(page: Page, wire: Wire, args: argparse.Namespace, checks: Checks) -> None:
    before = idle_bridges(args)
    await page.get_by_label("接続キー").fill("wrong-key" if args.expect_error == "wrong-key" else args.key)
    started = time.monotonic()
    await page.get_by_role("button", name="通話を始める").click()
    await page.wait_for_selector("#app[data-phase='error']", timeout=30_000)
    reason = await page.get_attribute("#app", "data-reason")
    status = await page.text_content("#status")
    alert = await page.text_content("#announce-alert")
    checks.check(
        f"error {args.expect_error}", reason == args.expect_error,
        f"reason {reason} after {time.monotonic() - started:.1f}s; shown: {status}; announced: {alert}",
    )
    retry = page.get_by_role("button", name="もう一度かける")
    checks.check("retry offered", await retry.is_visible(), "the もう一度かける button is visible")
    if args.expect_error == "wrong-key":
        key = page.get_by_label("接続キー")
        focused = await key.evaluate("el => el === document.activeElement")
        invalid = await key.get_attribute("aria-invalid")
        checks.check("key field", focused and invalid == "true", f"focused: {focused}, aria-invalid: {invalid}")
        checks.check("no bridge taken", idle_bridges(args) == before, f"idle bridges {before} before, {idle_bridges(args)} after")
    await shoot(page, args.screenshots, f"error-{args.expect_error}")


async def block_mic(browser: Browser, page: Page, url: str) -> None:
    """Sets the page's microphone permission to Block, as a person does in the site settings."""
    target = await (await page.context.new_cdp_session(page)).send("Target.getTargetInfo")
    origin = urljoin(url, "/").rstrip("/")
    await (await browser.new_browser_cdp_session()).send(
        "Browser.setPermission",
        {
            "permission": {"name": "microphone"},
            "setting": "denied",
            "origin": origin,
            "browserContextId": target["targetInfo"]["browserContextId"],
        },
    )


async def main_async(args: argparse.Namespace) -> int:
    mic = fake_mic(args.speech, args.lead, 40)
    flags = ["--use-fake-device-for-media-stream", f"--use-file-for-fake-audio-capture={mic}%noloop"]
    if args.expect_error != "mic-denied":
        flags.append("--use-fake-ui-for-media-stream")
    checks = Checks()
    errors: list[str] = []
    wire = Wire()
    async with async_playwright() as pw:
        # Full Chromium in headless mode, not the headless shell: the shell has no permission
        # handling, so a blocked mic there is NotSupportedError instead of NotAllowedError.
        browser = await pw.chromium.launch(args=flags, channel="chromium")
        page = await browser.new_page(viewport=VIEWPORTS["desktop"])
        if args.expect_error == "mic-denied":
            await block_mic(browser, page, args.url)
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("websocket", wire.attach)
        await page.add_init_script(RECORD_SPEAKING)
        await page.goto(args.url)
        await (failing_call if args.expect_error else call)(page, wire, args, checks)
        await browser.close()
    mic.unlink()
    unexpected = [e for e in errors if not (args.expect_error and "WebSocket" in e)]
    checks.check("no page errors", not unexpected, f"{len(errors)} console errors, unexpected: {unexpected}")
    print("FAIL" if checks.failed else "PASS")
    return 1 if checks.failed else 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://localhost:8080/browser/")
    parser.add_argument("--key", default=os.environ.get("BROWSER_KEY", "dev-browser-key"), help="the relay's BROWSER_KEY (default: $BROWSER_KEY, else the local compose's)")
    parser.add_argument("--pool-size", type=int, default=2)
    parser.add_argument("--speech", type=Path, default=Path(__file__).resolve().parent.parent / ".data" / "speech_8k.wav")
    parser.add_argument("--lead", type=float, default=4.0, help="seconds from opening the mic to the speech; it must land in the greeting")
    parser.add_argument("--expect-error", choices=["wrong-key", "no-bridge", "mic-denied"])
    parser.add_argument("--screenshots", type=Path, help="save light/dark, desktop/390 px screenshots here")
    args = parser.parse_args()
    if not args.speech.exists():
        sys.exit(f"{args.speech} is missing; run `uv run python -I fetch_speech.py` in tools/ first")
    sys.exit(asyncio.run(main_async(args)))


if __name__ == "__main__":
    main()
