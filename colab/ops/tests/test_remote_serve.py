import os
import time

import pytest

import remote_serve


@pytest.fixture
def vm(tmp_path, monkeypatch):
    monkeypatch.setattr(remote_serve, "WORK", tmp_path)
    monkeypatch.setattr(remote_serve, "processes", {})
    monkeypatch.setattr(remote_serve, "masked", ["s3cret-value"])
    yield tmp_path
    remote_serve.teardown()


def test_a_process_that_dies_while_starting_fails_with_its_log_masked(vm, capsys):
    with pytest.raises(RuntimeError, match="agent exited 3") as error:
        remote_serve.start("agent", ["sh", "-c", "echo key s3cret-value; exit 3"], vm, {}, lambda: False, timeout=30)
    remote_serve.say(str(error.value))  # as the exec prints the traceback
    out = capsys.readouterr().out
    assert "key ***" in out and "s3cret-value" not in out


def test_teardown_kills_each_process_with_its_children(vm):
    # start.py runs Ollama as its child: that one must go too.
    script = "sleep 60 & echo $! > child.pid; wait"
    remote_serve.start("gateway", ["sh", "-c", script], vm, {}, lambda: (vm / "child.pid").exists(), timeout=30)
    time.sleep(0.2)
    child = int((vm / "child.pid").read_text())
    remote_serve.teardown()
    remote_serve.processes["gateway"].wait(timeout=5)
    for _ in range(50):
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            return
        time.sleep(0.1)
    pytest.fail("the gateway's child outlived teardown")


def test_the_models_the_holder_passes_on_replace_the_milestone_2_picks(monkeypatch):
    for key in remote_serve.MODEL_ENV:
        monkeypatch.delenv(key, raising=False)
    assert remote_serve.model_settings() == {**remote_serve.MODELS, "TTS_VOICE": "Neutral"}
    monkeypatch.setenv("STT_MODEL", "third-intelligence/Haas-ja-v1.0")
    monkeypatch.setenv("LLM_MODEL", "")  # unset in effect: the default stays
    settings = remote_serve.model_settings()
    assert settings["STT_MODEL"] == "third-intelligence/Haas-ja-v1.0"
    assert settings["LLM_MODEL"] == remote_serve.MODELS["LLM_MODEL"]
