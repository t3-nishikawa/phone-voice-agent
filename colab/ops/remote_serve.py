"""Provision the Colab VM and serve the model gateway until the deadline. Runs on the VM.

The holder (ops.py) sends this file with `colab exec -f`, so it runs in the VM's Jupyter kernel,
and Colab keeps the VM while it runs. It repeats colab/voice_models.ipynb without a browser:
unpack colab/gateway, install Ollama and the gateway's dependencies, run start.py, publish it
with ngrok. The secrets come from the env file the holder uploaded; it is deleted once read, and
their values are masked in everything printed. The models download to /content each time,
because mounting Google Drive needs a person at a browser.

The VM ends itself at PVA_DEADLINE (epoch seconds), whether or not anyone is connected: this
exec unassigns the VM as soon as it stops serving for any reason, and a detached process
unassigns it 15 seconds after the deadline in case this exec is stuck.

Env, set by the holder with `colab exec --env`: PVA_DEADLINE, PVA_CODE (the uploaded
`git archive` of colab/gateway), PVA_SECRETS (the uploaded env file), PVA_RESPONSE_HEADER
(`name:value` that ngrok adds to every response, so the holder can tell this VM from an old one).
"""

import importlib
import json
import os
import signal
import subprocess
import sys
import time
import traceback
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DEADLINE = float(os.environ["PVA_DEADLINE"])
CODE = Path(os.environ["PVA_CODE"])
SECRETS = Path(os.environ["PVA_SECRETS"])
RESPONSE_HEADER = os.environ["PVA_RESPONSE_HEADER"]
WORK = Path("/content/pva")
GATEWAY = WORK / "colab" / "gateway"
CACHE = Path("/content/models")
PORT = 8000
# The request google.colab.runtime.unassign() makes; the reaper runs outside the kernel.
REAPER = """
import os, time, urllib.request
time.sleep(max(0, {deadline} + 15 - time.time()))
url = f"http://{{os.environ['TBE_RUNTIME_ADDR']}}/unassign"
urllib.request.urlopen(urllib.request.Request(url, method="POST"), timeout=60)
"""

started = time.monotonic()
masked: list[str] = []
groups: list[int] = []  # process groups to kill before the VM goes: start.py and its Ollama


def say(message: str) -> None:
    for value in masked:
        message = message.replace(value, "***")
    print(f"[remote {time.monotonic() - started:5.0f}s] {message}", flush=True)


def timed(name, fn, *args):
    began = time.monotonic()
    result = fn(*args)
    say(f"[time] {name}: {time.monotonic() - began:.1f}s")
    return result


def sh(command: str) -> None:
    process = subprocess.Popen(
        ["bash", "-c", f"set -euo pipefail\n{command}"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    for line in process.stdout:
        say("  " + line.rstrip())
    if process.wait():
        raise RuntimeError(f"exited {process.returncode}: {command}")


def answers(url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{url}/healthz", timeout=10) as response:
            return json.load(response).get("status") == "ok"
    except (OSError, ValueError):
        return False


def read_secrets() -> dict[str, str]:
    try:
        secrets = dict(line.split("=", 1) for line in SECRETS.read_text().splitlines() if line)
    finally:
        SECRETS.unlink(missing_ok=True)
    masked.extend(secrets[key] for key in ("MODELS_API_KEY", "NGROK_AUTHTOKEN"))
    return secrets


def provision() -> None:
    sh(f"rm -rf {WORK}; mkdir -p {WORK}; tar -xzf {CODE} -C {WORK}; rm {CODE}")
    sh("command -v zstd > /dev/null || (apt-get -qq update && apt-get -qq install -y zstd > /dev/null)")
    sh(f"sh {GATEWAY}/install_ollama.sh /usr/local")
    sh("curl -LsSf https://astral.sh/uv/0.9.21/install.sh | UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh")
    sh(f"cd {GATEWAY} && /usr/local/bin/uv sync --frozen --no-dev --quiet")


def load_models(api_key: str) -> subprocess.Popen:
    """Run start.py, pass on its progress lines, and return once its /healthz answers."""
    log = WORK / "gateway.log"
    env = {**os.environ, "MODELS_API_KEY": api_key, "MODEL_CACHE_DIR": str(CACHE), "PORT": str(PORT)}
    gateway = subprocess.Popen(
        [str(GATEWAY / ".venv/bin/python"), "start.py"], cwd=GATEWAY, env=env,
        stdout=log.open("w"), stderr=subprocess.STDOUT, start_new_session=True,
    )
    groups.append(gateway.pid)
    shown = 0
    while True:
        lines = log.read_text(errors="replace").splitlines()
        for line in lines[shown:]:
            if line.startswith("[start"):
                say("  " + line)
        shown = len(lines)
        if answers(f"http://127.0.0.1:{PORT}"):
            break
        if gateway.poll() is not None:
            raise RuntimeError(f"start.py exited {gateway.returncode}:\n" + "\n".join(lines[-40:]))
        time.sleep(3)
    sh(f"du -sh {CACHE}")
    return gateway


def publish(authtoken: str, domain: str):
    """Forward PORT through ngrok, tagging each response with this VM's endpoint.

    It waits while the domain is still online: a VM stopped a minute ago keeps serving it for a
    while. forward() runs in a thread because on the kernel's running event loop it returns a Task.
    """
    sh(f"{sys.executable} -m pip install -q ngrok==1.8.0")
    importlib.invalidate_caches()
    import ngrok

    give_up = time.monotonic() + 300
    while True:
        try:
            with ThreadPoolExecutor(1) as pool:
                listener = pool.submit(
                    ngrok.forward, PORT, authtoken=authtoken, domain=domain, response_header_add=RESPONSE_HEADER
                ).result()
            break
        except ValueError as error:
            if "ERR_NGROK_334" not in str(error) or time.monotonic() > give_up:
                raise
            say(f"{domain} is still online from an earlier VM; retrying")
            time.sleep(10)
    for _ in range(10):
        if answers(listener.url()):
            return listener
        time.sleep(3)
    raise RuntimeError(f"{listener.url()}/healthz does not answer through ngrok")


def hold(gateway: subprocess.Popen) -> None:
    while (left := DEADLINE - time.time()) > 0:
        if gateway.poll() is not None:
            raise RuntimeError(f"start.py exited {gateway.returncode} while serving")
        say(f"serving; this VM ends itself in {left / 60:.0f} min")
        time.sleep(min(60, left))
    say("TTL reached")


def main() -> None:
    subprocess.Popen(
        [sys.executable, "-c", REAPER.format(deadline=DEADLINE)], start_new_session=True,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    say(f"this VM ends itself in {(DEADLINE - time.time()) / 60:.0f} min")
    secrets = read_secrets()
    timed("provision", provision)
    gateway = timed("model load", load_models, secrets["MODELS_API_KEY"])
    listener = timed("publish", publish, secrets["NGROK_AUTHTOKEN"], secrets["NGROK_DOMAIN"])
    say(f"serving at {listener.url()}/v1")
    hold(gateway)


def teardown() -> None:
    """Free the ngrok domain and stop the gateway: an unassigned VM keeps running for a while."""
    if "ngrok" in sys.modules:
        with ThreadPoolExecutor(1) as pool:
            pool.submit(sys.modules["ngrok"].disconnect).result()
    for group in groups:
        os.killpg(group, signal.SIGKILL)


try:
    main()
except BaseException:
    say(traceback.format_exc())
finally:
    say("closing ngrok, stopping the gateway, unassigning this VM")
    try:
        teardown()
    except Exception:
        say(traceback.format_exc())
    from google.colab import runtime

    runtime.unassign()
