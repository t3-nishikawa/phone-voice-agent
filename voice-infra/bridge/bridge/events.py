"""Twilio Media Streams messages, parsed at the boundary into a tagged union."""

import base64
import binascii
import json
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Connected:
    pass


@dataclass(frozen=True)
class Start:
    stream_sid: str
    call_sid: str
    account_sid: str
    custom_parameters: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Media:
    payload: bytes


@dataclass(frozen=True)
class Mark:
    name: str


@dataclass(frozen=True)
class Dtmf:
    digit: str


@dataclass(frozen=True)
class Stop:
    pass


TwilioEvent = Connected | Start | Media | Mark | Dtmf | Stop

MEDIA_FORMAT = {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1}


class InvalidEvent(ValueError):
    pass


def parse_event(raw: str) -> TwilioEvent | None:
    """Parse one Twilio message. Returns None for event types this bridge does not know."""
    try:
        message = json.loads(raw)
        if not isinstance(message, dict):
            raise InvalidEvent("message is not a JSON object")
        return _parse(message)
    except (KeyError, TypeError, json.JSONDecodeError, binascii.Error) as e:
        raise InvalidEvent(f"malformed Twilio message: {e!r}") from e


def _parse(message: dict[str, Any]) -> TwilioEvent | None:
    match message.get("event"):
        case "connected":
            return Connected()
        case "start":
            start = message["start"]
            media_format = start["mediaFormat"]
            if {k: media_format.get(k) for k in MEDIA_FORMAT} != MEDIA_FORMAT:
                raise InvalidEvent(f"unsupported media format: {media_format}")
            return Start(
                stream_sid=start["streamSid"],
                call_sid=start["callSid"],
                account_sid=start["accountSid"],
                custom_parameters=dict(start.get("customParameters") or {}),
            )
        case "media":
            return Media(payload=base64.b64decode(message["media"]["payload"], validate=True))
        case "mark":
            return Mark(name=message["mark"]["name"])
        case "dtmf":
            return Dtmf(digit=message["dtmf"]["digit"])
        case "stop":
            return Stop()
        case _:
            return None


def media_message(stream_sid: str, payload: bytes) -> str:
    return json.dumps(
        {
            "event": "media",
            "streamSid": stream_sid,
            "media": {"payload": base64.b64encode(payload).decode("ascii")},
        }
    )


def clear_message(stream_sid: str) -> str:
    return json.dumps({"event": "clear", "streamSid": stream_sid})
