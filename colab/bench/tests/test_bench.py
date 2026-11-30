"""The bench's prompts against the agent's, and summarize.py's tables, without a GPU."""

import ast
from pathlib import Path

import numpy as np

import bench
import engines
import summarize

SESSION = Path(__file__).resolve().parents[3] / "voice-infra/agent/agent/session.py"


def agent_constants() -> dict[str, str]:
    tree = ast.parse(SESSION.read_text())
    return {
        node.targets[0].id: node.value.value
        for node in tree.body
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
    }


def test_the_llm_sees_the_agents_system_prompt_and_greeting():
    agent = agent_constants()
    assert (bench.SYSTEM, bench.GREETING) == (agent["INSTRUCTIONS"], agent["GREETING"])


def test_kana_cer_ignores_how_a_word_is_written():
    assert bench.norm("紋服の、初老の大男は。") == "紋服の初老の大男は"
    assert bench.kana("大男は、文士。") == bench.kana("おおおとこは ぶんし")


def test_tts_audio_comes_back_as_24khz_int16():
    pcm = engines.to_int16_24k(np.full(44100, 0.5, dtype=np.float32), 44100)
    assert pcm.dtype == np.int16 and len(pcm) == 24000
    assert abs(int(pcm[12000]) - 16383) <= 2


def records() -> list[dict]:
    stt = {"stage": "stt", "model": "a", "utt_s": [0.1, 0.2, 0.3], "cer": 0.1, "kana_cer": 0.05}
    llm = {"stage": "llm", "model": "m", "prompt": "p", "ttft": 0.1, "first_sentence": 0.3, "total": 0.5,
           "reasoning_chars": 0, "completion_tokens": 8}
    return [
        {"stage": "load", "kind": "stt", "model": "a", "vram_mib": 1000},
        {**stt, "round": 0},
        {**stt, "round": 1, "utt_s": [0.2, 0.2, 0.4]},
        {"stage": "load", "kind": "llm", "model": "broken", "error": "pull failed"},
        {**llm, "text": "はい、承知しました。"},
        {**llm, "text": "**はい**\n- 予約"},
        {**llm, "model": "broken", "error": "ReadTimeout()"},
        {"stage": "tts", "model": "v", "synth_s": 0.2, "rtf": 0.1, "lead_silence_s": 0.0},
        {"stage": "tts_roundtrip", "model": "v", "kana_cer": 0.0},
    ]


def test_tables_give_the_median_range_and_problem_counts():
    rs = records()
    stt = summarize.stt_table(rs)[2]
    assert "| a | 1000 MiB | 10.0% | 5.0% | 0.200（0.100〜0.400） |" in stt
    llm = {row.split(" | ")[0]: row for row in summarize.llm_table(rs)[2:]}
    assert "markdown/emoji 1" in llm["| m"] and "newline 1" in llm["| m"]
    assert llm["| broken"].endswith("| 1 | 1 |")
    assert "| v | ? MiB | 0.200（0.200〜0.200） | 0.100 | 0.00 秒 | 0.0% | 1 |" in summarize.tts_table(rs)
