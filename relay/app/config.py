import os
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    bridge_token: str
    acquire_timeout_s: float = 5.0
    public_url: str | None = None
    twilio_auth_token: str | None = None
    origin_secret: str | None = None
    browser_key: str | None = None

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "Settings":
        bridge_token = env.get("BRIDGE_TOKEN", "")
        if not bridge_token:
            raise RuntimeError("BRIDGE_TOKEN must be set")
        return cls(
            bridge_token=bridge_token,
            acquire_timeout_s=float(env.get("RELAY_ACQUIRE_TIMEOUT_S", "5")),
            public_url=env.get("RELAY_PUBLIC_URL") or None,
            twilio_auth_token=env.get("TWILIO_AUTH_TOKEN") or None,
            origin_secret=env.get("ORIGIN_SECRET") or None,
            browser_key=env.get("BROWSER_KEY") or None,
        )
