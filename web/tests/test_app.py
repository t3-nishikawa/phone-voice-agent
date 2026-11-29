import time

import jwt
import pytest
from fastapi.testclient import TestClient
from livekit import api

from app.main import Settings, create_app

KEY = "test-key"
SECRET = "test-secret-that-is-long-enough-for-hs256"
SETTINGS = Settings(
    livekit_api_key=KEY,
    livekit_api_secret=SECRET,
    livekit_public_url="ws://localhost:7880",
    agent_name="phone-agent",
)


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(SETTINGS))


def test_token_joins_its_own_room_and_dispatches_the_agent(client: TestClient) -> None:
    before = int(time.time())
    body = client.post("/api/token").json()

    claims = api.TokenVerifier(KEY, SECRET).verify(body["token"])
    assert body["url"] == "ws://localhost:7880"
    assert claims.identity == body["identity"]
    assert claims.video.room_join is True
    assert claims.video.room == body["room"]
    assert claims.video.can_subscribe is True
    assert claims.video.can_publish_sources == ["microphone"]
    assert [a.agent_name for a in claims.room_config.agents] == ["phone-agent"]

    raw = jwt.decode(body["token"], SECRET, algorithms=["HS256"], issuer=KEY)
    assert before + 600 <= raw["exp"] <= int(time.time()) + 600


def test_each_call_gets_a_fresh_room_and_identity(client: TestClient) -> None:
    first, second = client.post("/api/token").json(), client.post("/api/token").json()
    assert first["room"] != second["room"]
    assert first["identity"] != second["identity"]


def test_token_is_signed_with_the_api_secret(client: TestClient) -> None:
    token = client.post("/api/token").json()["token"]
    with pytest.raises(jwt.InvalidSignatureError):
        api.TokenVerifier(KEY, "some-other-secret-that-is-long-enough").verify(token)


def test_token_response_is_not_cached(client: TestClient) -> None:
    assert client.post("/api/token").headers["cache-control"] == "no-store"


def test_page_is_served_with_a_policy_that_allows_the_livekit_server(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    csp = response.headers["content-security-policy"]
    assert "connect-src 'self' ws://localhost:7880 http://localhost:7880" in csp
    assert "microphone=(self)" in response.headers["permissions-policy"]
