import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

TurnDetection = Literal["multilingual", "vad"]


@dataclass(frozen=True)
class Settings:
    models_base_url: str
    models_api_key: str
    agent_name: str = "phone-agent"
    stt_model: str = "mock-stt"
    llm_model: str = "mock-llm"
    tts_model: str = "mock-tts"
    tts_voice: str = "default"
    tts_response_format: str = "wav"
    turn_detection: TurnDetection = "multilingual"
    idle_processes: int = 1

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "Settings":
        turn_detection = env.get("TURN_DETECTION", "multilingual")
        if turn_detection not in ("multilingual", "vad"):
            raise RuntimeError(f"TURN_DETECTION must be multilingual or vad, got {turn_detection!r}")
        defaults = cls(models_base_url="", models_api_key="")
        return cls(
            models_base_url=env["MODELS_BASE_URL"],
            models_api_key=env["MODELS_API_KEY"],
            agent_name=env.get("AGENT_NAME", defaults.agent_name),
            stt_model=env.get("STT_MODEL", defaults.stt_model),
            llm_model=env.get("LLM_MODEL", defaults.llm_model),
            tts_model=env.get("TTS_MODEL", defaults.tts_model),
            tts_voice=env.get("TTS_VOICE", defaults.tts_voice),
            tts_response_format=env.get("TTS_RESPONSE_FORMAT", defaults.tts_response_format),
            turn_detection=turn_detection,
            idle_processes=int(env.get("AGENT_IDLE_PROCESSES", defaults.idle_processes)),
        )
