"""The agent side of a call: a LiveKit room with the caller's audio in and the agent's out."""

import asyncio
import contextlib
import json
import logging
from datetime import timedelta

import numpy as np
from livekit import api, rtc

from .call import LegEvents
from .config import Settings
from .events import Start

log = logging.getLogger("bridge.livekit")

SAMPLE_RATE = 8000
CLEAR_TOPIC = "phone.clear"
AGENT = rtc.ParticipantKind.PARTICIPANT_KIND_AGENT


def room_name(call_sid: str) -> str:
    return f"call-{call_sid}"


class LiveKitLeg:
    def __init__(self, lkapi: api.LiveKitAPI, room_name: str, events: LegEvents) -> None:
        self._api = lkapi
        self._room_name = room_name
        self._events = events
        self.room = rtc.Room()
        self.source = rtc.AudioSource(SAMPLE_RATE, 1)
        self._forwarders: set[asyncio.Task[None]] = set()
        self.room.on("track_subscribed", self._on_track_subscribed)
        self.room.on("data_received", self._on_data_received)
        self.room.on("participant_disconnected", self._on_participant_disconnected)
        self.room.on("disconnected", lambda reason: events.ended(f"room disconnected ({reason})"))

    async def send_caller_audio(self, samples: np.ndarray) -> None:
        frame = rtc.AudioFrame(samples.tobytes(), SAMPLE_RATE, 1, len(samples))
        await self.source.capture_frame(frame)

    async def close(self) -> None:
        for task in self._forwarders:
            task.cancel()
        await asyncio.gather(*self._forwarders, return_exceptions=True)
        with contextlib.suppress(Exception):
            await self.room.disconnect()
        try:
            await self._api.room.delete_room(api.DeleteRoomRequest(room=self._room_name))
            log.info("deleted room %s", self._room_name)
        except api.TwirpError as e:
            log.warning("deleting room %s failed: %s", self._room_name, e)
        await self.source.aclose()

    def _on_track_subscribed(
        self,
        track: rtc.Track,
        _publication: rtc.RemoteTrackPublication,
        participant: rtc.RemoteParticipant,
    ) -> None:
        if participant.kind != AGENT or track.kind != rtc.TrackKind.KIND_AUDIO:
            return
        task = asyncio.create_task(self._forward_agent_audio(track))
        self._forwarders.add(task)
        task.add_done_callback(self._forwarders.discard)

    async def _forward_agent_audio(self, track: rtc.Track) -> None:
        stream = rtc.AudioStream(track, sample_rate=SAMPLE_RATE, num_channels=1)
        try:
            async for event in stream:
                self._events.agent_audio(np.frombuffer(event.frame.data, dtype=np.int16))
        finally:
            await stream.aclose()

    def _on_data_received(self, packet: rtc.DataPacket) -> None:
        if packet.topic == CLEAR_TOPIC and packet.participant and packet.participant.kind == AGENT:
            self._events.clear()

    def _on_participant_disconnected(self, participant: rtc.RemoteParticipant) -> None:
        if participant.kind == AGENT:
            self._events.ended("agent left the room")


async def join(settings: Settings, lkapi: api.LiveKitAPI, start: Start, events: LegEvents) -> LiveKitLeg:
    """Create the call's room, join it as the caller, then dispatch the agent into it.

    The caller joins first so the agent's greeting never starts before anyone is subscribed.
    """
    name = room_name(start.call_sid)
    await lkapi.room.create_room(api.CreateRoomRequest(name=name, empty_timeout=30))
    leg = LiveKitLeg(lkapi, name, events)
    token = (
        api.AccessToken(settings.livekit_api_key, settings.livekit_api_secret)
        .with_identity(f"caller-{start.call_sid}")
        .with_name("caller")
        .with_ttl(timedelta(hours=6))
        .with_grants(api.VideoGrants(room_join=True, room=name, can_publish=True, can_subscribe=True))
        .to_jwt()
    )
    try:
        await leg.room.connect(settings.livekit_url, token)
        track = rtc.LocalAudioTrack.create_audio_track("caller", leg.source)
        options = rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
        await leg.room.local_participant.publish_track(track, options)
        metadata = json.dumps({"call_sid": start.call_sid, **start.custom_parameters})
        await lkapi.agent_dispatch.create_dispatch(
            api.CreateAgentDispatchRequest(agent_name=settings.agent_name, room=name, metadata=metadata)
        )
    except BaseException:
        await leg.close()
        raise
    log.info("joined %s and dispatched %s", name, settings.agent_name)
    return leg
