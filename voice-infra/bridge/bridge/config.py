import os
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    relay_url: str
    bridge_token: str
    livekit_url: str
    livekit_api_key: str
    livekit_api_secret: str
    agent_name: str = "phone-agent"
    pool_size: int = 2
    outbound_lead_ms: int = 60

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "Settings":
        return cls(
            relay_url=env["RELAY_BRIDGE_URL"],
            bridge_token=env["BRIDGE_TOKEN"],
            livekit_url=env["LIVEKIT_URL"],
            livekit_api_key=env["LIVEKIT_API_KEY"],
            livekit_api_secret=env["LIVEKIT_API_SECRET"],
            agent_name=env.get("AGENT_NAME", "phone-agent"),
            pool_size=int(env.get("POOL_SIZE", "2")),
            outbound_lead_ms=int(env.get("OUTBOUND_LEAD_MS", "60")),
        )
