"""Turn bench.py's records (JSON Lines) into Markdown tables: median, range, counts.

    uv run python summarize.py g4.jsonl t4.jsonl     # one set of tables per file
    uv run python summarize.py --responses g4.jsonl  # every LLM reply, by model and prompt, for reading
"""

import argparse
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

# What a reply must not contain when the TTS reads it aloud, as regexes over the reply text.
FLAGS = {
    "markdown/emoji": r"\*\*|^#|^\s*[-*•]\s|[\U0001F300-\U0001FAFF☀-➿]",
    "placeholder": r"[\[［【][^\]］】]*[\]］】]",
    "newline": r"\S\n+\S",
    "latin": r"[A-Za-z]{2,}",
    "hangul": r"[가-힯]",
}


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def med(values) -> float:
    return statistics.median(values)


def span(values, digits: int = 3) -> str:
    values = list(values)
    return f"{med(values):.{digits}f}（{min(values):.{digits}f}〜{max(values):.{digits}f}）"


def flags(text: str) -> list[str]:
    return [name for name, pattern in FLAGS.items() if re.search(pattern, text, re.M)]


def vram(records: list[dict], kind: str) -> dict[str, int]:
    return {r["model"]: r["vram_mib"] for r in records if r["stage"] == "load" and r.get("kind") == kind and "vram_mib" in r}


def machine_line(records: list[dict]) -> str:
    m = next((r for r in records if r["stage"] == "machine"), None)
    if not m:
        return "machine: unknown"
    g = m["gpu"]
    return (f"{g.get('name')} {g.get('memory.total')}, driver {g.get('driver_version')}, cc {g.get('compute_cap')}, "
            f"{m['cpus']} vCPU ({m['cpu']}), RAM {m['ram_gib']} GiB, disk {m['disk_gib']}, "
            f"torch {m['torch']} (CUDA {m['torch_cuda']}), ctranslate2 {m['ctranslate2']}, {' '.join(m['ollama'])}")


def stt_table(records: list[dict]) -> list[str]:
    runs = defaultdict(list)
    for r in records:
        if r["stage"] == "stt":
            runs[r["model"]].append(r)
    if not runs:
        return []
    mem = vram(records, "stt")
    rows = ["| モデル | VRAM | CER | かな CER | 1 発話の処理時間 中央値（範囲） | p90 | 巡ごとの中央値 | 発話数 |", "|---|---|---|---|---|---|---|---|"]
    for model, rs in runs.items():
        times = [t for r in rs for t in r["utt_s"]]
        cers = sorted({r["cer"] for r in rs})
        kcers = sorted({r["kana_cer"] for r in rs})
        per_round = ", ".join(f"{med(r['utt_s']):.3f}" for r in rs)
        rows.append(
            f"| {model} | {mem.get(model, '?')} MiB | {'/'.join(f'{c:.1%}' for c in cers)} | {'/'.join(f'{c:.1%}' for c in kcers)} "
            f"| {span(times)} | {sorted(times)[int(0.9 * len(times))]:.3f} | {per_round} | {len(times)} |"
        )
    return rows


def llm_table(records: list[dict]) -> list[str]:
    replies = defaultdict(list)
    for r in records:
        if r["stage"] == "llm":
            replies[r["model"]].append(r)
    if not replies:
        return []
    size = {}
    for r in records:
        if r["stage"] == "llm_vram" and r["size_vram_mib"]:
            size[r["model"]] = max(size.get(r["model"], 0), r["size_vram_mib"])
    rows = [
        "| モデル | VRAM（Ollama） | 最初のトークン 中央値（範囲） | 最初の文 中央値（範囲） | 全体 中央値 | 長さ 中央値 | tok/s 中央値 | 思考の文字数 | 問題のある応答 | 失敗 | 応答数 |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for model, rs in replies.items():
        ok = [r for r in rs if "error" not in r and r.get("ttft") is not None]
        if not ok:
            rows.append(f"| {model} | | | | | | | | | {len(rs)} | {len(rs)} |")
            continue
        speeds = [r["completion_tokens"] / (r["total"] - r["ttft"]) for r in ok
                  if r.get("completion_tokens") and r["total"] > r["ttft"]]
        counted = defaultdict(int)
        for r in ok:
            for name in flags(r["text"]):
                counted[name] += 1
        problems = ", ".join(f"{k} {v}" for k, v in counted.items()) or "なし"
        rows.append(
            f"| {model} | {size.get(model, '?')} MiB | {span(r['ttft'] for r in ok)} | {span(r['first_sentence'] for r in ok)} "
            f"| {med(r['total'] for r in ok):.3f} | {med(len(r['text']) for r in ok):.0f} 文字 "
            f"| {med(speeds) if speeds else 0:.0f} | {sum(r['reasoning_chars'] for r in ok)} | {problems} "
            f"| {len(rs) - len(ok)} | {len(rs)} |"
        )
    return rows


def baseline_drift(records: list[dict]) -> list[str]:
    """The baseline's first-sentence median in each pairing: how much the machine drifted during the run."""
    groups = defaultdict(list)
    plan = next((r for r in records if r["stage"] == "plan"), {})
    baseline = plan.get("llm", "").split(",")[0]
    for r in records:
        if r["stage"] == "llm" and r["model"] == baseline and r.get("ttft") is not None:
            groups[r["group"]].append(r["first_sentence"])
    if len(groups) < 2:
        return []
    return [f"基準 {baseline} の最初の文（組ごとの中央値）: " + ", ".join(f"{g} {med(v):.3f}" for g, v in groups.items())]


def tts_table(records: list[dict]) -> list[str]:
    rows_by = defaultdict(list)
    for r in records:
        if r["stage"] == "tts":
            rows_by[r["model"]].append(r)
    if not rows_by:
        return []
    mem = vram(records, "tts")
    trip = {r["model"]: r for r in records if r["stage"] == "tts_roundtrip"}
    rows = ["| 声 | VRAM | 合成時間 中央値（範囲） | RTF 中央値 | 先頭の無音 中央値 | 明瞭さ（かな CER） | 回数 |", "|---|---|---|---|---|---|---|"]
    for model, rs in rows_by.items():
        rows.append(
            f"| {model} | {mem.get(model, '?')} MiB | {span(r['synth_s'] for r in rs)} | {med(r['rtf'] for r in rs):.3f} "
            f"| {med(r['lead_silence_s'] for r in rs):.2f} 秒 | {trip[model]['kana_cer']:.1%} | {len(rs)} |"
            if model in trip else f"| {model} | {mem.get(model, '?')} MiB | {span(r['synth_s'] for r in rs)} | | | | {len(rs)} |"
        )
    return rows


def responses(records: list[dict]) -> list[str]:
    lines = []
    by_model = defaultdict(lambda: defaultdict(list))
    for r in records:
        if r["stage"] == "llm":
            by_model[r["model"]][r["prompt"]].append(r.get("text", r.get("error", "")))
    for model, prompts in by_model.items():
        lines.append(f"## {model}")
        for prompt, texts in prompts.items():
            lines.append(f"### {prompt}")
            lines += [f"- {t!r}" for t in dict.fromkeys(texts)]
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument("--responses", action="store_true", help="print the LLM replies instead of the tables")
    args = parser.parse_args()
    for path in args.files:
        records = load(path)
        if args.responses:
            print("\n".join(responses(records)))
            continue
        print(f"# {path.name}\n\n{machine_line(records)}\n")
        for table in (stt_table(records), llm_table(records), baseline_drift(records), tts_table(records)):
            if table:
                print("\n".join(table) + "\n")


if __name__ == "__main__":
    main()
