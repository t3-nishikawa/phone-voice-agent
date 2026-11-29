"""Browser E2E: a headless Chromium talks to the agent through the page, with a WAV file as its mic.

    docker compose -f ../compose.local.yml up -d --build --wait
    uv run playwright install chromium        # once
    uv run python e2e.py --screenshots /tmp/web-shots

The default run places one call and checks that the page reaches in-call, that the agent goes
listening -> thinking -> speaking after the caller speaks, that the transcript shows what STT heard
and the reply, and that hanging up ends the call and LiveKit deletes the room. --expect-error runs
one failing call instead; produce the failure first (stop the agent container for no-agent, stop
livekit for network; mic-denied blocks the mic itself). Exits non-zero if a check fails.
"""

import argparse
import asyncio
import os
import sys
import tempfile
import time
import wave
from array import array
from pathlib import Path

from livekit import api
from playwright.async_api import Browser, Page, async_playwright

RATE = 48000
VIEWPORTS = {"desktop": {"width": 1280, "height": 800}, "mobile": {"width": 390, "height": 844}}

# Records every value #app's data-agent takes, so a state that lasts only a few ms is not missed.
RECORD_AGENT_STATES = """
window.__agentStates = [];
new MutationObserver(() => {
  const s = document.getElementById('app')?.dataset.agent;
  if (s && s !== window.__agentStates.at(-1)) window.__agentStates.push(s);
}).observe(document, { subtree: true, attributes: true, attributeFilter: ['data-agent'] });
"""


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


async def transcript(page: Page) -> list[tuple[str, str, str]]:
    return await page.eval_on_selector_all(
        "#lines .line", "els => els.map(e => [e.dataset.speaker, e.dataset.final, e.querySelector('.text').textContent])"
    )


async def room_exists(args: argparse.Namespace, name: str) -> bool:
    async with api.LiveKitAPI(args.livekit_url, args.livekit_api_key, args.livekit_api_secret) as lk:
        rooms = await lk.room.list_rooms(api.ListRoomsRequest(names=[name]))
        return any(r.name == name for r in rooms.rooms)


def in_order(seen: list[str], wanted: list[str]) -> bool:
    it = iter(seen)
    return all(state in it for state in wanted)


async def call(page: Page, args: argparse.Namespace, checks: Checks) -> None:
    await shoot(page, args.screenshots, "idle")
    async with page.expect_response("**/api/token") as token:
        await page.get_by_role("button", name="通話を始める").click()
    room = (await (await token.value).json())["room"]

    await page.wait_for_selector("#app[data-phase='in-call']", timeout=20_000)
    checks.check("1 in-call", True, f"joined {room}, agent state {await page.get_attribute('#app', 'data-agent')}")

    def replied(lines: list) -> bool:
        return any(s == "agent" and f == "true" and args.expect_agent in t for s, f, t in lines)

    # Screenshots while the agent speaks its reply, so they show the speaking orb and interim text.
    deadline = time.monotonic() + args.reply_timeout
    while time.monotonic() < deadline and not (
        in_order(await page.evaluate("window.__agentStates"), ["thinking", "speaking"])
        and await page.get_attribute("#app", "data-agent") == "speaking"
    ):
        await page.wait_for_timeout(100)
    await shoot(page, args.screenshots, "in-call")

    while time.monotonic() < deadline and not replied(await transcript(page)):
        await page.wait_for_timeout(250)
    lines = await transcript(page)
    states = await page.evaluate("window.__agentStates")
    checks.check(
        "2 agent states", in_order(states, ["listening", "thinking", "speaking"]),
        " -> ".join(states),
    )
    users = [t for s, f, t in lines if s == "user" and f == "true"]
    checks.check("3 user transcript", any(args.expect_user in t for t in users), f"final user lines {users}")
    agents = [t for s, f, t in lines if s == "agent" and f == "true"]
    checks.check("4 agent transcript", replied(lines), f"{len(agents)} final agent lines, last {agents[-1:]}")

    await page.get_by_role("button", name="ミュート").click()
    pressed = await page.get_attribute("#mute", "aria-pressed")
    await page.get_by_role("button", name="ミュート").click()
    checks.check("5 mute", pressed == "true" and await page.get_attribute("#mute", "aria-pressed") == "false", "toggled on and off")

    await page.get_by_role("button", name="通話を終了").click()
    await page.wait_for_selector("#app[data-phase='ended']", timeout=5_000)
    gone_by = time.monotonic() + 20
    while time.monotonic() < gone_by and await room_exists(args, room):
        await asyncio.sleep(0.5)
    checks.check("6 hang up", not await room_exists(args, room), f"ended; room {room} deleted by LiveKit")
    await shoot(page, args.screenshots, "ended")


async def failing_call(page: Page, args: argparse.Namespace, checks: Checks) -> None:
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
    await shoot(page, args.screenshots, f"error-{args.expect_error}")


async def block_mic(browser: Browser, page: Page, url: str) -> None:
    """Sets the page's microphone permission to Block, as a person does in the site settings."""
    target = await (await page.context.new_cdp_session(page)).send("Target.getTargetInfo")
    await (await browser.new_browser_cdp_session()).send(
        "Browser.setPermission",
        {
            "permission": {"name": "microphone"},
            "setting": "denied",
            "origin": url.rstrip("/"),
            "browserContextId": target["targetInfo"]["browserContextId"],
        },
    )


async def main_async(args: argparse.Namespace) -> int:
    mic = fake_mic(args.speech, args.lead, 20)
    flags = ["--use-fake-device-for-media-stream", f"--use-file-for-fake-audio-capture={mic}%noloop"]
    if args.expect_error != "mic-denied":
        flags.append("--use-fake-ui-for-media-stream")
    checks = Checks()
    errors: list[str] = []
    async with async_playwright() as pw:
        # Full Chromium in headless mode, not the headless shell: the shell has no permission
        # handling, so a blocked mic there is NotSupportedError instead of NotAllowedError.
        browser = await pw.chromium.launch(args=flags, channel="chromium")
        page = await browser.new_page(viewport=VIEWPORTS["desktop"])
        if args.expect_error == "mic-denied":
            await block_mic(browser, page, args.url)
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.add_init_script(RECORD_AGENT_STATES)
        await page.goto(args.url)
        await (failing_call if args.expect_error else call)(page, args, checks)
        await browser.close()
    mic.unlink()
    expected_noise = ("could not establish", "Failed to load resource") if args.expect_error else ()
    unexpected = [e for e in errors if not any(n in e for n in expected_noise)]
    checks.check("no page errors", not unexpected, f"{len(errors)} console errors, unexpected: {unexpected}")
    print("FAIL" if checks.failed else "PASS")
    return 1 if checks.failed else 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--speech", type=Path, default=Path(__file__).resolve().parent.parent / "tools" / ".data" / "speech_8k.wav")
    parser.add_argument("--lead", type=float, default=9.0, help="seconds of silence before the caller speaks (after the greeting)")
    parser.add_argument("--expect-user", default="明日の天気を教えてください。", help="text the final user line must contain (the mock STT's fixed text)")
    parser.add_argument("--expect-agent", default="モックの応答です", help="text a final agent line must contain")
    parser.add_argument("--reply-timeout", type=float, default=40)
    parser.add_argument("--expect-error", choices=["mic-denied", "no-agent", "network"])
    parser.add_argument("--screenshots", type=Path, help="save light/dark, desktop/390 px screenshots here")
    parser.add_argument("--livekit-url", default="http://localhost:7880")
    parser.add_argument("--livekit-api-key", default=os.environ.get("LIVEKIT_API_KEY", "devkey"))
    parser.add_argument("--livekit-api-secret", default=os.environ.get("LIVEKIT_API_SECRET", "devsecret-for-local-e2e-only-0000"))
    args = parser.parse_args()
    if not args.speech.exists():
        sys.exit(f"{args.speech} is missing; run `uv run python -I fetch_speech.py` in tools/ first")
    sys.exit(asyncio.run(main_async(args)))


if __name__ == "__main__":
    main()
