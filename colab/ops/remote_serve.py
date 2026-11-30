"""Provision the Colab VM and run the voice stack on it until the deadline. Runs on the VM.

The holder (ops.py) sends this file with `colab exec -f`, so it runs in the VM's Jupyter kernel,
and Colab keeps the VM while it runs. It unpacks the uploaded `git archive`, installs Ollama,
uv and livekit-server, and starts four processes that talk over 127.0.0.1: the model gateway
(colab/gateway/start.py), livekit-server, the agent and the bridge. Only the bridge leaves the
VM: it keeps POOL_SIZE idle WebSockets open to the relay at wss://<CloudFront>/bridge, and
calls arrive on them. The models download to /content each time, because mounting Google
Drive needs a person at a browser.

Secrets: BRIDGE_TOKEN, and TWILIO_AUTH_TOKEN in E2E mode, come from the env file the holder
uploaded; it is deleted once read. The LiveKit key and secret and the gateway's MODELS_API_KEY
never leave the VM, so each VM makes its own. Every secret value is masked in what this prints,
and the ones made here are printed only as sha256 fingerprints, which `ops.py check-log` uses
to search the logs for them.

The VM ends itself at PVA_DEADLINE (epoch seconds), whether or not anyone is connected: this
exec unassigns the VM as soon as it stops serving for any reason, and a detached process
unassigns it 15 seconds after the deadline in case this exec is stuck.

Env, set by the holder with `colab exec --env`: PVA_DEADLINE, PVA_CODE (the uploaded
`git archive`), PVA_SECRETS (the uploaded env file), PVA_RELAY_URL (https://<CloudFront>),
PVA_TORCH (the gateway's torch group: cu126, or cu130 for Blackwell), any of MODEL_ENV that
replace the milestone 2 picks, and in E2E mode PVA_E2E_CALLS: once serving, run tools/e2e.py
with that many calls, print the E2E_RESULT line, and end instead of serving until the deadline.

In bench mode (`ops.py bench`), PVA_BENCH holds bench.py's arguments and PVA_TORCH the bench's
torch group (cu126, or cu130 for Blackwell). The VM then runs no voice stack and gets no
secrets: it runs colab/bench/bench.py, whose `BENCH {...}` lines ops.py collects, prints the
BENCH_RESULT line, and ends.
"""

import contextlib
import hashlib
import json
import os
import shlex
import signal
import subprocess
import sys
import time
import traceback
import urllib.request
from collections.abc import Callable, Iterable
from pathlib import Path
from secrets import token_urlsafe

WORK = Path(os.environ.get("PVA_WORK", "/content/pva"))  # another directory to try this off Colab
GATEWAY = WORK / "colab/gateway"
AGENT = WORK / "voice-infra/agent"
BRIDGE = WORK / "voice-infra/bridge"
TOOLS = WORK / "tools"
BENCH = WORK / "colab/bench"
IRODORI_SERVER = WORK / "irodori-server"
LIVEKIT = WORK / "bin/livekit-server"
AGENT_HF = WORK / "hf"
CACHE = Path("/content/models")
UV = "/usr/local/bin/uv"
GATEWAY_PORT = 8000
GATEWAY_URL = f"http://127.0.0.1:{GATEWAY_PORT}"
LIVEKIT_HTTP_URL = "http://127.0.0.1:7880"
LIVEKIT_WS_URL = "ws://127.0.0.1:7880"
AGENT_HEALTH_URL = "http://127.0.0.1:8081/"  # 503 until LiveKit has registered the worker
POOL_SIZE = 2
# The version of the livekit/livekit-server image that voice-infra ran; the sha256 is the release's checksums.txt.
LIVEKIT_VERSION = "1.13.11"
LIVEKIT_SHA256 = "1e9ee90ca301e1842b2887fc77cb122759756a9c8aeb4334ee91de3325ec43fb"
LIVEKIT_TARBALL = (
    f"https://github.com/livekit/livekit/releases/download/v{LIVEKIT_VERSION}/livekit_{LIVEKIT_VERSION}_linux_amd64.tar.gz"
)
# Irodori-TTS-Server, a TTS candidate that bench.py starts in its own venv (docs/model-bench-g4.md).
IRODORI_SERVER_REPO = "https://github.com/Aratako/Irodori-TTS-Server.git"
IRODORI_SERVER_COMMIT = "b3c34e13f1c5a0c064bb8922e040c32e26dc6d1d"
# The milestone 2 picks (docs/milestone-2.md). The gateway loads them and the agent asks for them.
MODELS = {
    "STT_MODEL": "dropbox-dash/faster-whisper-large-v3-turbo",
    "LLM_MODEL": "gemma3:4b",
    "TTS_MODEL": "koharune-ami",
}
AGENT_ENV = {
    "AGENT_NAME": "phone-agent",
    "TTS_VOICE": "Neutral",
    "TTS_RESPONSE_FORMAT": "wav",
    "TURN_DETECTION": "multilingual",
    "AGENT_IDLE_PROCESSES": "1",
}
# The holder passes these on from its own environment, to run other models than MODELS.
MODEL_ENV = ("STT_MODEL", "LLM_MODEL", "TTS_REPO", "TTS_MODEL", "TTS_VOICE")
EXPECT_WORDS = ("大男",)  # in the transcript of tools/fetch_speech.py's sample
# ops.py reads these two lines from the exec's output.
E2E_RESULT = "E2E result:"
BENCH_RESULT = "bench result:"
FINGERPRINTS = "sha256 of the secrets made on this VM:"
# The request google.colab.runtime.unassign() makes; the reaper runs outside the kernel.
REAPER = """
import os, time, urllib.request
time.sleep(max(0, {deadline} + 15 - time.time()))
url = f"http://{{os.environ['TBE_RUNTIME_ADDR']}}/unassign"
urllib.request.urlopen(urllib.request.Request(url, method="POST"), timeout=60)
"""

started = time.monotonic()
masked: list[str] = []
processes: dict[str, subprocess.Popen] = {}  # each leads its own process group, killed before the VM goes


def say(message: str) -> None:
    for value in masked:
        message = message.replace(value, "***")
    print(f"[remote {time.monotonic() - started:5.0f}s] {message}", flush=True)


def timed(name, fn, *args):
    began = time.monotonic()
    result = fn(*args)
    say(f"[time] {name}: {time.monotonic() - began:.1f}s")
    return result


def stream(argv: list[str], **kwargs) -> int:
    """Run argv, pass its output on line by line, and return its exit code."""
    process = subprocess.Popen(
        argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **kwargs
    )
    for line in process.stdout:
        say("  " + line.rstrip())
    return process.wait()


def sh(command: str) -> None:
    if code := stream(["bash", "-c", f"set -euo pipefail\n{command}"]):
        raise RuntimeError(f"exited {code}: {command}")


def answers(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            return response.status == 200
    except OSError:
        return False


def idle_bridges(relay_url: str) -> int | None:
    """The idle bridge count on the relay's /healthz, or None when the relay does not answer it.

    With AWS stopped, CloudFront serves the S3 origin instead, which answers 403.
    """
    try:
        with urllib.request.urlopen(f"{relay_url}/healthz", timeout=10) as response:
            return int(json.load(response)["idle_bridges"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def fingerprint_line(values: Iterable[str]) -> str:
    return " ".join([FINGERPRINTS, *(hashlib.sha256(value.encode()).hexdigest() for value in values)])


def read_secrets(path: Path) -> dict[str, str]:
    try:
        uploaded = dict(line.split("=", 1) for line in path.read_text().splitlines() if line)
    finally:
        path.unlink(missing_ok=True)
    masked.extend(uploaded.values())
    return uploaded


def make_keys() -> dict[str, str]:
    """The keys only this VM's processes use: they are made here and never leave it."""
    keys = {name: token_urlsafe(32) for name in ("LIVEKIT_API_KEY", "LIVEKIT_API_SECRET", "MODELS_API_KEY")}
    masked.extend(keys.values())
    say(fingerprint_line(keys.values()))
    return keys


def unpack(code: Path) -> None:
    sh(f"rm -rf {WORK}; mkdir -p {WORK} {LIVEKIT.parent}; tar -xzf {code} -C {WORK}; rm {code}")


def install_livekit() -> None:
    tarball = WORK / "livekit.tar.gz"
    sh(
        f"curl -fsSL -o {tarball} {LIVEKIT_TARBALL}\n"
        f"echo '{LIVEKIT_SHA256}  {tarball}' | sha256sum -c -\n"
        f"tar -xzf {tarball} -C {LIVEKIT.parent} livekit-server\n"
        f"rm {tarball}"
    )


def model_settings() -> dict[str, str]:
    """MODELS and the agent's TTS_VOICE, with what the holder passed on."""
    defaults = {**MODELS, "TTS_VOICE": AGENT_ENV["TTS_VOICE"]}
    return {**defaults, **{key: os.environ[key] for key in MODEL_ENV if os.environ.get(key)}}


def sync(projects: Iterable[Path], torch_group: str = "cu126") -> None:
    """The projects' venvs, then the agent's turn-detector weights, as the Dockerfiles build them.

    The bytecode is compiled at sync, as UV_COMPILE_BYTECODE does in the Dockerfiles: on a fresh T4
    the bench's Style-Bert-VITS2 lost the spaces between phonemes (the same failure went away
    locally with fresh bytecode), and compiling up front also takes the first import off startup.

    uv fetches Python 3.12 when the VM's does not match requires-python.
    """
    for project in projects:
        groups = f"--no-default-groups --group {torch_group}" if project == GATEWAY else "--no-dev"
        sh(f"cd {project} && {UV} sync --frozen {groups} --quiet --compile-bytecode")
    sh(f"cd {AGENT} && HF_HOME={AGENT_HF} .venv/bin/python -m livekit.agents download-files")


def provision(code: Path, e2e: bool) -> None:
    unpack(code)
    sh("command -v zstd > /dev/null || (apt-get -qq update && apt-get -qq install -y zstd > /dev/null)")
    sh(f"sh {GATEWAY}/install_ollama.sh /usr/local")
    sh("curl -LsSf https://astral.sh/uv/0.9.21/install.sh | UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh")
    install_livekit()
    sync([GATEWAY, AGENT, BRIDGE, *([TOOLS] if e2e else [])], os.environ.get("PVA_TORCH", "cu126"))
    if "Irodori-TTS" in model_settings().get("TTS_REPO", ""):
        install_irodori_server()


def install_irodori_server() -> None:
    """Irodori-TTS-Server in its own venv; the gateway runs it for an Irodori-TTS TTS_REPO."""
    sh(
        f"git clone -q {IRODORI_SERVER_REPO} {IRODORI_SERVER} && cd {IRODORI_SERVER}"
        f" && git checkout -q {IRODORI_SERVER_COMMIT} && {UV} sync --frozen --quiet --extra cu128 --compile-bytecode"
    )


def provision_bench(code: Path, torch_group: str) -> None:
    unpack(code)
    sh("command -v zstd > /dev/null || (apt-get -qq update && apt-get -qq install -y zstd > /dev/null)")
    sh(f"sh {GATEWAY}/install_ollama.sh /usr/local")
    sh("curl -LsSf https://astral.sh/uv/0.9.21/install.sh | UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh")
    sh(f"cd {BENCH} && {UV} sync --frozen --quiet --no-default-groups --group {torch_group} --compile-bytecode")
    install_irodori_server()
    sh(f"{BENCH}/.venv/bin/python -I {TOOLS}/fetch_speech.py")


def run_bench(args: list[str]) -> bool:
    argv = [
        str(BENCH / ".venv/bin/python"), "bench.py", "--speech", str(TOOLS / ".data/speech_full_8k.wav"),
        "--cache", str(CACHE), "--irodori-server", str(IRODORI_SERVER), *args,
    ]
    passed = stream(argv, cwd=BENCH, env={**os.environ, "PYTHONUNBUFFERED": "1"}) == 0
    say(resources())
    return passed


def log_tail(name: str, lines: int = 40) -> str:
    return "\n".join((WORK / f"{name}.log").read_text(errors="replace").splitlines()[-lines:])


def check_alive() -> None:
    for name, process in processes.items():
        if process.poll() is not None:
            raise RuntimeError(f"{name} exited {process.returncode}:\n{log_tail(name)}")


def start(
    name: str, argv: list[str], cwd: Path, env: dict[str, str], ready: Callable[[], bool], timeout: float, show: str = ""
) -> None:
    """Start argv in its own process group with its output in WORK/<name>.log, and return once ready().

    Log lines that start with `show` are passed on while it starts.
    """
    began = time.monotonic()
    log = WORK / f"{name}.log"
    processes[name] = subprocess.Popen(
        argv, cwd=cwd, env={**os.environ, "PYTHONUNBUFFERED": "1", **env},
        stdin=subprocess.DEVNULL, stdout=log.open("w"), stderr=subprocess.STDOUT, start_new_session=True,
    )
    shown = 0
    while not ready():
        lines = log.read_text(errors="replace").splitlines()
        for line in lines[shown:]:
            if show and line.startswith(show):
                say("  " + line)
        shown = len(lines)
        check_alive()
        if time.monotonic() - began > timeout:
            raise RuntimeError(f"{name} was not ready within {timeout:.0f}s:\n{log_tail(name)}")
        time.sleep(2)
    say(f"[time] {name} ready: {time.monotonic() - began:.1f}s")


def start_gateway(keys: dict[str, str]) -> None:
    env = {
        **model_settings(), "MODELS_API_KEY": keys["MODELS_API_KEY"], "MODEL_CACHE_DIR": str(CACHE),
        "PORT": str(GATEWAY_PORT), "IRODORI_SERVER_DIR": str(IRODORI_SERVER),
    }
    start("gateway", [str(GATEWAY / ".venv/bin/python"), "start.py"], GATEWAY, env,
          lambda: answers(f"{GATEWAY_URL}/healthz"), timeout=1800, show="[start")
    sh(f"du -sh {CACHE}")


def start_voice(keys: dict[str, str], bridge_token: str, relay_url: str) -> None:
    """livekit-server, then the agent, then the bridge, which puts this VM in the relay's pool."""
    livekit = {
        "LIVEKIT_URL": LIVEKIT_WS_URL,
        "LIVEKIT_API_KEY": keys["LIVEKIT_API_KEY"],
        "LIVEKIT_API_SECRET": keys["LIVEKIT_API_SECRET"],
        "AGENT_NAME": AGENT_ENV["AGENT_NAME"],
    }
    start("livekit", [str(LIVEKIT), "--config", str(WORK / "voice-infra/livekit.yaml")], WORK,
          {"LIVEKIT_KEYS": f"{keys['LIVEKIT_API_KEY']}: {keys['LIVEKIT_API_SECRET']}"},
          lambda: answers(LIVEKIT_HTTP_URL), timeout=60)
    agent = {
        **AGENT_ENV, **model_settings(), **livekit,
        "MODELS_BASE_URL": f"{GATEWAY_URL}/v1",
        "MODELS_API_KEY": keys["MODELS_API_KEY"],
        "LIVEKIT_AGENTS_PRELOAD_LOCAL_INFERENCE": "0",
        "HF_HOME": str(AGENT_HF),
        "HF_HUB_OFFLINE": "1",
    }
    start("agent", [str(AGENT / ".venv/bin/python"), "-m", "livekit.agents", "start", "agent/main.py"], AGENT, agent,
          lambda: answers(AGENT_HEALTH_URL), timeout=300)
    bridge = {
        **livekit,
        "RELAY_BRIDGE_URL": relay_url.replace("http", "ws", 1) + "/bridge",  # https -> wss
        "BRIDGE_TOKEN": bridge_token,
        "POOL_SIZE": str(POOL_SIZE),
    }
    start("bridge", [str(BRIDGE / ".venv/bin/python"), "-m", "bridge"], BRIDGE, bridge,
          lambda: idle_bridges(relay_url) == POOL_SIZE, timeout=120)


def resources() -> str:
    """RAM and GPU memory in use. The T4 VM has about 12.7 GB of RAM and 2 vCPUs for all of it."""
    ram = subprocess.run(["free", "-m"], capture_output=True, text=True).stdout.splitlines()[1].split()
    gpu = subprocess.run(
        ["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
        capture_output=True, text=True,
    ).stdout.strip().replace(", ", " of ")
    return f"RAM used {ram[2]} MiB, available {ram[6]} MiB; GPU memory used {gpu} MiB"


def run_e2e(calls: int, keys: dict[str, str], twilio_auth_token: str, relay_url: str, expect_words=EXPECT_WORDS) -> bool:
    """tools/e2e.py: fake Twilio calls from this VM through CloudFront and the relay, back into this VM's bridges."""
    sh(f"cd {TOOLS} && .venv/bin/python -I fetch_speech.py")
    env = {
        **os.environ,
        **{key: keys[key] for key in ("LIVEKIT_API_KEY", "LIVEKIT_API_SECRET", "MODELS_API_KEY")},
        "TWILIO_AUTH_TOKEN": twilio_auth_token,
        "PYTHONUNBUFFERED": "1",
    }
    argv = [
        str(TOOLS / ".venv/bin/python"), "e2e.py", "--relay-url", relay_url, "--livekit-url", LIVEKIT_HTTP_URL,
        "--models-url", GATEWAY_URL, "--calls", str(calls),
    ]
    if expect_words:
        argv += ["--expect-words", *expect_words]
    return stream(argv, cwd=TOOLS, env=env) == 0


def hold(deadline: float) -> None:
    while (left := deadline - time.time()) > 0:
        check_alive()
        say(f"serving; {resources()}; this VM ends itself in {left / 60:.0f} min")
        time.sleep(min(60, left))
    say("TTL reached")


def main(calls: int, bench: str | None) -> bool:
    """Serve until the deadline, or with calls, run the E2E, or the bench, and return whether it passed."""
    deadline = float(os.environ["PVA_DEADLINE"])
    subprocess.Popen(
        [sys.executable, "-c", REAPER.format(deadline=deadline)], start_new_session=True,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    say(f"this VM ends itself in {(deadline - time.time()) / 60:.0f} min")
    if bench is not None:
        timed("provision", provision_bench, Path(os.environ["PVA_CODE"]), os.environ.get("PVA_TORCH", "cu126"))
        return timed("bench", run_bench, shlex.split(bench))
    relay_url = os.environ["PVA_RELAY_URL"]
    uploaded = read_secrets(Path(os.environ["PVA_SECRETS"]))
    keys = make_keys()
    timed("provision", provision, Path(os.environ["PVA_CODE"]), calls > 0)
    timed("model load", start_gateway, keys)
    timed("voice start", start_voice, keys, uploaded["BRIDGE_TOKEN"], relay_url)
    say(f"serving calls to {relay_url}/twiml; {resources()}")
    if not calls:
        hold(deadline)
        return True
    passed = timed("e2e", run_e2e, calls, keys, uploaded["TWILIO_AUTH_TOKEN"], relay_url)
    if not passed:  # the VM and its logs are gone once this exec ends
        for name in ("agent", "bridge"):
            say(f"last lines of {name}.log:\n{log_tail(name, 400)}")
    check_alive()
    say(resources())
    return passed


def teardown() -> None:
    """Stop every process, the bridge first: an unassigned VM runs on for a while, and its bridges would take calls."""
    for process in reversed(processes.values()):
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)


if __name__ == "__main__":
    calls = int(os.environ.get("PVA_E2E_CALLS", "0"))
    bench = os.environ.get("PVA_BENCH")
    passed = False
    try:
        passed = main(calls, bench)
    except BaseException:
        say(traceback.format_exc())
    finally:
        if calls:
            say(f"{E2E_RESULT} {'PASS' if passed else 'FAIL'}")
        if bench is not None:
            say(f"{BENCH_RESULT} {'PASS' if passed else 'FAIL'}")
        say("stopping every process, unassigning this VM")
        try:
            teardown()
        except Exception:
            say(traceback.format_exc())
        from google.colab import runtime

        runtime.unassign()
