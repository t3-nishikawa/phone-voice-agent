import pytest

from lifecycle import (
    HolderPhase,
    SecretsError,
    Session,
    State,
    UnexpectedOutput,
    derive_state,
    parse_balance,
    parse_secrets,
    parse_sessions,
)

# Lines as google-colab-cli 0.8.0 prints them.
OURS = "[voice-models] gpu-t4-s-2abc | Hardware: T4 | Shape: Standard | Variant: GPU"
ORPHAN = "[?] gpu-t4-s-9xyz | Hardware: T4 | Shape: Standard | Variant: GPU"
NONE_LEFT = "[colab] Pruned 1 stale local session(s).\n[colab] No active sessions found on server.\n"
API_KEY = "k" * 43
TOKEN = "2abcNgrokToken_0123456789"
SECRETS_FILE = f"""# phone-voice-agent
MODELS_API_KEY={API_KEY}
NGROK_AUTHTOKEN="{TOKEN}"
export NGROK_DOMAIN=https://example-name.ngrok-free.dev/
BRIDGE_TOKEN=stays-on-this-machine
"""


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


def test_balance():
    assert parse_balance("Current balance: 595.78 compute units\nUsage rate: 1.84/hr\nActive assignments: 1\n") == 595.78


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
        # Another gateway on the same ngrok domain is not our VM.
        (False, True, None, State.ABSENT),
    ],
)
def test_state(listed, healthy, holder, state):
    assert derive_state(listed, healthy, holder) is state


def test_secrets_ship_only_what_the_vm_needs():
    secrets = parse_secrets(SECRETS_FILE)
    env_file = secrets.remote_env_file()
    # remote_serve.py reads the file this way.
    assert dict(line.split("=", 1) for line in env_file.splitlines() if line) == {
        "MODELS_API_KEY": API_KEY,
        "NGROK_AUTHTOKEN": TOKEN,
        "NGROK_DOMAIN": "example-name.ngrok-free.dev",
    }
    assert secrets.models_base_url == "https://example-name.ngrok-free.dev/v1"


def test_secrets_never_in_repr():
    shown = repr(parse_secrets(SECRETS_FILE))
    assert API_KEY not in shown and TOKEN not in shown


def test_missing_key_is_named_without_values():
    with pytest.raises(SecretsError, match="NGROK_AUTHTOKEN") as error:
        parse_secrets(f"MODELS_API_KEY={API_KEY}\nNGROK_DOMAIN=example.ngrok-free.dev\n")
    assert API_KEY not in str(error.value)


def test_short_api_key_is_rejected():
    with pytest.raises(SecretsError):
        parse_secrets(f"MODELS_API_KEY=short\nNGROK_AUTHTOKEN={TOKEN}\nNGROK_DOMAIN=example.ngrok-free.dev\n")
