"""Serves the call page and mints the token that puts a browser and the agent in a fresh room."""

import os
import secrets
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from livekit import api

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
TOKEN_TTL = timedelta(minutes=10)


@dataclass(frozen=True)
class Settings:
    livekit_api_key: str
    livekit_api_secret: str
    livekit_public_url: str = "ws://localhost:7880"
    agent_name: str = "phone-agent"

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "Settings":
        defaults = cls(livekit_api_key="", livekit_api_secret="")
        return cls(
            livekit_api_key=env["LIVEKIT_API_KEY"],
            livekit_api_secret=env["LIVEKIT_API_SECRET"],
            livekit_public_url=env.get("LIVEKIT_PUBLIC_URL", defaults.livekit_public_url),
            agent_name=env.get("AGENT_NAME", defaults.agent_name),
        )


def mint_call(settings: Settings) -> dict[str, str]:
    """A new room per call. LiveKit creates it on join and dispatches the agent named in the token."""
    room = f"web-{secrets.token_hex(6)}"
    identity = f"browser-{secrets.token_hex(6)}"
    token = (
        api.AccessToken(settings.livekit_api_key, settings.livekit_api_secret)
        .with_identity(identity)
        .with_ttl(TOKEN_TTL)
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=room,
                can_subscribe=True,
                can_publish_sources=["microphone"],
                can_publish_data=False,
            )
        )
        .with_room_config(api.RoomConfiguration(agents=[api.RoomAgentDispatch(agent_name=settings.agent_name)]))
        .to_jwt()
    )
    return {"url": settings.livekit_public_url, "token": token, "room": room, "identity": identity}


def security_headers(settings: Settings) -> dict[str, str]:
    livekit = urlsplit(settings.livekit_public_url)
    http_scheme = "https" if livekit.scheme == "wss" else "http"
    csp = "; ".join(
        [
            "default-src 'self'",
            # livekit-client signals over WebSocket and probes /rtc/validate over HTTP when that fails
            f"connect-src 'self' {livekit.scheme}://{livekit.netloc} {http_scheme}://{livekit.netloc}",
            "style-src 'self' https://fonts.googleapis.com",
            "font-src https://fonts.gstatic.com",
            "object-src 'none'",
            "base-uri 'none'",
            "frame-ancestors 'none'",
            "require-trusted-types-for 'script'",
        ]
    )
    return {
        "Content-Security-Policy": csp,
        "Permissions-Policy": "camera=(), geolocation=(), microphone=(self)",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
    }


def create_app(settings: Settings) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    headers = security_headers(settings)

    @app.middleware("http")
    async def add_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        response.headers.update(headers)
        response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
        return response

    @app.post("/api/token")
    async def token() -> dict[str, str]:
        return mint_call(settings)

    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app


def create_app_from_env() -> FastAPI:
    return create_app(Settings.from_env())
