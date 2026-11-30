"""Measure STT, LLM and TTS candidates on this machine's GPU with the method of docs/milestone-2.md.

Runs where the GPU is: on a Colab VM through `colab/ops/ops.py bench`, or on a local GPU. Each
measurement is one JSON record, printed as a `BENCH {...}` line (ops.py collects them from the
exec's output) and appended to --out. summarize.py turns the records into tables.

    uv run python bench.py --speech ../../tools/.data/speech_full_8k.wav --cache /models --out runs.jsonl

The models the gateway has load through its own code (colab/gateway/start.py and
gateway/engines.py), so the bench times the calls the gateway makes: faster-whisper with beam 5,
Style-Bert-VITS2 with the agent's style, and Ollama with the gateway's environment and request
body (thinking off). The candidates it does not have yet load through engines.py, behind the
same two interfaces.

- STT: LibriVox "グッド・バイ" chapter 1 through 8 kHz mu-law, cut by silero VAD (0.55 s silence,
  0.3 s padding) into 45 utterances; the 39 after the LibriVox preamble are transcribed one by one. CER and kana
  CER against reference.txt (Aozora Bunko, public domain). The models stay loaded, transcribe
  3 utterances untimed first, and take turns per round.
- LLM: the agent's system prompt and greeting, then 6 phone requests, 2 times each per round.
  The first --llm model is the baseline; every other model runs its rounds alternating with it,
  and is deleted afterwards so the disk holds two models at a time.
- TTS: 8 sentences the agent speaks, --tts-reps times per voice, voices alternating per rep. The
  first rep's audio goes through the phone line and the first --stt model for the kana CER.

A model that fails to load is recorded with its error and left out; the run goes on.
"""

import argparse
import audioop
import gc
import io
import json
import os
import platform
import re
import statistics
import subprocess
import sys
import time
import wave
from pathlib import Path

import httpx
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "gateway"))

import start  # noqa: E402  (colab/gateway/start.py; imports torch first, as the gateway does)
from gateway.app import ollama_chat_body, TTS_SAMPLE_RATE  # noqa: E402

import engines  # noqa: E402

# voice-infra/agent/agent/session.py; tests/test_bench.py checks that they still match.
SYSTEM = "あなたは電話で応対する日本語の音声アシスタントです。短く丁寧に答えてください。"
GREETING = "お電話ありがとうございます。こちらはテスト用の音声エージェントです。ご用件をお話しください。"
TTS_VOICE = "Neutral"  # the agent's TTS_VOICE for Style-Bert-VITS2; the other engines have one voice
PROMPTS = [
    "明日の天気を教えてください。",
    "営業時間は何時から何時までですか。",
    "予約を来週の火曜日に変更したいのですが。",
    "すみません、ちょっと聞こえづらいです。",
    "門復の書楼の大男は文子。",  # the E2E utterance as large-v3-turbo transcribed it
    "料金について詳しく教えてください。",
]
LLM_REPS = 2
SENTENCES = [
    "お電話ありがとうございます。",
    "こちらはテスト用の音声エージェントです。",
    "ご用件をお話しください。",
    "かしこまりました。",
    "営業時間は、月曜日から金曜日の午前9時から午後5時までとなっております。",
    "申し訳ございません。",
    "もう一度お話しいただけますでしょうか？",
    "明日の天気は確認できませんが、最新の天気予報をご確認ください。",
]
SENTENCE_END = re.compile(r"[。！？!?]")
PUNCT = re.compile(r"[\s、。，．,.!?！？「」『』（）()…・―ー〜\-]")
PREAMBLE_UTTERANCES = 6  # LibriVox's spoken preamble before the story (milestone 2 scored 39 of 45)
SILENCE_RMS = 300  # the E2E's speech threshold for 20 ms frames
# The first of each is the production pick (docs/milestone-2.md), the reference row; the rest are
# the November 2026 shortlist that fits a T4 (docs/model-bench-g4.md). A G4 run adds larger LLMs.
DEFAULTS = {
    "stt": "dropbox-dash/faster-whisper-large-v3-turbo,third-intelligence/Haas-ja-v1.0,Qwen/Qwen3-ASR-1.7B-hf",
    "llm": "gemma3:4b,gemma4:e4b,gemma4:12b",
    "tts": "sbv2:litagin/sbv2_koharune_ami/koharune-ami,irodori:Aratako/Irodori-TTS-v4.1-Small-MF,supertonic:F1",
}

out_path: Path | None = None


def emit(record: dict) -> None:
    line = json.dumps(record, ensure_ascii=False)
    print(f"BENCH {line}", flush=True)
    if out_path:
        with out_path.open("a") as f:
            f.write(line + "\n")


def log(message: str) -> None:
    print(f"[bench] {message}", flush=True)


def gpu_used_mib() -> int:
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, check=True).stdout
    return int(out.split()[0])


def settle_gpu() -> int:
    """GPU memory in use once this process has freed what it no longer references."""
    import torch

    gc.collect()
    torch.cuda.empty_cache()
    time.sleep(1)
    return gpu_used_mib()


def machine() -> dict:
    import ctranslate2
    import torch

    query = "name,memory.total,driver_version,compute_cap,power.limit,clocks.max.sm,pstate"
    gpu = subprocess.run(["nvidia-smi", f"--query-gpu={query}", "--format=csv,noheader"],
                         capture_output=True, text=True).stdout.strip()
    meminfo = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
    disk = subprocess.run(["df", "-BG", "--output=size,avail", str(start_cache)], capture_output=True, text=True).stdout
    ollama = subprocess.run(["ollama", "--version"], capture_output=True, text=True)
    return {
        "stage": "machine",
        "gpu": dict(zip(query.split(","), (v.strip() for v in gpu.split(",")))),
        "cpus": os.cpu_count(),
        "cpu": next((l.split(":", 1)[1].strip() for l in Path("/proc/cpuinfo").read_text().splitlines()
                     if l.startswith("model name")), platform.processor()),
        "ram_gib": round(int(meminfo["MemTotal"].split()[0]) / 2**20, 1),
        "disk_gib": disk.split("\n")[1].split() if "\n" in disk else disk,
        "torch": torch.__version__,
        "torch_cuda": torch.version.cuda,
        "torch_arch_list": torch.cuda.get_arch_list(),
        "ctranslate2": ctranslate2.__version__,
        "ollama": (ollama.stdout + ollama.stderr).strip().splitlines()[-1:],
    }


# --- phone line and scoring -------------------------------------------------------------------


def through_phone(pcm: np.ndarray, rate: int) -> np.ndarray:
    """8 kHz mu-law and back, as Twilio carries it."""
    import soxr

    eight = soxr.resample(pcm.astype(np.float32) / 32768, rate, 8000)
    data = (np.clip(eight, -1, 1) * 32767).astype(np.int16).tobytes()
    return np.frombuffer(audioop.ulaw2lin(audioop.lin2ulaw(data, 2), 2), dtype=np.int16)


def wav8k(samples: np.ndarray) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(samples.tobytes())
    return buf.getvalue()


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16), w.getframerate()


def norm(text: str) -> str:
    return PUNCT.sub("", text)


def kana(text: str) -> str:
    import pyopenjtalk

    return norm(pyopenjtalk.g2p(norm(text), kana=True))


def errors(hyp: str, ref: str) -> int:
    from rapidfuzz.distance import Levenshtein

    return Levenshtein.distance(hyp, ref)


def lead_silence_s(pcm: np.ndarray, rate: int) -> float:
    frame = rate // 50
    for i in range(0, len(pcm) - frame, frame):
        if np.sqrt(np.mean(pcm[i : i + frame].astype(np.float64) ** 2)) > SILENCE_RMS:
            return i / rate
    return len(pcm) / rate


# --- sections ---------------------------------------------------------------------------------


def utterances(speech: Path) -> list[np.ndarray]:
    from faster_whisper.audio import decode_audio
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    full, rate = read_wav(speech)
    assert rate == 8000, f"{speech} is {rate} Hz; tools/fetch_speech.py writes 8 kHz"
    phone = through_phone(full, 8000)
    audio16 = decode_audio(io.BytesIO(wav8k(phone)), sampling_rate=16000)
    # milestone 2's cut: with it, large-v3-turbo scores its 16.1% CER and 5.4% kana CER again
    spans = get_speech_timestamps(audio16, VadOptions(min_silence_duration_ms=550, speech_pad_ms=300))
    cuts = [phone[s["start"] // 2 : s["end"] // 2] for s in spans]
    log(f"{len(cuts)} utterances, scoring {len(cuts) - PREAMBLE_UTTERANCES} "
        f"({sum(len(c) for c in cuts[PREAMBLE_UTTERANCES:]) / 8000:.1f} s)")
    return cuts[PREAMBLE_UTTERANCES:]


def load_stt(model_id: str):
    if "Qwen3-ASR" in model_id:
        return engines.QwenASR(model_id)
    return start.load_stt(model_id, start_cache)


def load_tts(spec: str, irodori_server: Path | None):
    """sbv2:<repo>/<model dir> through the gateway's loader, irodori:<checkpoint> or supertonic:<voice>."""
    engine, _, rest = spec.partition(":")
    if engine == "supertonic":
        return engines.SupertonicTTS(rest)
    if engine == "irodori":
        if irodori_server is None:
            raise ValueError("irodori needs --irodori-server")
        os.environ["IRODORI_SERVER_DIR"] = str(irodori_server)
        repo, model_dir = rest, "irodori"
    else:
        repo, _, model_dir = rest.rpartition("/")
    try:
        return start.load_tts(repo, model_dir, start_cache)
    except SystemExit as error:  # start.py exits when a model does not come up; the run goes on
        raise RuntimeError(str(error)) from None


def voice_of(tts) -> str:
    """The agent's TTS_VOICE where the engine has it (Style-Bert-VITS2), else the engine's one voice."""
    voices = getattr(tts, "voices", (TTS_VOICE,))
    return TTS_VOICE if TTS_VOICE in voices else voices[0]


def load_all(kind: str, specs: list[str], load) -> dict:
    """Load each model, measuring its GPU memory; one that fails is recorded and left out."""
    models = {}
    for spec in specs:
        before = settle_gpu()
        began = time.perf_counter()
        try:
            models[spec] = load(spec)
        except Exception as error:  # noqa: BLE001  (one candidate must not end a paid GPU run)
            emit({"stage": "load", "kind": kind, "model": spec, "error": repr(error)[:2000]})
            log(f"{kind} {spec} failed to load: {error!r}")
            continue
        emit({"stage": "load", "kind": kind, "model": spec, "load_s": round(time.perf_counter() - began, 2),
              "vram_mib": settle_gpu() - before})
    return models


def stt_section(models: dict, speech: Path, reference: str, rounds: int) -> None:
    cuts = utterances(speech)
    ref, kref = norm(reference), kana(reference)
    audio_s = [round(len(c) / 8000, 2) for c in cuts]
    for stt in models.values():
        for cut in cuts[:3]:
            stt.transcribe(wav8k(cut), "ja", None)
    for rnd in range(rounds):
        for model_id, stt in models.items():
            hyps, times = [], []
            for cut in cuts:
                began = time.perf_counter()
                hyps.append(stt.transcribe(wav8k(cut), "ja", None))
                times.append(round(time.perf_counter() - began, 4))
            text = "".join(hyps)
            emit({"stage": "stt", "model": model_id, "round": rnd, "utt_s": times, "audio_s": audio_s,
                  "cer": round(errors(norm(text), ref) / len(ref), 4),
                  "kana_cer": round(errors(kana(text), kref) / len(kref), 4), "hyps": hyps})
            log(f"stt {model_id} round {rnd}: median {statistics.median(times):.3f}s")


def tts_section(voices: dict, reps: int, judge, audio_dir: Path | None) -> None:
    for tts in voices.values():
        for text in SENTENCES[:2]:
            tts.synthesize(text, voice_of(tts), 1.0)
    first: dict[str, list[np.ndarray]] = {spec: [] for spec in voices}
    for rep in range(reps):
        for spec, tts in voices.items():
            for i, text in enumerate(SENTENCES):
                began = time.perf_counter()
                try:
                    pcm = tts.synthesize(text, voice_of(tts), 1.0)
                except Exception as error:  # noqa: BLE001
                    emit({"stage": "tts", "model": spec, "rep": rep, "i": i, "error": repr(error)[:2000]})
                    continue
                synth_s = time.perf_counter() - began
                audio_s = len(pcm) / TTS_SAMPLE_RATE
                emit({"stage": "tts", "model": spec, "rep": rep, "i": i, "synth_s": round(synth_s, 4),
                      "audio_s": round(audio_s, 3), "rtf": round(synth_s / audio_s, 4),
                      "lead_silence_s": round(lead_silence_s(pcm, TTS_SAMPLE_RATE), 3)})
                if rep == 0:
                    first[spec].append(pcm)
    for spec, pcms in first.items():
        phone = [through_phone(pcm, TTS_SAMPLE_RATE) for pcm in pcms]
        if audio_dir:  # what the caller hears, for listening
            audio_dir.mkdir(parents=True, exist_ok=True)
            for i, samples in enumerate(phone):
                (audio_dir / f"{re.sub(r'[^A-Za-z0-9.-]+', '_', spec)}_{i}.wav").write_bytes(wav8k(samples))
        if judge is None or len(pcms) < len(SENTENCES):
            continue
        hyps = [judge.transcribe(wav8k(samples), "ja", None) for samples in phone]
        errs = sum(errors(kana(h), kana(t)) for h, t in zip(hyps, SENTENCES))
        emit({"stage": "tts_roundtrip", "model": spec, "judge": judge.model_id,
              "kana_cer": round(errs / sum(len(kana(t)) for t in SENTENCES), 4), "hyps": hyps})


def chat(client: httpx.Client, model: str, user: str) -> dict:
    """One streamed turn, as the agent's openai plugin sends it and the gateway forwards it."""
    body = ollama_chat_body({
        "model": model, "stream": True, "stream_options": {"include_usage": True},
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "assistant", "content": GREETING},
                     {"role": "user", "content": user}],
    })
    began = time.perf_counter()
    ttft = first_sentence = None
    text, reasoning, usage = "", "", {}
    with client.stream("POST", "/v1/chat/completions", json=body) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line.startswith("data: ") or line == "data: [DONE]":
                continue
            event = json.loads(line[6:])
            usage = event.get("usage") or usage
            for choice in event.get("choices", []):
                delta = choice.get("delta") or {}
                reasoning += delta.get("reasoning") or delta.get("reasoning_content") or ""
                piece = delta.get("content") or ""
                if piece and ttft is None:
                    ttft = time.perf_counter() - began
                text += piece
                if first_sentence is None and SENTENCE_END.search(text):
                    first_sentence = time.perf_counter() - began
    total = time.perf_counter() - began
    return {"ttft": ttft and round(ttft, 4), "first_sentence": round(first_sentence or total, 4),
            "total": round(total, 4), "text": text, "reasoning_chars": len(reasoning),
            "completion_tokens": usage.get("completion_tokens"), "prompt_tokens": usage.get("prompt_tokens")}


def loaded(client: httpx.Client, model: str) -> dict:
    for entry in client.get("/api/ps").json().get("models", []):
        if entry["name"] == model or entry["model"] == model:
            return entry
    return {}


def llm_rounds(client: httpx.Client, models: list[str], rounds: int) -> None:
    for rnd in range(rounds):
        for model in models:
            chat(client, model, "こんにちは。")  # loads the model again if Ollama evicted it
            ps = loaded(client, model)
            emit({"stage": "llm_vram", "model": model, "round": rnd, "size_vram_mib": ps.get("size_vram", 0) // 2**20,
                  "size_mib": ps.get("size", 0) // 2**20, "context_length": ps.get("context_length"),
                  "gpu_used_mib": gpu_used_mib()})
            for rep in range(LLM_REPS):
                for prompt in PROMPTS:
                    record = {"stage": "llm", "model": model, "round": rnd, "rep": rep, "prompt": prompt,
                              "group": models[-1]}
                    try:
                        record.update(chat(client, model, prompt))
                    except (httpx.HTTPError, ValueError) as error:
                        record["error"] = repr(error)
                    emit(record)
            log(f"llm {model} round {rnd} done")


def unload_all(client: httpx.Client) -> None:
    for entry in client.get("/api/ps").json().get("models", []):
        client.post("/api/generate", json={"model": entry["name"], "keep_alive": 0})
    while client.get("/api/ps").json().get("models"):
        time.sleep(0.5)
    # The runner process leaves the GPU after the model does: wait until the memory stops falling.
    used = gpu_used_mib()
    while True:
        time.sleep(1)
        now = gpu_used_mib()
        if now >= used:
            return
        used = now


def pull(client: httpx.Client, model: str) -> bool:
    """The gateway's pull, load and warm-up, alone on the GPU; the time includes the download.

    The GPU memory is nvidia-smi's difference, with the context Ollama allocates: /api/ps
    reports a fraction of it for Gemma 4 (375 MiB for gemma4:e4b).
    """
    unload_all(client)
    before = gpu_used_mib()
    began = time.perf_counter()
    try:
        start.pull_and_load_llm(model)
    except SystemExit as error:  # start.py exits on a failed pull; one bad tag must not end the run
        emit({"stage": "load", "kind": "llm", "model": model, "error": str(error)})
        return False
    emit({"stage": "load", "kind": "llm", "model": model, "load_s": round(time.perf_counter() - began, 2),
          "vram_mib": gpu_used_mib() - before})
    return True


def llm_section(models: list[str], rounds: int) -> None:
    start.start_ollama(start_cache)
    client = httpx.Client(base_url=start.OLLAMA_URL, timeout=httpx.Timeout(300, connect=5))
    baseline, *candidates = models
    if not pull(client, baseline):
        return
    for model in candidates or [baseline]:
        if model == baseline:
            llm_rounds(client, [baseline], rounds)
        elif pull(client, model):
            start.warm_up_llm(baseline)  # pull() unloaded it; load it again with the gateway's warm-up
            llm_rounds(client, [baseline, model], rounds)
            client.post("/api/generate", json={"model": model, "keep_alive": 0})
            client.request("DELETE", "/api/delete", json={"model": model})
    unload_all(client)  # so the STT and TTS loads below measure their own memory


def main() -> None:
    global out_path, start_cache
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--speech", type=Path, required=True, help="tools/fetch_speech.py's speech_full_8k.wav")
    parser.add_argument("--cache", type=Path, required=True, help="MODEL_CACHE_DIR: weights go to hf/ and ollama/")
    parser.add_argument("--out", type=Path, help="append the records here too")
    parser.add_argument("--sections", default="llm,stt,tts")
    for name, default in DEFAULTS.items():
        parser.add_argument(f"--{name}", default=default, help=f"comma-separated (default {default})")
    parser.add_argument("--stt-rounds", type=int, default=3)
    parser.add_argument("--llm-rounds", type=int, default=3)
    parser.add_argument("--tts-reps", type=int, default=3)
    parser.add_argument("--irodori-server", type=Path, help="a synced checkout of Aratako/Irodori-TTS-Server")
    parser.add_argument("--audio-dir", type=Path, help="write each voice's first sentences here, as the phone carries them")
    args = parser.parse_args()
    out_path, start_cache = args.out, args.cache
    sections = args.sections.split(",")
    start_cache.mkdir(parents=True, exist_ok=True)  # df in machine() needs it to exist

    emit(machine())
    emit({"stage": "plan", **{k: str(v) for k, v in vars(args).items() if k not in ("out", "cache", "speech", "audio_dir")}})
    if "llm" in sections:
        llm_section(args.llm.split(","), args.llm_rounds)
    stt = load_all("stt", args.stt.split(","), load_stt)
    if "stt" in sections:
        stt_section(stt, args.speech, (HERE / "reference.txt").read_text(), args.stt_rounds)
    judge = stt.get(args.stt.split(",")[0])
    for model_id in [m for m in stt if stt[m] is not judge]:
        del stt[model_id]
    if "tts" in sections:
        voices = load_all("tts", args.tts.split(","), lambda spec: load_tts(spec, args.irodori_server))
        tts_section(voices, args.tts_reps, judge, args.audio_dir)
    log("done")


start_cache = Path(".")

if __name__ == "__main__":
    main()
