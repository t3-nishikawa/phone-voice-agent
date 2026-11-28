import asyncio
import base64
import json

import numpy as np

from bridge.outbound import Outbound, Rechunker
from bridge.ulaw import ulaw_encode


class Recorder:
    def __init__(self) -> None:
        self.loop = asyncio.get_running_loop()
        self.start = self.loop.time()
        self.messages: list[tuple[float, dict]] = []

    async def send(self, text: str) -> None:
        self.messages.append((self.loop.time() - self.start, json.loads(text)))

    def media_times(self) -> list[float]:
        return [t for t, m in self.messages if m["event"] == "media"]

    def events(self) -> list[str]:
        return [m["event"] for _, m in self.messages]


def tone(seconds: float) -> np.ndarray:
    t = np.arange(int(seconds * 8000)) / 8000
    return (6000 * np.sin(2 * np.pi * 300 * t)).astype(np.int16)


def test_rechunker_regroups_any_frame_size_into_160_sample_frames():
    samples = np.arange(480, dtype=np.int16)
    rechunker = Rechunker()
    frames = []
    offset = 0
    for size in (100, 100, 250, 30):
        frames += rechunker.push(samples[offset : offset + size])
        offset += size
    assert [len(f) for f in frames] == [160, 160, 160]
    np.testing.assert_array_equal(np.concatenate(frames), samples)


async def test_frames_leave_at_playback_rate_with_at_most_the_lead_buffered_ahead():
    recorder = Recorder()
    outbound = Outbound(recorder.send, "MZ1", lead_s=0.06)
    runner = asyncio.create_task(outbound.run())
    audio = tone(1.0)
    outbound.push_audio(audio)
    await asyncio.sleep(1.1)
    runner.cancel()

    times = recorder.media_times()
    assert len(times) == 50
    assert times[3] < 0.015, "the playing frame plus 60 ms of lead go out at once"
    assert 0.90 < times[49] < 0.96, "frame k leaves at k*20ms - lead"
    payloads = [base64.b64decode(m["media"]["payload"]) for _, m in recorder.messages]
    assert b"".join(payloads) == ulaw_encode(audio)
    assert {m["streamSid"] for _, m in recorder.messages} == {"MZ1"}


async def test_clear_drops_queued_audio_sends_clear_and_restarts_the_clock():
    recorder = Recorder()
    outbound = Outbound(recorder.send, "MZ1", lead_s=0.06)
    runner = asyncio.create_task(outbound.run())
    outbound.push_audio(tone(1.0))
    await asyncio.sleep(0.2)
    outbound.clear()
    await asyncio.sleep(0.3)
    assert recorder.events()[-1] == "clear"
    sent_before_clear = len(recorder.media_times())
    assert 12 <= sent_before_clear <= 16

    resumed_at = asyncio.get_running_loop().time() - recorder.start
    outbound.push_audio(tone(0.2))
    await asyncio.sleep(0.05)
    runner.cancel()
    after = [t - resumed_at for t in recorder.media_times() if t >= resumed_at]
    assert after[3] < 0.01, "after a clear Twilio's buffer is empty, so the lead refills at once"
    assert 0.015 < after[4] < 0.03
