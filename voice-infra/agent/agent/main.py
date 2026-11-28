import logging

from livekit.agents import Agent, AgentServer, JobContext, JobProcess
from livekit.plugins import silero, turn_detector  # noqa: F401  (registers the EOU model runner)

from .config import Settings
from .session import GREETING, INSTRUCTIONS, build_session, signal_barge_in

log = logging.getLogger("phone-agent")
settings = Settings.from_env()

server = AgentServer(num_idle_processes=settings.idle_processes)


def prewarm(proc: JobProcess) -> None:
    proc.userdata["vad"] = silero.VAD.load()


server.setup_fnc = prewarm


@server.rtc_session(agent_name=settings.agent_name)
async def entrypoint(ctx: JobContext) -> None:
    session = build_session(settings, ctx.proc.userdata["vad"])
    signal_barge_in(session, ctx.room)
    await session.start(agent=Agent(instructions=INSTRUCTIONS), room=ctx.room)
    log.info("session started in room %s", ctx.room.name)
    session.say(GREETING)
