"""Start the model gateway: fetch the weights, start Ollama, load the models, then serve.

The same script runs on Colab (colab/ops/remote_serve.py) and in the local GPU container
(compose.models.yml). Everything it downloads goes under MODEL_CACHE_DIR, so a second
start reuses it; an Ollama server that is already up is reused too.

    MODELS_API_KEY=... MODEL_CACHE_DIR=/models uv run python start.py

Env, defaulting to the milestone 2 picks (docs/milestone-2.md):
    MODELS_API_KEY   required; clients send it as `Authorization: Bearer ...`
    MODEL_CACHE_DIR  required; Hugging Face downloads go to hf/, Ollama models to ollama/
    STT_MODEL        faster-whisper model repo,    dropbox-dash/faster-whisper-large-v3-turbo
                     or third-intelligence/Haas-ja-v1.0
    LLM_MODEL        Ollama model                  gemma3:4b
    TTS_REPO         Style-Bert-VITS2 model repo   litagin/sbv2_koharune_ami
                     or an Irodori-TTS repo (Aratako/Irodori-TTS-v4.1-Small-MF), served by
                     Irodori-TTS-Server from IRODORI_SERVER_DIR (a checkout after `uv sync`)
    TTS_MODEL        model directory in TTS_REPO   koharune-ami
                     (for Irodori-TTS, the name clients send; its one voice is `agent`)
    PORT             8000
"""

import atexit
import copy
import json
import os
import subprocess
import sys
import time
from pathlib import Path

# Loads libcublas.so.12 from the nvidia wheels; ctranslate2 (faster-whisper) finds it only then.
import torch

import httpx
import numpy as np
import uvicorn
from huggingface_hub import snapshot_download

from gateway.app import TTS_SAMPLE_RATE, create_app, ollama_chat_body, wav_bytes
from gateway.engines import HaasSTT, IrodoriTTS, StyleBertVits2TTS, WhisperSTT

# The Hugging Face revisions measured in docs/milestone-2.md. Other repos load their latest.
REVISIONS = {
    "dropbox-dash/faster-whisper-large-v3-turbo": "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf",
    # docs/model-bench-g4.md
    "third-intelligence/Haas-ja-v1.0": "660728d39019e5e065046154beca44ac9a66a540",
    "Aratako/Irodori-TTS-v4.1-Small-MF": "ccc78f5d480b6e51b69b2d5042a14c4da04fea6e",
    "kotoba-tech/kotoba-whisper-v2.0-faster": "f44edd35eaeb2274e85ac7b31fb2c6f59ff1c4bc",
    "litagin/sbv2_koharune_ami": "7af50fba79c52110046679eb5a0c8895afc5c584",
    "litagin/style_bert_vits2_jvnv": "205830ca1d49e666ddfbf2a755f0108e9cade4dd",
    "ku-nlp/deberta-v2-large-japanese-char-wwm": "547b0e8b044fba3f9b84d0ab9f990440bd130c8b",
}
SBV2_BERT = "ku-nlp/deberta-v2-large-japanese-char-wwm"
IRODORI_URL = "http://127.0.0.1:8088"
# The Irodori voice is designed once from this caption, then every sentence copies the clip.
IRODORI_CAPTION = "落ち着いた、丁寧な話し方の若い女性。電話の受付担当。"
IRODORI_REFERENCE = "お電話ありがとうございます。担当の者が承ります。ご予約の変更やお問い合わせなど、どうぞお気軽にお申し付けください。"
OLLAMA_URL = "http://127.0.0.1:11434"
OLLAMA_ENV = {
    "OLLAMA_HOST": "127.0.0.1:11434",
    "OLLAMA_KEEP_ALIVE": "-1",
    "OLLAMA_NUM_PARALLEL": "1",
    "OLLAMA_CONTEXT_LENGTH": "4096",
}
WARMUP_TEXT = "お電話ありがとうございます。"
WARMUP_SYSTEM = "あなたは電話で応対する日本語の音声アシスタントです。短く丁寧に答えてください。"
WARMUP_TURNS = [
    ("もしもし、営業時間を教えてください。", "平日の午前9時から午後5時までです。"),
    ("土曜日は開いていますか。", "土曜日は午前中のみ営業しております。"),
    ("予約は必要ですか。それと駐車場はありますか。", "予約は不要です。駐車場は10台分ございます。"),
    ("最後に、住所と最寄り駅、それから電話での問い合わせ受付時間も教えてください。", "かしこまりました。"),
]
STARTED = time.monotonic()


def log(message: str) -> None:
    print(f"[start {time.monotonic() - STARTED:6.1f}s] {message}", flush=True)


def download(repo: str, cache: Path, patterns: list[str] | None = None) -> Path:
    revision = REVISIONS.get(repo)
    if revision is None:
        log(f"{repo}: no pinned revision, using the latest")
    path = snapshot_download(repo, revision=revision, cache_dir=cache / "hf", allow_patterns=patterns)
    return Path(path)


def load_stt(model_id: str, cache: Path) -> WhisperSTT | HaasSTT:
    if "Haas" in model_id:
        import haas_asr
        from omegaconf import open_dict

        nemo = next(download(model_id, cache, ["*.nemo"]).glob("*.nemo"))
        # The card's numbers are bfloat16; the T4 has no bfloat16, so it runs float16.
        dtype = torch.bfloat16 if torch.cuda.is_bf16_supported(including_emulation=False) else torch.float16
        model = haas_asr.load_model(nemo, dtype=dtype)
        # NeMo's CUDA-graph decoder replays into GPU memory it does not own: once another model
        # frees memory (torch.cuda.empty_cache), the next transcription is an illegal memory access.
        decoding = copy.deepcopy(model.cfg.decoding)
        with open_dict(decoding):
            decoding.greedy.use_cuda_graph_decoder = False
        model.change_decoding_strategy(decoding, verbose=False)
        stt = HaasSTT(model_id, model)
    else:
        from faster_whisper import WhisperModel

        path = download(model_id, cache)
        stt = WhisperSTT(model_id, WhisperModel(str(path), device="cuda", compute_type="float16"))
    stt.transcribe(wav_bytes(np.zeros(TTS_SAMPLE_RATE, dtype=np.int16)), "ja", None)
    return stt


def load_tts(repo: str, model_id: str, cache: Path) -> StyleBertVits2TTS | IrodoriTTS:
    if "Irodori-TTS" in repo:
        return load_irodori(repo, model_id, cache)
    from style_bert_vits2.constants import Languages
    from style_bert_vits2.nlp import bert_models
    from style_bert_vits2.tts_model import TTSModel

    bert = str(download(SBV2_BERT, cache, ["*.json", "vocab.txt", "model.safetensors"]))
    # transformers 5 loads this checkpoint as fp16, but the JP-Extra layers that read it are fp32.
    bert_models.load_model(Languages.JP, bert).float()
    bert_models.load_tokenizer(Languages.JP, bert)
    model_dir = download(repo, cache, [f"{model_id}/*"]) / model_id
    model = TTSModel(
        model_path=next(model_dir.glob("*.safetensors")),
        config_path=model_dir / "config.json",
        style_vec_path=model_dir / "style_vectors.npy",
        device="cuda",
    )
    model.load()
    tts = StyleBertVits2TTS(model_id, model)
    tts.synthesize(WARMUP_TEXT, tts.voices[0], 1.0)
    return tts


def load_irodori(repo: str, model_id: str, cache: Path) -> IrodoriTTS:
    server_dir = Path(os.environ.get("IRODORI_SERVER_DIR", "/nonexistent"))
    if not (server_dir / ".venv/bin/python").exists():
        sys.exit(f"TTS_REPO={repo} needs IRODORI_SERVER_DIR: an Aratako/Irodori-TTS-Server checkout after `uv sync`")
    voices = cache / "irodori-voices"
    voices.mkdir(parents=True, exist_ok=True)
    env = {
        **os.environ,
        # The server would download the repo's latest revision; hand it the pinned file instead.
        "IRODORI_CHECKPOINT": str(download(repo, cache, ["model.safetensors", "tokenizer/*"]) / "model.safetensors"),
        "IRODORI_PRELOAD": "true",
        "IRODORI_VOICES_DIR": str(voices),
        "IRODORI_DEFAULT_CHUNKING_ENABLED": "false",
        # shortcut: the server loads its codec (Aratako/Semantic-DACVAE-Japanese-32dim) unpinned, at
        # the latest revision; pin it if a new revision ever changes the voice.
        "HF_HUB_CACHE": str(cache / "hf"),
    }
    server = subprocess.Popen(
        [str(server_dir / ".venv/bin/python"), "-m", "irodori_openai_tts", "--host", "127.0.0.1", "--port", "8088"],
        cwd=server_dir, env=env,
    )
    atexit.register(server.terminate)
    client = httpx.Client(base_url=IRODORI_URL, timeout=httpx.Timeout(120, connect=5))
    deadline = time.monotonic() + 900
    while not answers(client, "/health"):
        if server.poll() is not None or time.monotonic() > deadline:
            sys.exit("Irodori-TTS-Server did not come up")
        time.sleep(2)
    tts = IrodoriTTS(model_id, client)
    (voices / f"{tts.voices[0]}.wav").write_bytes(tts.speech(IRODORI_REFERENCE, "none", 1.0, caption=IRODORI_CAPTION))
    tts.synthesize(WARMUP_TEXT, tts.voices[0], 1.0)
    return tts


def answers(client: httpx.Client, path: str) -> bool:
    try:
        return client.get(path).status_code == 200
    except httpx.TransportError:
        return False


def ollama_up() -> bool:
    try:
        return httpx.get(f"{OLLAMA_URL}/api/version", timeout=1).status_code == 200
    except httpx.TransportError:
        return False


def start_ollama(cache: Path) -> None:
    if ollama_up():
        log("Ollama is already running; reusing it")
        return
    # Keep the CUDA JIT cache with the models so a restart does not compile the kernels again.
    env = {
        **os.environ,
        **OLLAMA_ENV,
        "OLLAMA_MODELS": str(cache / "ollama"),
        "CUDA_CACHE_PATH": str(cache / "cuda"),
    }
    server = subprocess.Popen(["ollama", "serve"], env=env)
    atexit.register(server.terminate)
    deadline = time.monotonic() + 60
    while not ollama_up():
        if server.poll() is not None or time.monotonic() > deadline:
            sys.exit("ollama serve did not come up")
        time.sleep(0.5)


def pull_and_load_llm(model: str) -> None:
    shown = 0.0
    with httpx.stream("POST", f"{OLLAMA_URL}/api/pull", json={"model": model}, timeout=None) as response:
        for line in response.iter_lines():
            event = json.loads(line)
            if "error" in event:
                sys.exit(f"ollama pull {model}: {event['error']}")
            if time.monotonic() - shown > 5:
                done, total = event.get("completed"), event.get("total")
                progress = f" {done / total:.0%}" if done and total else ""
                log(f"ollama pull {model}: {event.get('status')}{progress}")
                shown = time.monotonic()
    # A request without a prompt only loads the model; keep_alive -1 keeps it in VRAM.
    httpx.post(f"{OLLAMA_URL}/api/generate", json={"model": model, "keep_alive": -1}, timeout=600).raise_for_status()
    warm_up_llm(model)


def warm_up_llm(model: str) -> None:
    """Run real chat turns before serving.

    Loading the weights is not enough: the first generations after a start took 12.9 s,
    2.9 s and 3.4 s on the 3060 until the GPU kernels for each prompt size were ready, so
    the first call missed its turn. Growing conversations cover the prompt sizes a call reaches.
    """
    messages = [{"role": "system", "content": WARMUP_SYSTEM}]
    for user, assistant in WARMUP_TURNS:
        messages.append({"role": "user", "content": user})
        started = time.monotonic()
        response = httpx.post(
            f"{OLLAMA_URL}/v1/chat/completions",
            json=ollama_chat_body({"model": model, "messages": messages, "max_tokens": 32}),
            timeout=600,
        )
        response.raise_for_status()
        log(f"LLM warm-up turn {len(messages) // 2}: {time.monotonic() - started:.2f}s")
        messages.append({"role": "assistant", "content": assistant})


def main() -> None:
    api_key = os.environ.get("MODELS_API_KEY", "")
    cache_dir = os.environ.get("MODEL_CACHE_DIR", "")
    if not api_key or not cache_dir:
        sys.exit("set MODELS_API_KEY and MODEL_CACHE_DIR")
    cache = Path(cache_dir)
    stt_model = os.environ.get("STT_MODEL", "dropbox-dash/faster-whisper-large-v3-turbo")
    llm_model = os.environ.get("LLM_MODEL", "gemma3:4b")
    tts_repo = os.environ.get("TTS_REPO", "litagin/sbv2_koharune_ami")
    tts_model = os.environ.get("TTS_MODEL", "koharune-ami")

    start_ollama(cache)
    log(f"LLM {llm_model}")
    pull_and_load_llm(llm_model)
    log(f"STT {stt_model}")
    stt = load_stt(stt_model, cache)
    log(f"TTS {tts_repo}/{tts_model}")
    tts = load_tts(tts_repo, tts_model, cache)
    log(f"models loaded; voices: {', '.join(tts.voices)}")

    ollama = httpx.AsyncClient(base_url=OLLAMA_URL, timeout=httpx.Timeout(120, connect=5))
    app = create_app(api_key=api_key, stt=stt, tts=tts, llm_model=llm_model, ollama=ollama)
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))


if __name__ == "__main__":
    main()
