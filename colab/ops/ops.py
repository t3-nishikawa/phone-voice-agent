"""Run the Colab T4 gateway without a browser: up, down, status, and an E2E that always cleans up.

    uv run python ops.py up [--ttl-minutes 120]   # prints MODELS_BASE_URL=... once serving
    uv run python ops.py status
    uv run python ops.py down
    uv run python ops.py e2e [--calls 5]          # up, compose + tools/e2e.py, then always down
    uv run python ops.py check-log                # no secret may appear in `colab log`

`up` starts the holder, a background process that owns the VM. It runs `colab new`, uploads
colab/gateway and an env file with the secrets, and keeps one `colab exec` of remote_serve.py
running. That exec provisions the VM and serves, and Colab keeps a VM while its kernel runs.
When the exec ends, the holder runs `colab stop`. The VM also ends itself at the TTL, so a
crash of this machine cannot keep it running past that.

The state comes from `colab sessions`, the public /healthz, and whether a holder holds its lock
(lifecycle.py). The secrets come from ~/.config/phone-voice-agent/secrets.env and never appear
in a command line, in code sent to the VM, or in output.
"""

import argparse
import contextlib
import ctypes
import fcntl
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from lifecycle import (
    SESSION,
    HolderPhase,
    HolderRecord,
    Secrets,
    Snapshot,
    State,
    UnexpectedOutput,
    derive_state,
    parse_balance,
    parse_secrets,
    parse_sessions,
)

OPS = Path(__file__).resolve().parent
REPO = OPS.parents[1]
SECRETS_FILE = Path.home() / ".config/phone-voice-agent/secrets.env"
STATE_DIR = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "phone-voice-agent/colab-ops"
LOCK = STATE_DIR / "holder.lock"
RECORD = STATE_DIR / "holder.json"
LOG = STATE_DIR / "holder.log"
COLAB = shutil.which("colab") or str(Path.home() / ".local/bin/colab")
COMPOSE = ["docker", "compose", "-f", "compose.local.yml", "-f", "compose.models.yml"]
REMOTE_CODE = "/content/pva_code.tar.gz"
REMOTE_SECRETS = "/content/pva_secrets.env"
GPU = "T4"
ENDPOINT_HEADER = "X-Colab-Endpoint"
POLL_S = 5
GRACE_S = 120  # past the deadline, the holder kills its exec and stops the VM itself
PR_SET_PDEATHSIG = 1
# tools/e2e.py takes the API key only as a flag. Hand it over inside the process instead.
E2E = (
    "import os, runpy, sys; "
    "sys.argv = ['e2e.py', *sys.argv[1:], '--models-api-key', os.environ['MODELS_API_KEY']]; "
    "runpy.run_path('e2e.py', run_name='__main__')"
)


class ColabError(Exception):
    """A `colab` command failed or timed out."""


def info(message: str) -> None:
    print(f"[ops {time.strftime('%H:%M:%S')}] {message}", file=sys.stderr, flush=True)


def log(message: str) -> None:
    print(f"[holder {time.strftime('%H:%M:%S')}] {message}", flush=True)


def colab(*args: str, timeout: float = 120) -> str:
    try:
        result = subprocess.run(
            [COLAB, *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout
        )
    except subprocess.TimeoutExpired as error:
        raise ColabError(f"`colab {args[0]}` did not finish in {timeout:.0f}s") from error
    if result.returncode:
        output = (result.stdout + result.stderr).strip()[-1500:]
        raise ColabError(f"`colab {' '.join(args)}` exited {result.returncode}: {output}")
    return result.stdout


def timed(name: str, fn, *args, **kwargs):
    began = time.monotonic()
    result = fn(*args, **kwargs)
    log(f"[time] {name}: {time.monotonic() - began:.1f}s")
    return result


def load_secrets() -> Secrets:
    return parse_secrets(SECRETS_FILE.read_text())


def gateway_answers(url: str, endpoint: str) -> bool:
    """Whether the gateway on the VM `endpoint` answers at url. ngrok tags its responses with the endpoint.

    The tag matters: after `colab stop` or an unassign, the old VM keeps running and serving the
    same domain for a minute or two.
    """
    try:
        with urllib.request.urlopen(f"{url}/healthz", timeout=10) as response:
            ok = json.load(response).get("status") == "ok"
            return ok and response.headers.get(ENDPOINT_HEADER) == endpoint
    except (OSError, ValueError):
        return False


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def read_holder() -> HolderRecord | None:
    """The live holder's record, or None when no process holds the lock. A record left behind is stale."""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with LOCK.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            pass
        else:
            return None
    for _ in range(50):
        # A holder that has just taken the lock may not have written its record yet.
        with contextlib.suppress(FileNotFoundError):
            record = HolderRecord.from_json(RECORD.read_text())
            if pid_alive(record.pid):
                return record
        time.sleep(0.1)
    raise RuntimeError(f"a process holds {LOCK}, but {RECORD} names no live process")


def write_record(record: HolderRecord) -> None:
    partial = RECORD.with_suffix(".partial")
    partial.write_text(record.to_json())
    partial.replace(RECORD)


def list_sessions():
    return parse_sessions(colab("sessions", timeout=90))


def probe(secrets: Secrets) -> Snapshot:
    sessions = list_sessions()
    ours = next((s for s in sessions if s.name == SESSION), None)
    holder = read_holder()
    healthy = ours is not None and gateway_answers(secrets.public_url, ours.endpoint)
    state = derive_state(ours is not None, healthy, holder.phase if holder else None)
    return Snapshot(state, ours, holder, tuple(s for s in sessions if s.name != SESSION))


def describe(snap: Snapshot, secrets: Secrets) -> str:
    lines = [f"state: {snap.state}"]
    if snap.session:
        lines.append(f"session: {snap.session.name} {snap.session.endpoint} ({snap.session.hardware})")
    if snap.holder:
        left = (snap.holder.deadline - time.time()) / 60
        lines.append(f"holder: pid {snap.holder.pid}, {snap.holder.phase}; the VM ends itself in {left:.0f} min")
    if snap.state is State.SERVING:
        lines.append(f"MODELS_BASE_URL={secrets.models_base_url}")
    lines += [f"not managed here: [{s.name}] {s.endpoint} ({s.hardware})" for s in snap.others]
    return "\n".join(lines)


def stop_session() -> None:
    try:
        listed = any(s.name == SESSION for s in list_sessions())
    except (ColabError, UnexpectedOutput) as error:
        log(f"cannot list the sessions, stopping anyway: {error}")
        listed = True
    if listed:
        timed("stop", colab, "stop", "-s", SESSION, timeout=300)


def upload(secrets: Secrets) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        code = Path(tmp) / "code.tar.gz"
        subprocess.run(
            ["git", "archive", "--format=tar.gz", "-o", str(code), "HEAD", "colab/gateway"], cwd=REPO, check=True
        )
        colab("upload", "-s", SESSION, str(code), REMOTE_CODE, timeout=600)
        env_file = Path(tmp) / "secrets.env"
        env_file.touch(mode=0o600)
        env_file.write_text(secrets.remote_env_file())
        colab("upload", "-s", SESSION, str(env_file), REMOTE_SECRETS)


def die_with_parent() -> None:
    ctypes.CDLL(None).prctl(PR_SET_PDEATHSIG, signal.SIGKILL)


def exec_remote(deadline: float, endpoint: str) -> subprocess.Popen:
    """The `colab exec` of remote_serve.py. It dies with the holder, even on SIGKILL."""
    return subprocess.Popen(
        [
            COLAB, "exec", "-s", SESSION, "-f", str(OPS / "remote_serve.py"), "--timeout", "0",
            "--env", f"PVA_DEADLINE={deadline}", "--env", f"PVA_CODE={REMOTE_CODE}",
            "--env", f"PVA_SECRETS={REMOTE_SECRETS}", "--env", f"PVA_RESPONSE_HEADER={ENDPOINT_HEADER}:{endpoint}",
        ],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        preexec_fn=die_with_parent,
    )


def exit_on_signal(signum, _frame) -> None:
    raise SystemExit(128 + signum)


def take_lock(lock) -> bool:
    """Take the holder lock. A probe holds it shared for a moment, another holder for minutes."""
    for _ in range(30):
        with contextlib.suppress(BlockingIOError):
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        time.sleep(0.1)
    return False


def holder(secrets: Secrets, ttl_s: float) -> int:
    lock = LOCK.open("a")
    if not take_lock(lock):
        log("another holder is running")
        return 1
    for signum in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, exit_on_signal)
    deadline = time.time() + ttl_s

    def enter(phase: HolderPhase) -> None:
        write_record(HolderRecord(os.getpid(), phase, deadline))
        log(f"phase: {phase}")

    child = None
    try:
        enter(HolderPhase.CREATING)
        timed("create", colab, "new", "-s", SESSION, "--gpu", GPU, timeout=600)
        endpoint = next(s.endpoint for s in list_sessions() if s.name == SESSION)
        timed("upload", upload, secrets)
        enter(HolderPhase.HOLDING)
        child = exec_remote(deadline, endpoint)
        watchdog = threading.Timer(deadline + GRACE_S - time.time(), child.kill)
        watchdog.daemon = True
        watchdog.start()
        for line in child.stdout:
            print(line, end="", flush=True)
        log(f"colab exec exited {child.wait()}")
        if time.time() < deadline and gateway_answers(secrets.public_url, endpoint):
            log("the exec client is gone but the gateway still answers; watching /healthz until it stops")
            while time.time() < deadline + GRACE_S and gateway_answers(secrets.public_url, endpoint):
                time.sleep(30)
    finally:
        for signum in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            signal.signal(signum, signal.SIG_IGN)
        enter(HolderPhase.STOPPING)
        if child is not None and child.poll() is None:
            child.kill()
        stop_session()
        RECORD.unlink(missing_ok=True)
        log("done")
    return 0


def spawn_holder(ttl_s: float) -> subprocess.Popen:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with LOG.open("w") as out:
        return subprocess.Popen(
            [sys.executable, str(OPS / "ops.py"), "holder", "--ttl-s", str(ttl_s)],
            cwd=OPS, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, start_new_session=True,
        )


def up(secrets: Secrets, ttl_s: float) -> int:
    spawned = None
    relayed = 0
    last = None
    failures = 0
    while True:
        try:
            snap = probe(secrets)
            failures = 0
        except (ColabError, UnexpectedOutput) as error:
            failures += 1
            if failures == 5:
                raise
            info(f"probe failed, retrying: {error}")
            time.sleep(POLL_S)
            continue
        if spawned is not None:
            with LOG.open("rb") as out:
                out.seek(relayed)
                chunk = out.read()
            relayed += len(chunk)
            sys.stderr.write(chunk.decode(errors="replace"))
        if snap.state not in (last, State.SERVING):
            info(f"state: {snap.state}")
        last = snap.state
        match snap.state:
            case State.SERVING:
                info(describe(snap, secrets))
                print(f"MODELS_BASE_URL={secrets.models_base_url}", flush=True)
                return 0
            case State.STRANDED:
                info("the VM is listed, but nothing serves or holds it; stopping it first")
                stop_session()
                continue
            case State.ABSENT if spawned is None:
                info(f"starting the holder; the VM ends itself in {ttl_s / 60:.0f} min; log: {LOG}")
                spawned = spawn_holder(ttl_s)
            case _ if spawned is not None and spawned.poll() is not None and snap.holder is None:
                info(f"the holder exited ({spawned.returncode}) without serving; see {LOG}")
                return 1
        time.sleep(POLL_S)


def wait_for(condition, timeout: float, what: str) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise TimeoutError(f"gave up waiting {timeout:.0f}s for {what}")
        time.sleep(2)


def down(secrets: Secrets) -> int:
    snap = probe(secrets)
    if snap.state is State.ABSENT:
        info("state: absent; nothing to stop")
        return 0
    info(f"state: {snap.state}; stopping")
    if snap.holder:
        with contextlib.suppress(ProcessLookupError):
            os.kill(snap.holder.pid, signal.SIGTERM)
        wait_for(lambda: read_holder() is None, 400, "the holder to exit")
    stop_session()
    wait_for(lambda: all(s.name != SESSION for s in list_sessions()), 120, f"{SESSION} to leave `colab sessions`")
    info("state: absent")
    return 0


def check_log(secrets: Secrets) -> int:
    """Search `colab log` of the session, and the holder's log, for the secret values."""
    with tempfile.TemporaryDirectory() as tmp:
        exported = Path(tmp) / "log.jsonl"
        colab("log", "-s", SESSION, "-o", str(exported))
        sources = {"colab log": exported.read_text(), "holder log": LOG.read_text() if LOG.exists() else ""}
    leaks = 0
    for name, text in sources.items():
        found = sum(value in text for value in secrets.values)
        leaks += found
        print(f"{name}: {len(text.splitlines())} lines, {found} of {len(secrets.values)} secret values found")
    return 1 if leaks else 0


@contextlib.contextmanager
def stopwatch(times: dict[str, float], name: str):
    began = time.monotonic()
    try:
        yield
    finally:
        times[name] = time.monotonic() - began
        info(f"[time] {name}: {times[name]:.1f}s")


def e2e(secrets: Secrets, args: argparse.Namespace) -> int:
    for signum in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, exit_on_signal)
    env = {k: v for k, v in os.environ.items() if k != "COMPOSE_PROFILES"}
    env |= {"MODELS_BASE_URL": secrets.models_base_url, "MODELS_API_KEY": secrets.models_api_key}
    before = parse_balance(colab("usage"))
    times: dict[str, float] = {}
    result = 1
    try:
        with stopwatch(times, "up"):
            if up(secrets, args.ttl_minutes * 60):
                return 1
        with stopwatch(times, "compose up"):
            subprocess.run([*COMPOSE, "up", "-d", "--build", "--wait"], cwd=REPO, env=env, check=True)
        with stopwatch(times, "e2e"):
            result = subprocess.run(
                [
                    "uv", "run", "python", "-c", E2E, "--models-url", secrets.public_url,
                    "--calls", str(args.calls), "--expect-words", *args.expect_words,
                ],
                cwd=REPO / "tools", env=env,
            ).returncode
        leaked = check_log(secrets)
        result = result or leaked
    finally:
        for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(signum, signal.SIG_IGN)
        info("cleaning up: compose down, then down. Ctrl-C is ignored until the VM is gone")
        with stopwatch(times, "compose down"):
            subprocess.run([*COMPOSE, "down"], cwd=REPO, env=env)
        try:
            with stopwatch(times, "down"):
                down(secrets)
        finally:
            usage = colab("usage")
            print(usage.strip())
            print(f"compute units spent: {before - parse_balance(usage):.2f}")
            holder_log = LOG.read_text().splitlines() if LOG.exists() else []
            phases = [line.strip() for line in holder_log if "[time]" in line]
            print("\n".join(["wall time per phase:", *phases, *(f"[time] {k}: {v:.1f}s" for k, v in times.items())]))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    up_parser = commands.add_parser("up", help="start the VM and serve; prints MODELS_BASE_URL")
    e2e_parser = commands.add_parser("e2e", help="up, compose up, tools/e2e.py, compose down, down")
    for p in (up_parser, e2e_parser):
        p.add_argument("--ttl-minutes", type=float, default=120, help="the VM ends itself this long after up")
    e2e_parser.add_argument("--calls", type=int, default=5)
    e2e_parser.add_argument("--expect-words", nargs="+", default=["大男"], metavar="WORD")
    commands.add_parser("down", help="stop the VM; a no-op when it is absent")
    commands.add_parser("status", help="print the state")
    commands.add_parser("check-log", help="fail if a secret value appears in `colab log`")
    holder_parser = commands.add_parser("holder")  # started by up
    holder_parser.add_argument("--ttl-s", type=float, required=True)
    args = parser.parse_args()

    secrets = load_secrets()
    match args.command:
        case "up":
            sys.exit(up(secrets, args.ttl_minutes * 60))
        case "down":
            sys.exit(down(secrets))
        case "status":
            print(describe(probe(secrets), secrets))
        case "e2e":
            try:
                sys.exit(e2e(secrets, args))
            except KeyboardInterrupt:
                sys.exit(130)
        case "check-log":
            sys.exit(check_log(secrets))
        case "holder":
            sys.exit(holder(secrets, args.ttl_s))


if __name__ == "__main__":
    main()
