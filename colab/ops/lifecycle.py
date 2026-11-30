"""The Colab runtime's lifecycle as data: its states, how to read them, and the secrets it gets.

Pure code. ops.py runs the commands and the network calls and passes what they return here.
The states and their order follow docs/milestone-3.md, section A.
"""

import json
import re
from dataclasses import dataclass, field
from enum import StrEnum

SESSION = "voice-models"


class State(StrEnum):
    """Where the runtime is: absent -> creating -> provisioning -> serving -> stopping -> absent.

    STRANDED is a VM that is listed but neither serves nor has a holder working on it, as after
    a holder crash. `up` stops it before it creates a new one.
    """

    ABSENT = "absent"
    CREATING = "creating"
    PROVISIONING = "provisioning"
    SERVING = "serving"
    STOPPING = "stopping"
    STRANDED = "stranded"


class HolderPhase(StrEnum):
    """What the live holder process is doing."""

    CREATING = "creating"  # `colab new` and the uploads
    HOLDING = "holding"  # its `colab exec` provisions the VM, then serves
    STOPPING = "stopping"  # `colab stop`


@dataclass(frozen=True)
class Session:
    name: str
    endpoint: str
    hardware: str


@dataclass(frozen=True)
class HolderRecord:
    pid: int
    phase: HolderPhase
    deadline: float  # epoch seconds at which the VM ends itself

    def to_json(self) -> str:
        return json.dumps({"pid": self.pid, "phase": self.phase, "deadline": self.deadline})

    @classmethod
    def from_json(cls, text: str) -> "HolderRecord":
        data = json.loads(text)
        return cls(int(data["pid"]), HolderPhase(data["phase"]), float(data["deadline"]))


@dataclass(frozen=True)
class Snapshot:
    state: State
    session: Session | None
    holder: HolderRecord | None
    others: tuple[Session, ...]  # sessions this tool does not manage


class UnexpectedOutput(Exception):
    """A `colab` command printed something unreadable. The state is unknown, not absent."""


SESSION_LINE = re.compile(r"\[(?P<name>[^\]]+)\] (?P<endpoint>\S+) \| Hardware: (?P<hardware>[^|]+?) \|")
NO_SESSIONS = "No active sessions found on server."
BALANCE = re.compile(r"Current balance: ([0-9.]+) compute units")
RATE = re.compile(r"Usage rate: ([0-9.]+)/hr")


def parse_sessions(output: str) -> list[Session]:
    """Read `colab sessions`. Its other lines (pruning notes, update banners) are ignored."""
    sessions = [
        Session(match["name"], match["endpoint"], match["hardware"].strip())
        for line in output.splitlines()
        if (match := SESSION_LINE.match(line.strip()))
    ]
    if not sessions and NO_SESSIONS not in output:
        raise UnexpectedOutput(f"`colab sessions` printed neither a session nor {NO_SESSIONS!r}:\n{output}")
    return sessions


def parse_balance(output: str) -> float:
    """Read the compute-unit balance from `colab usage`."""
    if not (match := BALANCE.search(output)):
        raise UnexpectedOutput(f"`colab usage` printed no balance:\n{output}")
    return float(match[1])


def parse_rate(output: str) -> float:
    """Read the compute units per hour that the assigned VMs cost from `colab usage`."""
    if not (match := RATE.search(output)):
        raise UnexpectedOutput(f"`colab usage` printed no usage rate:\n{output}")
    return float(match[1])


def derive_state(listed: bool, healthy: bool, holder: HolderPhase | None) -> State:
    """The state from `colab sessions` (listed), the relay's idle bridges (healthy) and the holder.

    The VM's own signals decide; the holder's phase only names the transition in between.
    """
    match holder:
        case None:
            if not listed:
                return State.ABSENT
            return State.SERVING if healthy else State.STRANDED
        case HolderPhase.STOPPING:
            return State.STOPPING
        case HolderPhase.CREATING:
            return State.PROVISIONING if listed else State.CREATING
        case HolderPhase.HOLDING:
            if not listed:
                return State.STOPPING  # the VM is gone; the holder stops as soon as its exec ends
            return State.SERVING if healthy else State.PROVISIONING


class SecretsError(Exception):
    """The secrets file has a line that is not KEY=VALUE, or lacks a key the VM needs."""


@dataclass(frozen=True)
class Secrets:
    """What the VM gets from the secrets file. The LiveKit keys and MODELS_API_KEY are made on the VM."""

    bridge_token: str = field(repr=False)  # the bridge's Bearer token for the relay
    twilio_auth_token: str | None = field(default=None, repr=False)  # the E2E's fake calls sign with it

    @property
    def values(self) -> tuple[str, ...]:
        """The values that must never show up in a log."""
        return tuple(value for value in (self.bridge_token, self.twilio_auth_token) if value)

    def remote_env_file(self, e2e: bool) -> str:
        """The env file uploaded to the VM: the bridge token, and the Twilio auth token only for the E2E."""
        lines = [f"BRIDGE_TOKEN={self.bridge_token}"]
        if e2e:
            lines.append(f"TWILIO_AUTH_TOKEN={self.twilio_auth_token}")
        return "".join(line + "\n" for line in lines)


def parse_secrets(text: str, e2e: bool = False) -> Secrets:
    """Read ~/.config/phone-voice-agent/secrets.env (KEY=VALUE lines). Errors name keys, never values.

    TWILIO_AUTH_TOKEN is required only for the E2E: the relay checks the signature of every call.
    """
    values = {}
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.removeprefix("export ").partition("=")
        if not sep:
            raise SecretsError(f"line {number} is not KEY=VALUE")
        values[key.strip()] = value.strip().strip("'\"")
    required = ["BRIDGE_TOKEN", *(["TWILIO_AUTH_TOKEN"] if e2e else [])]
    if missing := [key for key in required if not values.get(key)]:
        raise SecretsError(f"missing {', '.join(missing)}")
    return Secrets(values["BRIDGE_TOKEN"], values.get("TWILIO_AUTH_TOKEN") or None)
