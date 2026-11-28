import asyncio

from livekit import rtc
from livekit.agents import AgentSession, AgentStateChangedEvent, vad
from livekit.agents.voice.turn import TurnHandlingOptions
from livekit.plugins import openai

from .config import Settings

LANGUAGE = "ja"
INSTRUCTIONS = "あなたは電話で応対する日本語の音声アシスタントです。短く丁寧に答えてください。"
GREETING = "お電話ありがとうございます。こちらはテスト用の音声エージェントです。ご用件をお話しください。"
CLEAR_TOPIC = "phone.clear"


def build_session(settings: Settings, vad_model: vad.VAD) -> AgentSession:
    endpoint = {"base_url": settings.models_base_url, "api_key": settings.models_api_key}
    turn_handling: TurnHandlingOptions = {"interruption": {"mode": "vad"}}
    if settings.turn_detection == "multilingual":
        from livekit.plugins.turn_detector.multilingual import MultilingualModel

        turn_handling["turn_detection"] = MultilingualModel()
    else:
        turn_handling["turn_detection"] = "vad"
    return AgentSession(
        stt=openai.STT(model=settings.stt_model, language=LANGUAGE, **endpoint),
        llm=openai.LLM(model=settings.llm_model, **endpoint),
        tts=openai.TTS(
            model=settings.tts_model,
            voice=settings.tts_voice,
            response_format=settings.tts_response_format,
            **endpoint,
        ),
        vad=vad_model,
        turn_handling=turn_handling,
        aec_warmup_duration=None,
    )


def signal_barge_in(session: AgentSession, room: rtc.Room) -> None:
    """Tell the bridge to drop audio the caller has not heard yet when the caller cuts in.

    The agent leaves "speaking" both when it finishes and when the caller interrupts it.
    Only the second case, where the caller is speaking at that moment, must flush the
    phone-side buffer, so the decision is made here, where both states are known.
    """
    pending: set[asyncio.Task[None]] = set()

    def on_agent_state_changed(ev: AgentStateChangedEvent) -> None:
        if ev.old_state != "speaking" or session.user_state != "speaking":
            return
        task = asyncio.create_task(
            room.local_participant.publish_data(b"clear", reliable=True, topic=CLEAR_TOPIC)
        )
        pending.add(task)
        task.add_done_callback(pending.discard)

    session.on("agent_state_changed", on_agent_state_changed)
