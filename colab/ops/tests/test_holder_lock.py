import subprocess
import sys

import pytest

import ops
from lifecycle import HolderPhase, HolderRecord


@pytest.fixture
def state_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(ops, "STATE_DIR", tmp_path)
    monkeypatch.setattr(ops, "LOCK", tmp_path / "holder.lock")
    monkeypatch.setattr(ops, "RECORD", tmp_path / "holder.json")
    return tmp_path


def test_holder_is_seen_only_while_its_process_holds_the_lock(state_dir):
    locker = subprocess.Popen(
        [
            sys.executable, "-c",
            "import fcntl, sys, time; f = open(sys.argv[1], 'a'); fcntl.flock(f, fcntl.LOCK_EX); "
            "print('locked', flush=True); time.sleep(30)",
            str(ops.LOCK),
        ],
        stdout=subprocess.PIPE, text=True,
    )
    try:
        assert locker.stdout.readline().strip() == "locked"
        record = HolderRecord(locker.pid, HolderPhase.HOLDING, 1795900000.0)
        ops.write_record(record)
        assert ops.read_holder() == record
    finally:
        locker.kill()
        locker.wait()
    # SIGKILL left the record behind. Without the lock it is stale.
    assert ops.RECORD.exists()
    assert ops.read_holder() is None
