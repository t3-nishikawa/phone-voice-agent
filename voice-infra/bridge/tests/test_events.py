import base64
import json

import pytest

from bridge.events import (
    Connected,
    Dtmf,
    InvalidEvent,
    Mark,
    Media,
    Start,
    Stop,
    clear_message,
    media_message,
    parse_event,
)

STREAM_SID = "MZ00000000000000000000000000000001"
CALL_SID = "CA00000000000000000000000000000001"


def start_message(**media_format):
    return json.dumps(
        {
            "event": "start",
            "sequenceNumber": "1",
            "start": {
                "accountSid": "AC00000000000000000000000000000001",
                "streamSid": STREAM_SID,
                "callSid": CALL_SID,
                "tracks": ["inbound"],
                "mediaFormat": {
                    "encoding": "audio/x-mulaw",
                    "sampleRate": 8000,
                    "channels": 1,
                    **media_format,
                },
                "customParameters": {"from": "+815000000000"},
            },
            "streamSid": STREAM_SID,
        }
    )


def test_connected():
    raw = json.dumps({"event": "connected", "protocol": "Call", "version": "1.0.0"})
    assert parse_event(raw) == Connected()


def test_start_carries_sids_and_custom_parameters():
    assert parse_event(start_message()) == Start(
        stream_sid=STREAM_SID,
        call_sid=CALL_SID,
        account_sid="AC00000000000000000000000000000001",
        custom_parameters={"from": "+815000000000"},
    )


def test_start_with_a_non_mulaw_format_is_rejected():
    with pytest.raises(InvalidEvent):
        parse_event(start_message(encoding="audio/l16", sampleRate=16000))


def test_media_payload_is_base64_decoded():
    payload = bytes(range(160))
    raw = json.dumps(
        {
            "event": "media",
            "sequenceNumber": "3",
            "media": {
                "track": "inbound",
                "chunk": "1",
                "timestamp": "5",
                "payload": base64.b64encode(payload).decode(),
            },
            "streamSid": STREAM_SID,
        }
    )
    assert parse_event(raw) == Media(payload=payload)


def test_mark_dtmf_stop():
    mark = {"event": "mark", "streamSid": STREAM_SID, "mark": {"name": "greeting"}}
    dtmf = {"event": "dtmf", "streamSid": STREAM_SID, "dtmf": {"track": "inbound_track", "digit": "5"}}
    stop = {"event": "stop", "streamSid": STREAM_SID, "stop": {"callSid": CALL_SID}}
    assert parse_event(json.dumps(mark)) == Mark(name="greeting")
    assert parse_event(json.dumps(dtmf)) == Dtmf(digit="5")
    assert parse_event(json.dumps(stop)) == Stop()


def test_unknown_event_type_is_ignored():
    assert parse_event(json.dumps({"event": "something-new", "x": 1})) is None


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        "[1, 2]",
        json.dumps({"event": "start"}),
        json.dumps({"event": "media", "media": {"payload": "***not base64***"}}),
        json.dumps({"event": "mark", "mark": {}}),
    ],
)
def test_malformed_messages_raise_invalid_event(raw):
    with pytest.raises(InvalidEvent):
        parse_event(raw)


def test_outbound_messages_round_trip_through_the_parser_shape():
    payload = b"\xff" * 160
    media = json.loads(media_message(STREAM_SID, payload))
    assert media["event"] == "media"
    assert media["streamSid"] == STREAM_SID
    assert base64.b64decode(media["media"]["payload"]) == payload
    assert json.loads(clear_message(STREAM_SID)) == {"event": "clear", "streamSid": STREAM_SID}
