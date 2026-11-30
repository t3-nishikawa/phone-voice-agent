import json

import ops
import remote_serve


def test_a_secret_made_on_the_vm_is_found_by_its_fingerprint_alone(capsys):
    keys = remote_serve.make_keys()  # prints their fingerprints, as on the VM
    holder_log = capsys.readouterr().out + "[remote   9s] livekit ready\n"
    fingerprints = {d for line in ops.FINGERPRINT_LINE.findall(holder_log) for d in line.split()}
    assert len(fingerprints) == 3
    assert ops.count_leaks(holder_log, (), fingerprints) == 0

    # `colab log` stores the output as JSON, next to other characters of the token alphabet.
    leaked = json.dumps({"text": f"LIVEKIT_KEYS=x{keys['LIVEKIT_API_SECRET']}_y\n"})
    assert ops.count_leaks(holder_log + leaked, (), fingerprints) == 1


def test_an_uploaded_secret_is_found_by_its_value():
    assert ops.count_leaks("Authorization: Bearer bridge-token-value", ("bridge-token-value",), set()) == 1
    assert ops.count_leaks("Authorization: Bearer ***", ("bridge-token-value",), set()) == 0


def test_the_e2e_verdict_is_the_remote_result_line():
    assert ops.e2e_verdict(f"[remote 610s] {remote_serve.E2E_RESULT} PASS\n") is True
    assert ops.e2e_verdict(f"[remote 610s] {remote_serve.E2E_RESULT} FAIL\n") is False
    # The exec ended before printing one, e.g. its client lost the connection.
    assert ops.e2e_verdict("[remote 300s] [time] provision: 200.1s\n") is None


def test_the_bench_verdict_is_the_remote_result_line():
    assert ops.bench_verdict(f"[remote 900s] {remote_serve.BENCH_RESULT} PASS\n") is True
    assert ops.bench_verdict(f"[remote 900s] {remote_serve.BENCH_RESULT} FAIL\n") is False
    assert ops.bench_verdict("[remote 300s] [time] provision: 200.1s\n") is None


def test_a_bench_record_is_read_from_the_remote_output_line():
    line = '[remote  420s]   BENCH {"stage": "llm", "text": "はい。"}'
    assert json.loads(ops.BENCH_RECORD.search(line)[1]) == {"stage": "llm", "text": "はい。"}
    assert ops.BENCH_RECORD.search("[remote  420s]   [bench] done") is None
