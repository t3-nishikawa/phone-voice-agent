import pytest

from lifecycle import (
    HolderPhase,
    SecretsError,
    Session,
    State,
    UnexpectedOutput,
    derive_state,
    parse_balance,
    parse_rate,
    parse_secrets,
    parse_sessions,
)

# Lines as google-colab-cli 0.8.0 prints them.
OURS = "[voice-models] gpu-t4-s-2abc | Hardware: T4 | Shape: Standard | Variant: GPU"
ORPHAN = "[?] gpu-t4-s-9xyz | Hardware: T4 | Shape: Standard | Variant: GPU"
NONE_LEFT = "[colab] Pruned 1 stale local session(s).\n[colab] No active sessions found on server.\n"
BRIDGE_TOKEN = "b" * 43
TWILIO_TOKEN = "0123456789abcdef0123456789abcdef"
# As infra/ops/stack.sh leaves it: keys the VM does not get sit next to the ones it does.
SECRETS_FILE = f"""# phone-voice-agent
BRIDGE_TOKEN={BRIDGE_TOKEN}
export TWILIO_AUTH_TOKEN="{TWILIO_TOKEN}"
LIVEKIT_API_KEY=stays-on-this-machine
LIVEKIT_API_SECRET=stays-on-this-machine-too
"""


def env_of(env_file: str) -> dict[str, str]:
    """The env file as remote_serve.py reads it."""
    return dict(line.split("=", 1) for line in env_file.splitlines() if line)


def test_sessions_lists_ours_and_others_and_skips_other_lines():
    output = f"A new version of colab is available.\n{OURS}\n{ORPHAN}\n"
    assert parse_sessions(output) == [
        Session("voice-models", "gpu-t4-s-2abc", "T4"),
        Session("?", "gpu-t4-s-9xyz", "T4"),
    ]


def test_sessions_empty_when_the_server_has_none():
    assert parse_sessions(NONE_LEFT) == []


def test_sessions_unreadable_output_is_an_error_not_absent():
    with pytest.raises(UnexpectedOutput):
        parse_sessions("Traceback (most recent call last):\n  ...\nHTTPError: 401\n")


def test_balance_and_rate():
    usage = "Current balance: 595.78 compute units\nUsage rate: 1.84/hr\nActive assignments: 1\n"
    assert (parse_balance(usage), parse_rate(usage)) == (595.78, 1.84)


@pytest.mark.parametrize(
    ("listed", "healthy", "holder", "state"),
    [
        (False, False, None, State.ABSENT),
        (False, False, HolderPhase.CREATING, State.CREATING),
        (True, False, HolderPhase.CREATING, State.PROVISIONING),
        (True, False, HolderPhase.HOLDING, State.PROVISIONING),
        (True, True, HolderPhase.HOLDING, State.SERVING),
        (True, True, HolderPhase.STOPPING, State.STOPPING),
        (False, False, HolderPhase.STOPPING, State.STOPPING),
        # The VM went away under a live holder (its TTL): the holder is about to stop.
        (False, False, HolderPhase.HOLDING, State.STOPPING),
        # The holder died (SIGKILL) but the VM still serves until its TTL.
        (True, True, None, State.SERVING),
        # The holder died and left a VM that does not serve.
        (True, False, None, State.STRANDED),
        # Bridges on the relay while no VM of ours is listed are not ours.
        (False, True, None, State.ABSENT),
    ],
)
def test_state(listed, healthy, holder, state):
    assert derive_state(listed, healthy, holder) is state


def test_up_ships_only_the_bridge_token():
    assert env_of(parse_secrets(SECRETS_FILE).remote_env_file(e2e=False)) == {"BRIDGE_TOKEN": BRIDGE_TOKEN}


def test_e2e_also_ships_the_twilio_auth_token():
    env = env_of(parse_secrets(SECRETS_FILE, e2e=True).remote_env_file(e2e=True))
    assert env == {"BRIDGE_TOKEN": BRIDGE_TOKEN, "TWILIO_AUTH_TOKEN": TWILIO_TOKEN}


def test_secrets_never_in_repr():
    shown = repr(parse_secrets(SECRETS_FILE))
    assert BRIDGE_TOKEN not in shown and TWILIO_TOKEN not in shown


def test_missing_bridge_token_is_named_without_values():
    with pytest.raises(SecretsError, match="BRIDGE_TOKEN") as error:
        parse_secrets(f"TWILIO_AUTH_TOKEN={TWILIO_TOKEN}\n")
    assert TWILIO_TOKEN not in str(error.value)


def test_twilio_auth_token_is_required_only_for_the_e2e():
    without = f"BRIDGE_TOKEN={BRIDGE_TOKEN}\n"
    assert parse_secrets(without).values == (BRIDGE_TOKEN,)
    with pytest.raises(SecretsError, match="TWILIO_AUTH_TOKEN"):
        parse_secrets(without, e2e=True)
