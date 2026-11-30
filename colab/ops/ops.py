"""Run the voice stack on a Colab T4 without a browser: up, down, status, and an E2E that always cleans up.

    uv run python ops.py up [--ttl-minutes 120] [--gpu G4]  # prints PUBLIC_URL=... once the VM takes calls
    uv run python ops.py status
    uv run python ops.py down
    uv run python ops.py e2e [--calls 5]          # a VM that runs tools/e2e.py on itself, then always down
    uv run python ops.py check-log                # no secret may appear in `colab log`
    uv run python ops.py bench --gpu G4 --out g4.jsonl [-- bench.py args]  # colab/bench on a VM, then always stop

AWS runs only the relay behind CloudFront (`infra/ops/stack.sh up`). The VM runs the rest over
127.0.0.1: the model gateway, livekit-server, the agent and the bridge, whose idle pool connects
out to wss://<CloudFront>/bridge. The relay's URL is the `public_url` output in the Terraform
state, infra/terraform/terraform.tfstate.

`up` starts the holder, a background process that owns the VM. It runs `colab new`, uploads
the code and an env file with the secrets, and keeps one `colab exec` of remote_serve.py
running. That exec provisions the VM and serves, and Colab keeps a VM while its kernel runs.
When the exec ends, the holder runs `colab stop`. The VM also ends itself at the TTL, so a
crash of this machine cannot keep it running past that. `e2e` runs the holder in E2E mode: once
serving, its exec runs tools/e2e.py on the VM, prints the result, and ends.

`bench` needs neither AWS nor the secrets: a VM of its own (BENCH_SESSION) runs
colab/bench/bench.py, the records come back in the exec's output, and the VM is stopped
whatever happens; it ends itself at the TTL too.

Other models than the milestone 2 picks: set any of STT_MODEL, LLM_MODEL, TTS_REPO, TTS_MODEL
and TTS_VOICE in the environment of `up` or `e2e`; the VM's gateway and agent get them.

The state comes from `colab sessions`, the relay's public /healthz, and whether a holder holds
its lock (lifecycle.py). The secrets come from ~/.config/phone-voice-agent/secrets.env and never
appear in a command line, in code sent to the VM, or in output.
"""

import argparse
import contextlib
import ctypes
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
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
    parse_rate,
    parse_secrets,
    parse_sessions,
)
from remote_serve import BENCH_RESULT, E2E_RESULT, FINGERPRINTS, MODEL_ENV, idle_bridges

OPS = Path(__file__).resolve().parent
REPO = OPS.parents[1]
TFSTATE = REPO / "infra/terraform/terraform.tfstate"
SECRETS_FILE = Path.home() / ".config/phone-voice-agent/secrets.env"
STATE_DIR = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "phone-voice-agent/colab-ops"
LOCK = STATE_DIR / "holder.lock"
RECORD = STATE_DIR / "holder.json"
LOG = STATE_DIR / "holder.log"
COLAB = shutil.which("colab") or str(Path.home() / ".local/bin/colab")
ARCHIVE = ("colab/gateway", "voice-infra/agent", "voice-infra/bridge", "voice-infra/livekit.yaml", "tools")
REMOTE_CODE = "/content/pva_code.tar.gz"
REMOTE_SECRETS = "/content/pva_secrets.env"
GPU = "T4"
BENCH_SESSION = "pva-bench"
BENCH_ARCHIVE = ("colab/gateway", "colab/bench", "tools/fetch_speech.py")
# The torch group of the gateway and the bench, by GPU: Blackwell (the G4) needs CUDA 12.8 or later.
TORCH_GROUP = {"G4": "cu130"}
BENCH_RECORD = re.compile(r"BENCH (\{.*\})$")
POLL_S = 5
GRACE_S = 120  # past the deadline, the holder kills its exec and stops the VM itself
PR_SET_PDEATHSIG = 1
# remote_serve.make_keys makes secrets.token_urlsafe(32): 43 characters of this alphabet.
TOKEN_RUN = re.compile(r"[A-Za-z0-9_-]{43,}")
FINGERPRINT_LINE = re.compile(re.escape(FINGERPRINTS) + r"((?: [0-9a-f]{64})+)")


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


def load_secrets(e2e: bool = False) -> Secrets:
    return parse_secrets(SECRETS_FILE.read_text(), e2e)


def relay_url() -> str:
    """The relay's public URL: the `public_url` output that infra/ keeps in the Terraform state."""
    try:
        return json.loads(TFSTATE.read_text())["outputs"]["public_url"]["value"]
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(f"no public_url output in {TFSTATE} ({error!r}); create the AWS stack with infra/ first")


def relay_answers(relay: str) -> bool:
    if idle_bridges(relay) is not None:
        return True
    info(
        f"the relay does not answer {relay}/healthz (with AWS stopped, CloudFront answers 403); "
        "start it with `infra/ops/stack.sh up` first"
    )
    return False


def bridges_up(relay: str) -> bool:
    # shortcut: the relay counts every bridge, so this cannot tell this VM's from another VM's;
    # fine while ops runs one VM at a time. Upgrade if two VMs ever share the relay.
    return (idle_bridges(relay) or 0) > 0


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


def probe(relay: str) -> Snapshot:
    sessions = list_sessions()
    ours = next((s for s in sessions if s.name == SESSION), None)
    holder = read_holder()
    state = derive_state(ours is not None, ours is not None and bridges_up(relay), holder.phase if holder else None)
    return Snapshot(state, ours, holder, tuple(s for s in sessions if s.name != SESSION))


def describe(snap: Snapshot, relay: str) -> str:
    lines = [f"state: {snap.state}"]
    if snap.session:
        lines.append(f"session: {snap.session.name} {snap.session.endpoint} ({snap.session.hardware})")
    if snap.holder:
        left = (snap.holder.deadline - time.time()) / 60
        lines.append(f"holder: pid {snap.holder.pid}, {snap.holder.phase}; the VM ends itself in {left:.0f} min")
    if snap.state is State.SERVING:
        lines.append(f"taking calls at {relay}/twiml")
    lines += [f"not managed here: [{s.name}] {s.endpoint} ({s.hardware})" for s in snap.others]
    return "\n".join(lines)


def stop_session(session: str = SESSION) -> None:
    try:
        listed = any(s.name == session for s in list_sessions())
    except (ColabError, UnexpectedOutput) as error:
        log(f"cannot list the sessions, stopping anyway: {error}")
        listed = True
    if listed:
        timed("stop", colab, "stop", "-s", session, timeout=300)


def upload_code(session: str, paths: tuple[str, ...]) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        code = Path(tmp) / "code.tar.gz"
        subprocess.run(["git", "archive", "--format=tar.gz", "-o", str(code), "HEAD", *paths], cwd=REPO, check=True)
        colab("upload", "-s", session, str(code), REMOTE_CODE, timeout=600)


def upload(secrets: Secrets, e2e: bool) -> None:
    upload_code(SESSION, ARCHIVE)
    with tempfile.TemporaryDirectory() as tmp:
        env_file = Path(tmp) / "secrets.env"
        env_file.touch(mode=0o600)
        env_file.write_text(secrets.remote_env_file(e2e))
        colab("upload", "-s", SESSION, str(env_file), REMOTE_SECRETS)


def die_with_parent() -> None:
    ctypes.CDLL(None).prctl(PR_SET_PDEATHSIG, signal.SIGKILL)


def exec_remote(deadline: float, relay: str, e2e_calls: int, gpu: str) -> subprocess.Popen:
    """The `colab exec` of remote_serve.py. It dies with the holder, even on SIGKILL."""
    env = {
        "PVA_DEADLINE": deadline, "PVA_CODE": REMOTE_CODE, "PVA_SECRETS": REMOTE_SECRETS, "PVA_RELAY_URL": relay,
        "PVA_TORCH": TORCH_GROUP.get(gpu, "cu126"),
        **{key: os.environ[key] for key in MODEL_ENV if os.environ.get(key)},
    }
    if e2e_calls:
        env["PVA_E2E_CALLS"] = e2e_calls
    return subprocess.Popen(
        [
            COLAB, "exec", "-s", SESSION, "-f", str(OPS / "remote_serve.py"), "--timeout", "0",
            *(arg for key, value in env.items() for arg in ("--env", f"{key}={value}")),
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


def holder(secrets: Secrets, relay: str, ttl_s: float, e2e_calls: int, gpu: str = GPU) -> int:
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
        timed("create", colab, "new", "-s", SESSION, "--gpu", gpu, timeout=600)
        timed("upload", upload, secrets, e2e_calls > 0)
        enter(HolderPhase.HOLDING)
        child = exec_remote(deadline, relay, e2e_calls, gpu)
        watchdog = threading.Timer(deadline + GRACE_S - time.time(), child.kill)
        watchdog.daemon = True
        watchdog.start()
        for line in child.stdout:
            print(line, end="", flush=True)
        log(f"colab exec exited {child.wait()}")
        if time.time() < deadline and bridges_up(relay):
            log("the exec client is gone but the relay still has bridges; watching its /healthz until they go")
            while time.time() < deadline + GRACE_S and bridges_up(relay):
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


def spawn_holder(ttl_s: float, e2e_calls: int = 0, gpu: str = GPU) -> subprocess.Popen:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with LOG.open("w") as out:
        return subprocess.Popen(
            [
                sys.executable, str(OPS / "ops.py"), "holder", "--ttl-s", str(ttl_s), "--e2e-calls", str(e2e_calls),
                "--gpu", gpu,
            ],
            cwd=OPS, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, start_new_session=True,
        )


def pass_on_log(offset: int) -> int:
    """Copy the holder's log from offset up to its last full line to stderr; return where that ends."""
    with LOG.open("rb") as out:
        out.seek(offset)
        chunk = out.read()
    chunk = chunk[: chunk.rfind(b"\n") + 1]
    sys.stderr.write(chunk.decode(errors="replace"))
    return offset + len(chunk)


def up(relay: str, ttl_s: float, gpu: str = GPU) -> int:
    if not relay_answers(relay):
        return 1
    spawned = None
    relayed = 0
    last = None
    failures = 0
    while True:
        try:
            snap = probe(relay)
            failures = 0
        except (ColabError, UnexpectedOutput) as error:
            failures += 1
            if failures == 5:
                raise
            info(f"probe failed, retrying: {error}")
            time.sleep(POLL_S)
            continue
        if spawned is not None:
            relayed = pass_on_log(relayed)
        if snap.state not in (last, State.SERVING):
            info(f"state: {snap.state}")
        last = snap.state
        match snap.state:
            case State.SERVING:
                info(describe(snap, relay))
                print(f"PUBLIC_URL={relay}", flush=True)
                return 0
            case State.STRANDED:
                info("the VM is listed, but nothing serves or holds it; stopping it first")
                stop_session()
                continue
            case State.ABSENT if spawned is None:
                info(f"starting the holder; the VM ends itself in {ttl_s / 60:.0f} min; log: {LOG}")
                spawned = spawn_holder(ttl_s, gpu=gpu)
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


def down(relay: str) -> int:
    snap = probe(relay)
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
    # A stopped VM runs on for a minute or two; until its bridges go, the next `up` would take them for its own.
    wait_for(lambda: not bridges_up(relay), 300, "the relay to drop the stopped VM's bridges")
    info("state: absent")
    return 0


def count_leaks(text: str, values: tuple[str, ...], fingerprints: set[str]) -> int:
    """How many of values, and of the VM-made secrets behind fingerprints (sha256), appear in text."""
    windows = {run[i : i + 43] for run in TOKEN_RUN.findall(text) for i in range(len(run) - 42)}
    seen = {hashlib.sha256(window.encode()).hexdigest() for window in windows}
    return sum(value in text for value in values) + len(fingerprints & seen)


def check_log(secrets: Secrets) -> int:
    """Search `colab log` of the session, and the holder's log, for the secret values.

    The VM's own secrets are known here only by the fingerprints remote_serve printed of them.
    """
    with tempfile.TemporaryDirectory() as tmp:
        exported = Path(tmp) / "log.jsonl"
        colab("log", "-s", SESSION, "-o", str(exported))
        sources = {"colab log": exported.read_text(), "holder log": LOG.read_text() if LOG.exists() else ""}
    fingerprints = {d for text in sources.values() for line in FINGERPRINT_LINE.findall(text) for d in line.split()}
    total = len(secrets.values) + len(fingerprints)
    leaks = 0
    for name, text in sources.items():
        found = count_leaks(text, secrets.values, fingerprints)
        leaks += found
        print(f"{name}: {len(text.splitlines())} lines, {found} of {total} secret values found")
    return 1 if leaks else 0


def e2e_verdict(text: str) -> bool | None:
    """PASS (True) or FAIL from remote_serve's E2E_RESULT line, or None when the exec ended without one."""
    results = re.findall(re.escape(E2E_RESULT) + r" (PASS|FAIL)", text)
    return results[-1] == "PASS" if results else None


@contextlib.contextmanager
def stopwatch(times: dict[str, float], name: str):
    began = time.monotonic()
    try:
        yield
    finally:
        times[name] = time.monotonic() - began
        info(f"[time] {name}: {times[name]:.1f}s")


def e2e(secrets: Secrets, relay: str, args: argparse.Namespace) -> int:
    """A VM in E2E mode: it serves, runs tools/e2e.py against itself through the relay, and ends."""
    for signum in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, exit_on_signal)
    if not relay_answers(relay):
        return 1
    snap = probe(relay)
    if snap.state is State.STRANDED:
        info("the VM is listed, but nothing serves or holds it; stopping it first")
        stop_session()
    elif snap.state is not State.ABSENT:
        info(f"state: {snap.state}; the E2E runs on a VM of its own, so run `ops.py down` first")
        return 1
    before = parse_balance(colab("usage"))
    times: dict[str, float] = {}
    verdict, leaked, left = None, 1, []
    try:
        with stopwatch(times, "up + e2e on the VM"):
            info(f"starting the holder for {args.calls} calls; the VM ends itself in {args.ttl_minutes:.0f} min; log: {LOG}")
            spawned = spawn_holder(args.ttl_minutes * 60, args.calls, args.gpu)
            relayed = 0
            while spawned.poll() is None:
                time.sleep(POLL_S)
                relayed = pass_on_log(relayed)
            pass_on_log(relayed)
        verdict = e2e_verdict(LOG.read_text())
        leaked = check_log(secrets)
    finally:
        for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(signum, signal.SIG_IGN)
        info("cleaning up: down, then `colab sessions`. Ctrl-C is ignored until the VM is gone")
        try:
            with stopwatch(times, "down"):
                down(relay)
            left = list_sessions()
        finally:
            usage = colab("usage")
            print(usage.strip())
            print(f"compute units spent: {before - parse_balance(usage):.2f}")
            holder_log = LOG.read_text().splitlines() if LOG.exists() else []
            phases = [line.strip() for line in holder_log if "[time]" in line]
            print("\n".join(["wall time per phase:", *phases, *(f"[time] {k}: {v:.1f}s" for k, v in times.items())]))
    print(f"remote E2E: {'no result line, see the holder log' if verdict is None else 'PASS' if verdict else 'FAIL'}")
    print(f"colab sessions after down: {', '.join(f'[{s.name}] {s.endpoint}' for s in left) or 'none'}")
    passed = verdict is True and not leaked and not left
    print(f"E2E {'PASS' if passed else 'FAIL'}")
    return 0 if passed else 1


def bench_verdict(text: str) -> bool | None:
    """PASS (True) or FAIL from remote_serve's BENCH_RESULT line, or None when the exec ended without one."""
    results = re.findall(re.escape(BENCH_RESULT) + r" (PASS|FAIL)", text)
    return results[-1] == "PASS" if results else None


def bench(args: argparse.Namespace) -> int:
    """A VM that runs colab/bench/bench.py on its GPU; its records go to args.out. The VM is always stopped."""
    for signum in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, exit_on_signal)
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    lock = (STATE_DIR / "bench.lock").open("a")
    if not take_lock(lock):
        info("another bench is running")
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    log_path = args.out.with_suffix(".log")
    before = parse_balance(colab("usage"))
    deadline = time.time() + args.ttl_minutes * 60
    env = {
        "PVA_DEADLINE": deadline, "PVA_CODE": REMOTE_CODE, "PVA_TORCH": TORCH_GROUP.get(args.gpu, "cu126"),
        "PVA_BENCH": " ".join(arg for arg in args.bench_args if arg != "--") or "--sections llm,stt,tts",
    }
    child, records, verdict, left = None, 0, None, []
    try:
        info(f"{BENCH_SESSION} on a {args.gpu}; the VM ends itself in {args.ttl_minutes:.0f} min; output: {log_path}")
        began = time.time()
        timed("create", colab, "new", "-s", BENCH_SESSION, "--gpu", args.gpu, timeout=900)
        rate = parse_rate(colab("usage"))
        log(f"the VM costs {rate:.2f} compute units per hour")
        if args.max_cu and rate > 0 and began + args.max_cu / rate * 3600 < deadline:
            deadline = began + args.max_cu / rate * 3600
            env["PVA_DEADLINE"] = deadline
            log(f"--max-cu {args.max_cu}: the VM ends itself in {(deadline - time.time()) / 60:.0f} min")
        timed("upload", upload_code, BENCH_SESSION, BENCH_ARCHIVE)
        child = subprocess.Popen(
            [
                COLAB, "exec", "-s", BENCH_SESSION, "-f", str(OPS / "remote_serve.py"), "--timeout", "0",
                *(arg for key, value in env.items() for arg in ("--env", f"{key}={value}")),
            ],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            preexec_fn=die_with_parent,
        )
        watchdog = threading.Timer(deadline + GRACE_S - time.time(), child.kill)
        watchdog.daemon = True
        watchdog.start()
        with log_path.open("w", buffering=1) as output, args.out.open("a") as out:
            for line in child.stdout:
                output.write(line)
                if match := BENCH_RECORD.search(line.rstrip()):
                    out.write(match[1] + "\n")
                    out.flush()
                    records += 1
                else:
                    sys.stderr.write(line)
        log(f"colab exec exited {child.wait()}")
        verdict = bench_verdict(log_path.read_text())
    finally:
        for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(signum, signal.SIG_IGN)
        info("cleaning up: stop, then `colab sessions`. Ctrl-C is ignored until the VM is gone")
        try:
            if child is not None and child.poll() is None:
                child.kill()
            stop_session(BENCH_SESSION)
            wait_for(lambda: all(s.name != BENCH_SESSION for s in list_sessions()), 120, f"{BENCH_SESSION} to go")
            left = list_sessions()
        finally:
            usage = colab("usage")
            print(usage.strip())
            print(f"compute units spent: {before - parse_balance(usage):.2f}")
    print(f"{records} records appended to {args.out}")
    print(f"remote bench: {'no result line, see ' + str(log_path) if verdict is None else 'PASS' if verdict else 'FAIL'}")
    print(f"colab sessions after stop: {', '.join(f'[{s.name}] {s.endpoint}' for s in left) or 'none'}")
    return 0 if verdict and not left else 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    up_parser = commands.add_parser("up", help="start the VM and serve; prints PUBLIC_URL")
    e2e_parser = commands.add_parser("e2e", help="a VM that runs tools/e2e.py on itself, then down")
    for p in (up_parser, e2e_parser):
        p.add_argument("--ttl-minutes", type=float, default=120, help="the VM ends itself this long after it starts")
        p.add_argument("--gpu", default=GPU, help="what `colab new --gpu` takes: T4, L4, G4, ...")
    e2e_parser.add_argument("--calls", type=int, default=5)
    commands.add_parser("down", help="stop the VM; a no-op when it is absent")
    commands.add_parser("status", help="print the state")
    commands.add_parser("check-log", help="fail if a secret value appears in `colab log`")
    bench_parser = commands.add_parser("bench", help="run colab/bench/bench.py on a VM of its own, then stop it")
    bench_parser.add_argument("--gpu", default=GPU, help="what `colab new --gpu` takes: T4, L4, G4, ...")
    bench_parser.add_argument("--out", type=Path, required=True, help="append the records (JSON Lines) here")
    bench_parser.add_argument("--ttl-minutes", type=float, default=120, help="the VM ends itself this long after it starts")
    bench_parser.add_argument("--max-cu", type=float, help="end the VM sooner, so that it costs at most this many compute units")
    bench_parser.add_argument("bench_args", nargs=argparse.REMAINDER, help="passed on to bench.py, after --")
    holder_parser = commands.add_parser("holder")  # started by up and e2e
    holder_parser.add_argument("--ttl-s", type=float, required=True)
    holder_parser.add_argument("--e2e-calls", type=int, default=0)
    holder_parser.add_argument("--gpu", default=GPU)
    args = parser.parse_args()

    match args.command:
        case "up":
            load_secrets()  # a broken secrets file fails here, before a VM exists
            sys.exit(up(relay_url(), args.ttl_minutes * 60, args.gpu))
        case "down":
            sys.exit(down(relay_url()))
        case "status":
            relay = relay_url()
            print(describe(probe(relay), relay))
        case "e2e":
            try:
                sys.exit(e2e(load_secrets(e2e=True), relay_url(), args))
            except KeyboardInterrupt:
                sys.exit(130)
        case "check-log":
            sys.exit(check_log(load_secrets()))
        case "bench":
            try:
                sys.exit(bench(args))
            except KeyboardInterrupt:
                sys.exit(130)
        case "holder":
            sys.exit(holder(load_secrets(e2e=args.e2e_calls > 0), relay_url(), args.ttl_s, args.e2e_calls, args.gpu))


if __name__ == "__main__":
    main()
