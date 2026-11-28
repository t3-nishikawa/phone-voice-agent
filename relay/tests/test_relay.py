import json
import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app import twilio_signature
from app.config import Settings
from app.main import create_app

TOKEN = "bridge-token"
BRIDGE_AUTH = {"Authorization": f"Bearer {TOKEN}"}

CONNECTED = json.dumps({"event": "connected", "protocol": "Call", "version": "1.0.0"})
START = json.dumps(
    {
        "event": "start",
        "sequenceNumber": "1",
        "start": {
            "accountSid": "AC1",
            "streamSid": "MZ1",
            "callSid": "CA1",
            "tracks": ["inbound"],
            "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1},
        },
        "streamSid": "MZ1",
    }
)
MEDIA = json.dumps({"event": "media", "streamSid": "MZ1", "media": {"payload": "//8="}})


def client_for(**overrides) -> TestClient:
    settings = Settings(bridge_token=TOKEN, acquire_timeout_s=0.3, **overrides)
    return TestClient(create_app(settings))


def idle_bridges(client: TestClient) -> int:
    return client.get("/healthz").json()["idle_bridges"]


def wait_for_idle(client: TestClient, expected: int) -> None:
    deadline = time.monotonic() + 5
    while idle_bridges(client) != expected:
        assert time.monotonic() < deadline, f"idle bridges never reached {expected}"
        time.sleep(0.01)


def test_call_is_paired_with_an_idle_bridge_and_relayed_verbatim_both_ways():
    with client_for() as client, client.websocket_connect("/bridge", headers=BRIDGE_AUTH) as bridge:
        wait_for_idle(client, 1)
        with client.websocket_connect("/twilio") as twilio:
            for message in (CONNECTED, START, MEDIA):
                twilio.send_text(message)
            assert [bridge.receive_text() for _ in range(3)] == [CONNECTED, START, MEDIA]
            assert idle_bridges(client) == 0

            reply = json.dumps({"event": "media", "streamSid": "MZ1", "media": {"payload": "AAA="}})
            bridge.send_text(reply)
            assert twilio.receive_text() == reply
        with pytest.raises(WebSocketDisconnect):
            bridge.receive_text()


def test_bridge_closing_ends_the_call_on_the_twilio_side():
    with client_for() as client, client.websocket_connect("/twilio") as twilio:
        with client.websocket_connect("/bridge", headers=BRIDGE_AUTH) as bridge:
            twilio.send_text(CONNECTED)
            twilio.send_text(START)
            assert bridge.receive_text() == CONNECTED
        with pytest.raises(WebSocketDisconnect):
            twilio.receive_text()


def test_call_waits_for_a_bridge_that_connects_within_the_timeout():
    with client_for() as client, client.websocket_connect("/twilio") as twilio:
        twilio.send_text(CONNECTED)
        twilio.send_text(START)
        with client.websocket_connect("/bridge", headers=BRIDGE_AUTH) as bridge:
            assert bridge.receive_text() == CONNECTED
            assert bridge.receive_text() == START


def test_call_is_closed_when_no_bridge_is_idle_before_the_timeout():
    with client_for() as client, client.websocket_connect("/twilio") as twilio:
        twilio.send_text(CONNECTED)
        twilio.send_text(START)
        with pytest.raises(WebSocketDisconnect):
            twilio.receive_text()


def test_bridge_that_disconnects_while_idle_leaves_the_pool_and_is_never_assigned():
    with client_for() as client:
        with client.websocket_connect("/bridge", headers=BRIDGE_AUTH):
            wait_for_idle(client, 1)
        wait_for_idle(client, 0)
        with client.websocket_connect("/twilio") as twilio:
            twilio.send_text(CONNECTED)
            twilio.send_text(START)
            with pytest.raises(WebSocketDisconnect):
                twilio.receive_text()


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}])
def test_bridge_without_the_token_is_rejected(headers):
    with client_for() as client:
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/bridge", headers=headers):
                pass
        assert idle_bridges(client) == 0


def test_twiml_points_the_stream_at_the_relay():
    with client_for() as client:
        response = client.post("/twiml", data={"CallSid": "CA1"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/xml")
    assert '<Connect><Stream url="ws://testserver/twilio" /></Connect>' in response.text


def test_twiml_uses_the_public_url_behind_cloudfront():
    with client_for(public_url="https://d111.cloudfront.net") as client:
        response = client.post("/twiml", data={"CallSid": "CA1"})
    assert 'url="wss://d111.cloudfront.net/twilio"' in response.text


def test_twilio_signature_is_enforced_when_an_auth_token_is_set():
    params = {"CallSid": "CA1", "From": "+815000000000"}
    url = "https://d111.cloudfront.net/twiml"
    good = twilio_signature.compute_signature("auth", url, params.items())
    with client_for(public_url="https://d111.cloudfront.net", twilio_auth_token="auth") as client:
        signed = client.post("/twiml", data=params, headers={"X-Twilio-Signature": good})
        forged = client.post("/twiml", data=params, headers={"X-Twilio-Signature": "bad"})
        unsigned = client.post("/twiml", data=params)
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/twilio"):
                pass
        ws_signature = twilio_signature.compute_signature("auth", "wss://d111.cloudfront.net/twilio")
        with client.websocket_connect("/twilio", headers={"X-Twilio-Signature": ws_signature}):
            pass
    assert (signed.status_code, forged.status_code, unsigned.status_code) == (200, 403, 403)


def test_twilio_signature_matches_twilio_documented_example():
    # https://www.twilio.com/docs/usage/security#validating-requests
    params = {
        "CallSid": "CA1234567890ABCDE",
        "Caller": "+12349013030",
        "Digits": "1234",
        "From": "+12349013030",
        "To": "+18005551212",
    }
    signature = twilio_signature.compute_signature(
        "12345", "https://mycompany.com/myapp.php?foo=1&bar=2", params.items()
    )
    assert signature == "0/KCTR6DLpKmkAf8muzZqo1nDgQ="


def test_origin_secret_is_required_except_for_healthz_when_set():
    with client_for(origin_secret="s3cret") as client:
        assert client.post("/twiml").status_code == 403
        assert client.post("/twiml", headers={"X-Origin-Secret": "s3cret"}).status_code == 200
        assert client.get("/healthz").status_code == 200
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/bridge", headers=BRIDGE_AUTH):
                pass
        with client.websocket_connect("/bridge", headers={**BRIDGE_AUTH, "X-Origin-Secret": "s3cret"}):
            wait_for_idle(client, 1)
