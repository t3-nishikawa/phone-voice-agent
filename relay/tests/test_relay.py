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


BROWSER_KEY = "browser-key"
AUTH = json.dumps({"event": "auth", "key": BROWSER_KEY})


def browser_client(**overrides) -> TestClient:
    return client_for(browser_key=BROWSER_KEY, **overrides)


def close_code(ws) -> int:
    with pytest.raises(WebSocketDisconnect) as closed:
        ws.receive_text()
    return closed.value.code


def test_browser_calls_are_refused_outright_without_a_browser_key():
    with client_for() as client, client.websocket_connect("/bridge", headers=BRIDGE_AUTH):
        wait_for_idle(client, 1)
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/browser/ws"):
                pass
        assert idle_bridges(client) == 1


@pytest.mark.parametrize(
    "first",
    [
        json.dumps({"event": "auth", "key": "wrong"}),
        json.dumps({"event": "auth"}),
        json.dumps({"event": "auth", "key": 1}),
        CONNECTED,
        "not json",
        json.dumps({"event": "auth", "key": BROWSER_KEY + "x" * 2000}),
    ],
)
def test_browser_without_the_key_in_its_first_message_is_closed_before_taking_a_bridge(first):
    with browser_client() as client, client.websocket_connect("/bridge", headers=BRIDGE_AUTH):
        wait_for_idle(client, 1)
        with client.websocket_connect("/browser/ws") as browser:
            browser.send_text(first)
            assert close_code(browser) == 1008
        assert idle_bridges(client) == 1


def test_browser_that_never_sends_the_key_is_closed_after_the_auth_timeout(monkeypatch):
    monkeypatch.setattr("app.main.BROWSER_AUTH_TIMEOUT_S", 0.1)
    with browser_client() as client, client.websocket_connect("/browser/ws") as browser:
        assert close_code(browser) == 1008


def test_browser_call_reaches_a_bridge_with_a_start_the_relay_wrote():
    with browser_client() as client, client.websocket_connect("/bridge", headers=BRIDGE_AUTH) as bridge:
        wait_for_idle(client, 1)
        with client.websocket_connect("/browser/ws") as browser:
            browser.send_text(AUTH)
            assert bridge.receive_text() == CONNECTED
            start = bridge.receive_text()
            assert browser.receive_text() == start, "the browser learns its call from the same start"
            parsed = json.loads(start)["start"]
            assert parsed["callSid"].startswith("browser-")
            assert parsed["mediaFormat"] == {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1}
            assert parsed["customParameters"] == {}
            assert idle_bridges(client) == 0

            browser.send_text(MEDIA)
            assert bridge.receive_text() == MEDIA
            clear = json.dumps({"event": "clear", "streamSid": parsed["streamSid"]})
            bridge.send_text(clear)
            assert browser.receive_text() == clear
            stop = json.dumps({"event": "stop"})
            browser.send_text(stop)
            assert bridge.receive_text() == stop


def test_each_browser_call_gets_its_own_call_sid():
    sids = []
    with browser_client() as client:
        for _ in range(2):
            with client.websocket_connect("/bridge", headers=BRIDGE_AUTH) as bridge:
                wait_for_idle(client, 1)
                with client.websocket_connect("/browser/ws") as browser:
                    browser.send_text(AUTH)
                    sids.append(json.loads(browser.receive_text())["start"]["callSid"])
    assert sids[0] != sids[1]


@pytest.mark.parametrize("sent", [START, json.dumps({"event": "media", "media": {"payload": "A" * 2000}})])
def test_browser_cannot_send_its_own_start_or_oversized_frames(sent):
    with browser_client() as client, client.websocket_connect("/bridge", headers=BRIDGE_AUTH) as bridge:
        wait_for_idle(client, 1)
        with client.websocket_connect("/browser/ws") as browser:
            browser.send_text(AUTH)
            browser.receive_text()
            bridge.receive_text(), bridge.receive_text()
            browser.send_text(sent)
            assert close_code(bridge) == 1000, "the call ends and the bridge never sees the message"


def test_browser_call_is_closed_with_try_again_later_when_no_bridge_is_idle():
    with browser_client() as client, client.websocket_connect("/browser/ws") as browser:
        browser.send_text(AUTH)
        assert close_code(browser) == 1013


def test_bridge_hanging_up_ends_the_browser_call_normally():
    with browser_client() as client, client.websocket_connect("/browser/ws") as browser:
        with client.websocket_connect("/bridge", headers=BRIDGE_AUTH) as bridge:
            browser.send_text(AUTH)
            bridge.receive_text()
            browser.receive_text()
        assert close_code(browser) == 1000


def test_the_call_page_is_served_with_its_security_headers():
    with browser_client() as client:
        page = client.get("/browser/")
        redirect = client.get("/browser", follow_redirects=False)
        worklet = client.get("/browser/phone-worklet.js")
    assert page.status_code == 200 and "<main id=\"app\"" in page.text
    assert "require-trusted-types-for 'script'" in page.headers["content-security-policy"]
    assert page.headers["permissions-policy"] == "camera=(), geolocation=(), microphone=(self)"
    assert (redirect.status_code, redirect.headers["location"]) == (307, "/browser/")
    assert worklet.status_code == 200 and worklet.headers["content-type"].startswith("text/javascript")


def test_origin_secret_covers_the_browser_page_and_socket():
    with browser_client(origin_secret="s3cret") as client:
        assert client.get("/browser/").status_code == 403
        assert client.get("/browser/", headers={"X-Origin-Secret": "s3cret"}).status_code == 200
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/browser/ws") as browser:
                browser.send_text(AUTH)
                browser.receive_text()
