# モデルの再選定と G4 の評価（2026 年 11 月）

## 目的

1. 2026 年 11 月の時点で選べる最良の STT・LLM・TTS を、役割ごとに 2〜4 つ選んで測る。今の本番の組み合わせ（large-v3-turbo + gemma3:4b + Style-Bert-VITS2 koharune-ami）は、比べるための基準として 1 行だけ残す。
2. Colab の G4 ランタイムで何が動き、T4 から移る価値があるかを決める。

条件は milestone 2 と同じ。日本語の電話応対で、モデルは VM の上で自分たちで動かす（実行時に外部の SaaS を使わない）。gateway の STT と TTS、Ollama、livekit-server、agent、bridge が 1 台の VM に同居する。

## 結論

- **T4 のままでも、モデルを替える価値がある。** STT を Haas-ja-v1.0 に、LLM を gemma4:e4b にすると、STT は 1 発話 0.347 秒から 0.186 秒に縮み、CER は 16.1% から 5.9% に下がる。LLM は最初の文が約 0.09 秒遅くなるが、天気を作らず、聞き取れない発話を聞き返し、穴埋めを残さない。TTS は Style-Bert-VITS2 のまま。合計の VRAM は約 7.9 GB で T4 に収まる（推定）。
- **G4 に移る価値は、今の材料では見えない。** 推奨する 2 つの組み合わせは、どちらも T4 に収まる（約 7.9 GB と約 11.4 GB、推定）。G4 でしか載らない大きな LLM（gemma4:26b-a4b、gemma4:31b、qwen3.6:35b-a3b）は、3060 で応答の中身を読んだ限り、電話応対として e4b より良いとは言えない。G4 の CU/時は T4 の約 7 倍（第三者の値、未計測）。G4 で各モデルがどれだけ速くなるかは測れていないので、利用者の E2E で T4 の遅れが許せないとわかったときに、G4 を測り直す。
- **G4 は今日は確保できなかった。** 2026-11-30 の 13:00〜17:11 に 16 回試し、すべて `503 Service Unavailable` で、CU はかかっていない。G4 の仕様、CU/時、G4 での速さはどれも未計測。
- 使った CU は 1.30（T4 の bench 2 回。残高 593.37 → 592.07）。上限の 40 を大きく下回る。

## G4 ランタイム

| 項目 | 値 | 出典 |
|---|---|---|
| GPU | NVIDIA RTX PRO 6000 Blackwell、VRAM 約 96 GB | 第三者のブログ（[McCormick, Colab GPUs Features & Pricing](https://mccormickml.com/2024/04/23/colab-gpus-features-and-pricing/)、2026 年 3 月更新）と、Google Cloud の G4 VM の発表（[Google Cloud blog](https://cloud.google.com/blog/products/compute/g4-vms-powered-by-nvidia-rtx-6000-blackwell-gpus-are-ga)）。**未計測** |
| CU/時 | 8.71（T4 は 1.19） | 同じブログ、2026-03-10 時点。**未計測**。この T4 は `colab usage` で 1.24 だった |
| compute capability | 12.0（sm_120） | Blackwell の仕様。cu126 版の torch（sm_90 まで、PTX なし）では動かないので、G4 では cu130 版を入れる |

G4 を確保しようとした記録（2026-11-30、JST）。503 は 1 回あたり約 3 分で返り、CU はかからない。

| 時刻 | 方法 | 結果 |
|---|---|---|
| 13:00〜13:20 ごろ（3 回） | `colab new --gpu G4`（仕様を調べるプローブ） | 3 回とも 503 |
| 14:43、14:56 | `ops.py bench --gpu G4`（5 分おきに繰り返すスクリプト） | 503 |
| 14:51、15:05〜15:40（9 回） | 同上 | T4 の bench が動いていたので、始めずに終わった |
| 15:45〜17:08（11 回、約 8 分おき） | 同上 | 11 回とも 503 |

T4 も 14:50〜15:00 の 2 回は 503 で、15:05 に確保できた。最後の試行のあとの `colab sessions` は空（17:11）。

## 候補の調査

調査日は 2026-11-30。公開日は Hugging Face のリポジトリ作成日（`/api/models` の `createdAt`）で、モデルカードに日付があればそれも書いた。日本語の数値は、出典がモデルの作者自身のものか第三者のものかを分けて書く。

### STT

| モデル | 公開 | ライセンス | 規模 | 日本語の根拠 | 判断 |
|---|---|---|---|---|---|
| large-v3-turbo（`dropbox-dash/faster-whisper-large-v3-turbo`） | 2024-10-01 | MIT | 809M | milestone 2 の採用 | **基準行**（本番の構成） |
| [Haas-ja-v1.0](https://huggingface.co/third-intelligence/Haas-ja-v1.0)（Third Intelligence） | 2026-10-08 | Apache-2.0 | 615.8M。FastConformer + TDT（NeMo） | asr-ja-bench v1.1（JSUT、JVNV、TEDxJP-10K、FLEURS、SpeechBSD）の重み付き CER strict 6.12%。公開モデルで最良、Whisper large-v3 と Nemotron 3.5 Transcribe より 15〜17 倍速いとする（作者の自己申告） | 測る。gateway で `STT_MODEL` として選べるようにした |
| [Qwen3-ASR-1.7B](https://huggingface.co/Qwen/Qwen3-ASR-1.7B-hf)（transformers 版 `-hf`） | 2026-01-28（`-hf` は 2026-06-26） | Apache-2.0 | 1.7B。音声エンコーダー + LLM デコーダー | 公式の日本語 CER はない。派生モデル [Ruby-ASR-1.7B](https://huggingface.co/hshispeech/Ruby-ASR-1.7B) の表で、基底モデルの CER 10.78%（第三者） | 測る（LLM 型 ASR の代表） |
| [Nemotron 3.5 Transcribe 30B-A4B](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Transcribe-30B-A4B) | 2026-10-07（カードの公開日は 2026-10-28） | OpenMDW-1.1（商用可） | 34B（活性 4.3B） | FLEURS ja CER 4.42%、CoVoST2 10.61%（作者） | 見送り。bf16 の重みだけで約 68GB（推定）で、G4 の 96GB でも LLM と TTS を同居させる余地が小さく、T4 には載らない。transformers を main から入れる必要がある。Haas のカードは、Haas がこれより正確で 15〜17 倍速いとする |
| [Cohere Transcribe 03-2026](https://huggingface.co/CohereLabs/cohere-transcribe-03-2026) | 2026-03-24 | Apache-2.0（ゲート付き） | 2B | 日本語で Qwen3-ASR-1.7B に 70%、Whisper large-v3 に 66% の勝率（人の評価で CER ではない。[作者のブログ](https://huggingface.co/blog/CohereLabs/cohere-transcribe-03-2026-release)） | 見送り。重みの取得に、利用者の Hugging Face アカウントで規約への同意が要る |
| [Granite Speech 5.0 2B](https://huggingface.co/ibm-granite/granite-speech-5.0-2b) | 2026-10-07（カードは 2026-10-20） | Apache-2.0 | 2B | 日本語の数値は公表なし | 見送り。日本語の根拠がなく、torchaudio が要る（torch 2.14 に合う torchaudio がない） |
| [Nemotron 3.5 ASR Streaming 0.6B](https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b) | 2026-05-15 | OpenMDW-1.1 | 0.6B | FLEURS ja CER 11.5〜13.9%（チャンク長による。作者） | 見送り。agent は VAD で切った発話をまとめて送るので、ストリーミングの利点がない。FLEURS の値も Transcribe より大きく劣る |

### LLM

Ollama の Q4_K_M。日本語の指標は [Swallow LLM Leaderboard](https://swallow-llm.github.io/leaderboard/index-post.en.html)（post-trained の表、2026-11-30 に参照）の日本語平均 / 日本語 MT-Bench。

| モデル | 公開 | ライセンス | 規模 | Swallow（日本語平均 / MT-Bench） | 判断 |
|---|---|---|---|---|---|
| gemma3:4b | 2025-02-20 | Gemma Terms of Use | 3.9B | — | **基準行** |
| gemma4:e4b | 2026-03-02 | Apache-2.0 | 8.0B（実効 4B） | 0.484 / 0.758 | 測る（T4 に同居できる） |
| gemma4:12b | 2026-05-23 | Apache-2.0 | 12B | 未掲載 | 測る（T4 に同居できる最大） |
| gemma4:26b-a4b | 2026-03-11 | Apache-2.0 | 25.8B（活性 4B の MoE） | 0.646 / 0.806（公開モデルで 2 位） | 測る（G4） |
| gemma4:31b | 2026-03-11 | Apache-2.0 | 31.3B | 0.675 / 0.815（公開モデルで 1 位） | 測る（G4） |
| qwen3.6:35b-a3b | 2026-04-15 | Apache-2.0 | 35B（活性 3B の MoE） | 未掲載（前の世代の Qwen3.5-35B-A3B は 0.604 / 0.760） | 測る（G4） |

見送ったもの:

- qwen3.8:27b（2026-08-05、Apache-2.0）: 未掲載。前の世代の Qwen3.5-27B（0.621 / 0.784）は Gemma 4 26B-A4B より下で、密な 27B は MoE より 1 トークンが重い。Qwen は qwen3.6:35b-a3b の 1 つで代表させた。
- gpt-oss-20b / 120b、GPT-OSS-Swallow: 思考の強さを low / medium / high から選ぶだけで、思考を切れない。日本語平均も 0.521〜0.600。
- Qwen3.5-122B-A10B（0.640 / 0.778）: Q4 でも重みが約 69GB（推定）で、G4 で STT と TTS を同居させると余裕がない。Gemma 4 26B-A4B より日本語平均が低い。
- Qwen3.8-Flash-Next: 総パラメータ 125B（埋め込みを含め 180B）。
- llm-jp-4（思考のみ、0.471）、NVIDIA-Nemotron-Nano-9B-v2-Japanese（0.503）、ELYZA-*-32B（0.44 前後）、Qwen3-Swallow（0.555 以下）: Gemma 4 より低い。
- Ollama の `nvfp4` / `mxfp8` タグ: Ollama のページで MLX 用と表示され、CUDA で動くか確かめられなかった。

### TTS

| モデル | 公開 | ライセンス | 規模 | 日本語の根拠 | 判断 |
|---|---|---|---|---|---|
| Style-Bert-VITS2 JP-Extra + koharune-ami | 2024-05-26 | ライブラリ AGPL-3.0、声はあみたろの声素材工房の規約（milestone 2 を参照） | 約 0.1B + BERT 0.3B | milestone 2 で電話回線を通したかな CER 0% | **基準行** |
| [Irodori-TTS-v4.1-Small-MF](https://huggingface.co/Aratako/Irodori-TTS-v4.1-Small-MF) | 2026-09-12 | MIT、ただし倫理上の制限つき（本人の同意のない声の複製、なりすまし、ディープフェイクの禁止） | 0.8B（fp32）。Rectified Flow DiT を MeanFlow で 4 ステップに蒸留 | JSUT sentence かな CER 3.78%（4 ステップ）、元の 40 ステップは 3.43%（作者） | 測る。[Irodori-TTS-Server](https://github.com/Aratako/Irodori-TTS-Server)（OpenAI 互換、MIT）で動かす。gateway でも `TTS_REPO` で選べるようにした |
| [Supertonic 3](https://huggingface.co/Supertone/supertonic-3) | 2026-05-06 | **BigScience OpenRAIL-M**（商用可。ただし Attachment A の用途制限に従う） | 99M。ONNX Runtime で CPU で動く | 日本語の数値は公表なし（31 言語の 1 つ） | 測る（GPU を使わないので同居に有利） |

見送ったもの:

- Qwen3-TTS-12Hz（0.6B / 1.7B CustomVoice、2026-01-21、Apache-2.0）: 3060 で測ると RTF 0.85〜1.09（transformers 版で、ストリーミングなし）。1 文の合成に音声と同じくらいの時間がかかり、電話の応答に間に合わない。日本語話者のプリセットは Ono_Anna の 1 人だけ。
- Irodori-TTS-v4.1-Small の 40 ステップ版: 3060 で 7.6 秒の音声に 2.3 秒（RTF 0.30）。MF 版の約 5 倍遅い。
- Irodori-TTS-v4-Large（2026-09-27）: 3.29B、fp32 で 13.2GB と重い。ライセンスも Gemma Terms of Use。
- CosyVoice 3（Fun-CosyVoice3-0.5B-2512、2025-12-11、Apache-2.0）: 声は参照音声の複製だけで、既製の日本語の声がない。
- **sarashina2.2-tts（2026-04-16）: 非商用ライセンス。** 電話応対の業務利用には使えないと判断し、測らなかった。声も参照音声の複製だけ。
- Kokoro-82M: milestone 2 で測った旧世代。日本語が弱い。

## 計測の方法

計測は `colab/bench/bench.py` が行い、`colab/ops/ops.py bench` が Colab の VM の上で走らせる。

```sh
cd colab/ops
uv run python ops.py bench --gpu G4 --out g4.jsonl --max-cu 30 --ttl-minutes 240 -- --llm gemma3:4b,gemma4:e4b,gemma4:12b,gemma4:26b-a4b,gemma4:31b,qwen3.6:35b-a3b
uv run python ops.py bench --gpu T4 --out t4.jsonl            # 引数なしは 3 つの節すべてと既定の候補
cd ../bench && uv run python summarize.py ../ops/g4.jsonl ../ops/t4.jsonl   # 表にする
```

- `ops.py bench` は、専用の VM（`pva-bench`）を作り、`colab/gateway`、`colab/bench`、`tools/fetch_speech.py` を送り、Ollama（0.40.17）、uv、bench の venv、Irodori-TTS-Server（コミット固定）を入れてから bench を走らせる。torch は T4 では cu126 版、G4 では cu130 版（Blackwell の sm_120 を含む）を入れる（`ops.py` の `TORCH_GROUP`）。
- 計測値は 1 件ずつ JSON の行として exec の出力に流れ、ローカルの `--out` に追記される。VM は、成功しても失敗しても `finally` で止め、`colab sessions` が空になるまで待ってから、使った CU を表示する。VM 自身も TTL で止まる。`--max-cu` は、VM の CU/時から TTL を縮める。
- モデルは gateway と同じコードで読み込む（`colab/gateway/start.py` と `gateway/engines.py`）。Haas と Irodori-TTS は今回 gateway に入れた。gateway に入れなかった候補（Qwen3-ASR、Supertonic）は `colab/bench/engines.py` が同じ 2 つの型（STT と TTS）で包む。

### STT

milestone 2 と同じ。LibriVox「グッド・バイ」第 1 章を 8kHz μ-law に通し、silero VAD（無音 0.55 秒で区切り、前後に 0.3 秒の余白）で 45 発話に切り、口上を除く 39 発話（197.2 秒）を 1 発話ずつ書き起こす。CER は句読点と空白を除いた文字誤り率、かな CER は両方を pyopenjtalk で読みがなにしてから比べたもの。

- 再現の確認: 基準の large-v3-turbo は、T4 の 1 回目の実行（gateway の音声の読み込みを替える前）で CER 16.1%、かな CER 5.4% で、milestone 2 の値と一致した。替えた後は 16.1% と 5.7%（「見つかった問題」の 1）。
- 3 つのモデルを読み込んだまま、最初の 3 発話を計測せずに通してから、1 巡（39 発話）ずつ順番に 3 巡回す。
- **最初の巡が電話に近い。** 2 巡目以降は同じ長さの発話を繰り返すので、入力の長さごとに準備が要るモデルは、2 巡目から速く見える（下の「見つかった問題」の 2）。通話では毎回長さが違う。

### LLM

milestone 2 と同じ 6 つの問い合わせを、agent と同じシステムプロンプトと挨拶のあとに送る（bench のテストで agent の定数と同じことを確かめる）。gateway と同じ Ollama の環境（`OLLAMA_CONTEXT_LENGTH=4096` など）と要求本文（思考は切る）を使い、Ollama の既定のタグ（Q4_K_M）を使う。

- 1 巡は 6 問 × 2 回。候補は基準の gemma3:4b と交互に 3 巡回す（候補 36 応答、基準は候補ごとに 36 応答）。基準の値が組ごとにずれれば、計測中の機械の揺れが分かる。
- 「最初の文まで」は、句点か疑問符が初めて出るまでの時間。agent の TTS は 1 文ずつ合成するので、最初の音声はここから始まる。
- 応答の問題は、TTS がそのまま読むと困るものを数える: Markdown や絵文字、「[…]」の穴埋め、文中の改行、2 文字以上のラテン文字、ハングル。内容（事実を作る、できないことを約束する）は、保存した応答を読んで判断した。
- 候補は計測のあと削除し、ディスクには 2 つ（基準と候補）までしか置かない。

### TTS

agent が合成する 8 文（挨拶の 3 文と、LLM の応答に近い 5 文）を、各声で 3 回ずつ合成する（各 24 回）。声は 1 回ごとに交互に回す。gateway は 1 文を合成し終えてから返すので、合成時間がそのまま最初の音声までの時間になる。

- 明瞭さ: 1 回目の 8 文を電話回線（8kHz μ-law）に通し、1 つ目の STT（large-v3-turbo）で書き起こしたかな CER。milestone 2 と同じ判定役にした。
- 先頭の無音: RMS 300 を超える最初の 20ms フレームまで（E2E と同じ判定）。音が聞こえ始めるのは「合成時間 + 先頭の無音」。
- Irodori は声の参照音声を 1 本作り（キャプション「落ち着いた、丁寧な話し方の若い女性。電話の受付担当。」、seed 固定）、それを声として使う。Supertonic は CPU（ONNX Runtime）で動く F1 の声。

### VRAM

各モデルを読み込む前と後の `nvidia-smi` の使用量の差。LLM は、ほかのモデルを Ollama から降ろし、Ollama の runner が GPU を離れるまで待ってから測る（Ollama の `/api/ps` は Gemma 4 の分を小さく報告する。gemma4:e4b で 375 MiB）。STT と TTS は、LLM を降ろしたあとに順に読み込んで測る。

### 実測と推定

表の値はすべて実測。推定は文中で「推定」と書いた。どの値も、その GPU、その版（torch 2.14.1、CTranslate2 4.9.1、Ollama 0.40.17）でのもので、ほかの GPU では測り直す必要がある。

## 結果

### T4（Colab、今の本番の GPU）

Tesla T4 15360 MiB、ドライバー 580.82.07、vCPU 2（Xeon 2.00GHz）、RAM 12.7 GiB、ディスク 236 GB。torch 2.14.1+cu126。1.24 CU/時（`colab usage` の実測）。下表は修正後のコードでの 2 回目の実行（2026-11-30 15:05〜15:41、0.71 CU）。

**STT**（39 発話 × 3 巡）

| モデル | VRAM | CER | かな CER | 1 発話の処理時間 中央値（範囲） | p90 | 巡ごとの中央値 |
|---|---|---|---|---|---|---|
| large-v3-turbo（基準） | 1796 MiB | 16.1% | 5.7% | 0.347 秒（0.296〜0.575） | 0.459 | 0.342, 0.344, 0.355 |
| **Haas-ja-v1.0**（float16） | 1466 MiB | **5.9%** | **3.0%** | **0.186 秒**（0.111〜0.639） | 0.398 | 0.197, 0.176, 0.181 |
| Qwen3-ASR-1.7B（float16） | 3670 MiB | 20.8% | 6.6% | 0.898 秒（0.221〜4.279） | 1.991 | 0.768, 1.029, 0.979 |

- turbo は、修正前（1 回目の実行）の 0.908 秒から 0.347 秒になった（「見つかった問題」の 1）。milestone 2 の Colab の E2E で gateway の STT が 0.704 秒だったうちの約 0.5 秒は、これだったと推定する。
- Haas は修正前の 1 巡目が 0.984 秒（初めての長さ）、修正後は 1 巡目から 0.197 秒。3060（0.060 秒）より遅いのは、CUDA グラフなしのデコードが 1 トークンごとに Python を回し、T4 の VM の CPU が遅いためと推定する（未計測）。
- Qwen3-ASR は精度でも速さでも turbo に及ばない。長い発話で生成が長くなり、p90 が 2 秒になる。
- E2E の発話（正解「紋服の初老の大男は、文士。」）は、3 巡とも turbo が「門復の書楼の大男は文子。」、Haas が「門腹の、初老の大男は、文士。」、Qwen3-ASR が「門部の書郎の男は分子。」（E2E の内容チェックの「大男」を落とす）。

**LLM**（6 問 × 2 回 × 3 巡、基準と交互）

| モデル | VRAM | 最初のトークン 中央値（範囲） | 最初の文 中央値（範囲） | 全体 中央値 | 長さ 中央値 | tok/s | 読み上げで困る応答 |
|---|---|---|---|---|---|---|---|
| gemma3:4b（基準） | 3769 MiB | 0.086 秒（0.071〜0.106） | 0.167 秒（0.132〜0.438） | 0.319 秒 | 28 文字 | 63 | 72 応答中 10 に「[ウェブサイトのURL]」の穴埋め |
| **gemma4:e4b** | 4800 MiB | 0.090 秒（0.070〜0.115） | 0.255 秒（0.128〜0.647） | 0.542 秒 | 39 文字 | 49 | なし（36 応答） |
| gemma4:12b | 8590 MiB | 0.234 秒（0.220〜0.255） | 0.603 秒（0.323〜1.377） | 1.442 秒 | 54 文字 | 23 | 文中の改行 1（36 応答） |

基準の最初の文は、e4b と組んだ回で 0.191 秒、12b と組んだ回で 0.165 秒。機械の揺れはこの程度。1 回目の実行（修正前のコード、LLM の経路は同じ）でも e4b 0.261 秒、12b 0.536 秒で、順位は同じだった。

**TTS**（8 文 × 3 回）

| 声 | VRAM | 合成時間 中央値（範囲） | RTF | 先頭の無音 | 音が出るまで（合成 + 無音） | 明瞭さ（かな CER） |
|---|---|---|---|---|---|---|
| Style-Bert-VITS2 koharune-ami（基準） | 1646 MiB | 0.244 秒（0.185〜0.675） | 0.096 | 0.27 秒 | 約 0.51 秒 | 0.0% |
| Irodori-TTS-v4.1-Small-MF | 5172 MiB | 0.643 秒（0.563〜0.924） | 0.211 | 0.04 秒 | 約 0.68 秒 | 3.8% |
| Supertonic 3 F1（CPU） | 0 | 1.688 秒（1.089〜4.487） | 0.627 | 0.39 秒 | 約 2.1 秒 | 0.0% |

- Supertonic は CPU で動くので、T4 の VM の 2 vCPU では 1 文に 1.7 秒かかる。電話には間に合わない。
- Irodori の誤りは、T4 でも 3060 でも短い「かしこまりました。」の 1 文だけだった。T4 では「ラストマスター」、3060 では「ありがとうございました。」と書き起こされた。ほかの 7 文は正しい。短い文で声が崩れるのか、判定役の STT の誤りなのかは、試聴で確かめる必要がある。電話回線を通した試聴用の wav（3060、8 文 × 3 声）と生の計測値は、git 管理外の `.local/samples/model-bench-g4/` に置いた。

### RTX 3060（ローカル、参考）

WSL2 上の RTX 3060 12GB（bfloat16 が使える）、16 vCPU。G4 が使えない間の参考値で、T4 とも G4 とも違う。STT と TTS は修正後のコード（Irodori だけは gateway に移す前の同じ経路の値）、LLM は修正前のコードの実行（LLM の経路は同じ。VRAM は Ollama の報告しかないので省いた）。

| STT | VRAM | CER | かな CER | 1 発話 中央値（範囲） | p90 |
|---|---|---|---|---|---|
| large-v3-turbo（基準） | 2200 MiB | 16.0% | 5.6% | 0.293 秒（0.257〜0.452） | 0.367 |
| Haas-ja-v1.0（bfloat16） | 1474 MiB | 5.7% | 3.0% | 0.060 秒（0.036〜0.193） | 0.125 |
| Qwen3-ASR-1.7B（bfloat16） | 3670 MiB | 21.1% | 6.7% | 0.316 秒（0.087〜1.418） | 0.841 |

| LLM | 最初のトークン 中央値（範囲） | 最初の文 中央値（範囲） | 長さ | tok/s | 読み上げで困る応答 |
|---|---|---|---|---|---|
| gemma3:4b（基準） | 0.048 秒（0.046〜0.203） | 0.117 秒（0.082〜0.274） | 28 文字 | 99 | 72 応答中、穴埋め 7、Markdown 1、改行 1 |
| gemma4:e4b | 0.049 秒（0.045〜0.056） | 0.123 秒（0.071〜0.328） | 44 文字 | 92 | ラテン文字 1（36 応答） |
| gemma4:12b | 0.119 秒（0.115〜0.174） | 0.241 秒（0.161〜0.623） | 51 文字 | 51 | 改行 2（36 応答） |

| TTS | VRAM | 合成時間 中央値（範囲） | RTF | 先頭の無音 | かな CER |
|---|---|---|---|---|---|
| Style-Bert-VITS2 koharune-ami（基準） | 1622 MiB | 0.100 秒（0.074〜0.283） | 0.037 | 0.26 秒 | 0.0% |
| Irodori-TTS-v4.1-Small-MF | 5411 MiB | 0.348 秒（0.305〜0.481） | 0.114 | 0.04 秒 | 4.4% |
| Supertonic 3 F1（CPU 16 vCPU） | 0 | 0.459 秒（0.324〜0.851） | 0.172 | 0.37 秒 | 0.0% |

### 応答の中身（保存した応答を読んだもの）

| モデル | 天気（答えられない問い） | 聞き取れない発話（「門復の書楼の大男は文子。」） | ほか |
|---|---|---|---|
| gemma3:4b | 毎回「明日は晴れで、最高気温は25度です。」と作る | 「承知いたしました。」と分かったふりをする | 料金の問いで「[ウェブサイトのURL]」を残す |
| gemma4:e4b | 「天気予報を提供することはできません」と断る | 「もう少し詳しくお伺いできますでしょうか？」と聞き返す | 予約の変更で名前と予約内容を尋ねる。料金は何の料金かを尋ねる |
| gemma4:12b | 断る（長い） | 「正しく聞き取れませんでした。もう一度…」と聞き返す | 「電波の状態が悪いため」と原因を作る。「確認いたしますので、少々お待ちください」とできない作業を約束する |
| gemma4:26b-a4b（3060、CPU 併用、内容だけ） | 断る | 聞き返す | 12b と同じく「少々お待ちいただけますでしょうか」と約束し、「主に3つのプランをご用意」と作る。改行が入る |
| gemma4:31b（同上） | 「お住まいの地域を教えて」と、答えられるかのように聞き返す | 聞き返す（「聞き取りませんでした」と語の誤りが 1 回） | 予約を「変更させていただきます。少々お待ちください」と、できない変更を引き受ける |
| qwen3.6:35b-a3b（同上） | 地域を尋ねる | 「『門復の書楼』という作品」と書き起こしをそのまま解釈する。「記録させていただきます」と答える回もある | 「平熱は月曜日から金曜日」（平日の誤り）。Markdown と改行が入る。日本語の電話応対は Gemma 4 より不自然 |

どのモデルも営業時間（システムプロンプトにない）は作る。これはプロンプトの問題で、milestone 2 と同じく agent のプロンプトは変えていない。

## 計測で見つかった問題と修正

1. **faster-whisper の音声の読み込みが、STT を遅くしていた（修正済み）。** gateway は agent の WAV を `decode_audio` に渡していたが、`decode_audio` は呼ばれるたびに `gc.collect()` を走らせる。その時間はプロセスの Python オブジェクトの数に比例する。turbo だけのプロセスでは 6 ms、turbo と Style-Bert-VITS2 を持つ gateway では約 73 ms、NeMo を import したプロセスでは 118〜160 ms だった（3060 で実測）。milestone 2 で gateway の STT（0.39〜0.41 秒）が試作（0.316 秒）より遅かった差は、これで説明できる。gateway は WAV を自分で 16kHz の float32 にしてから渡すようにした（`gateway/engines.py` の `pcm16k`）。bench の中（NeMo を import したプロセス）の turbo は、3060 で 1 発話 0.585 秒から 0.295 秒、T4 で 0.908 秒から 0.347 秒になった。NeMo のない gateway での効果は、3060 で約 0.07 秒（実測した gc の時間）、T4 ではそれより大きい（CPU が遅いため、推定）。リサンプラーが PyAV から soxr に変わったので、CER が 16.1% から 16.0%、かな CER が 5.4% から 5.6% に動いた。
2. **Haas は float16（T4）で、初めての長さの発話ごとに 0.3〜1 秒余計にかかっていた（修正済み）。** cuDNN が float16 の畳み込みで、入力の長さごとに実行計画を作るため。T4 の 1 巡目（初めての長さ）は中央値 0.984 秒、同じ発話を繰り返した 2・3 巡目は 0.073 秒と 0.080 秒だった。3060 で float16 にすると同じことが起き（初めての長さで 0.16〜0.60 秒）、cuDNN を切ると消えた（0.022〜0.041 秒）。bfloat16 では起きない。gateway は Haas の呼び出しの間だけ cuDNN を切る。
3. **Haas は、ほかのモデルが GPU のメモリを解放したあと、不正なメモリアクセスでプロセスごと落ちることがあった（修正済み）。** NeMo の TDT デコーダーは既定で、デコードのループ全体を CUDA グラフにして再生する。そのグラフが、グラフの外で確保されたメモリを指している。3060 で、Haas を読み込んでから GPU のメモリを確保して解放し（`torch.cuda.empty_cache()`）、次に書き起こすと、毎回 `illegal memory access` で落ちた（2 回中 2 回）。bench でも、Haas のあとに Qwen3-ASR を読み込んだ回で 1 度落ちた。CUDA グラフを切ると、同じ操作を 3 巡しても書き起こしは変わらず、落ちない。gateway は CUDA グラフを切る。グラフが指す先がほかのテンソルに再利用されれば、落ちずにそのテンソルを書き換えることもありうる（推定）ので、速さより優先した。2 と 3 の修正で、3060 の bench の Haas は 1 発話の中央値 0.028 秒から 0.060 秒、p90 は 0.037 秒から 0.125 秒になった。精度は変わらない。
4. **新しい T4 の VM で、bench の Style-Bert-VITS2 が読み込みに失敗した（対策済み、原因は未確定）。** `Unexpected phone: deNwa`。カタカナを音素に分ける関数が、音素の間の空白を失っていた。ローカルでも 1 度起き、そのときは venv を作り直すと消えた。キャッシュされたバイトコードを使わずに読み込むと正しく動いたので、バイトコードを疑っている。Colab で venv を作るときに、Dockerfile（`UV_COMPILE_BYTECODE=1`）と同じくバイトコードを先に作るようにした（`uv sync --compile-bytecode`）。gateway の Docker イメージはもともとこうしている。その後の新しい T4 の VM（2 回目の実行）では読み込めた（1 回だけの確認）。

## ライセンス

milestone 2 の表に加わるもの。用途は同じく、電話応対エージェントのサーバーとして、モデルを自分たちで動かすこと（配布はしない）。

| 対象 | ライセンス | この用途での注意 |
|---|---|---|
| Haas-ja-v1.0、haas-asr | Apache-2.0 | なし |
| NeMo（haas-asr が使う） | Apache-2.0 | なし |
| Gemma 4（e4b、12b、26b-a4b、31b） | Apache-2.0 | なし（Gemma 3 までの Gemma Terms of Use ではない） |
| Qwen3.6-35B-A3B | Apache-2.0 | なし |
| Qwen3-ASR-1.7B（不採用） | Apache-2.0 | なし |
| Irodori-TTS-v4.1-Small-MF、Irodori-TTS-Server | MIT。ただしモデルカードに倫理上の制限（本人の同意のない声の複製、なりすまし、ディープフェイクの禁止） | 声はキャプションから作った架空の声で、実在の人の声を複製しない。参照音声に実在の人の録音を使う場合は本人の同意が要る |
| Irodori の codec（Aratako/Semantic-DACVAE-Japanese-32dim） | MIT | なし |
| **Supertonic 3（不採用）** | **BigScience OpenRAIL-M** | 商用利用はできるが、Attachment A の用途制限に従い、利用者にも同じ制限を課す必要がある |
| **sarashina2.2-tts（測っていない）** | **非商用** | 業務の電話応対には使えない |

## 同居の VRAM（推定）

各モデルを単独で読み込んだときの `nvidia-smi` の差の合計（T4 の実測値から）。プロセスごとの CUDA コンテキストの数え方で数百 MiB ずれうるので推定とする。livekit-server、agent、bridge は GPU を使わない。

| 組み合わせ（T4） | STT | LLM | TTS | 合計 | T4（15360 MiB）に |
|---|---|---|---|---|---|
| 今の本番 | turbo 1796 | gemma3:4b 3769 | SBV2 1646 | 約 7.2 GB | 収まる |
| 推奨 1 | Haas 1466 | gemma4:e4b 4800 | SBV2 1646 | 約 7.9 GB | 収まる |
| 推奨 2 | Haas 1466 | gemma4:e4b 4800 | Irodori 5172 | 約 11.4 GB | 収まる（残り約 3.9 GB） |
| 参考 | Haas 1466 | gemma4:12b 8590 | SBV2 1646 | 約 11.7 GB | 収まる |
| 参考 | Haas 1466 | gemma4:12b 8590 | Irodori 5172 | 約 15.2 GB | 収まらない |

## 推奨する組み合わせ

電話の経路での確認（利用者が行う E2E）に回す候補。値は T4 の実測。

| | STT | LLM | TTS | 話し終わりから音が出るまでの差（基準比、推定） | VRAM（推定） |
|---|---|---|---|---|---|
| **1（第一候補）** | Haas-ja-v1.0 | gemma4:e4b | Style-Bert-VITS2 koharune-ami | 約 −0.07 秒（STT −0.16、LLM の最初の文 +0.09） | 約 7.9 GB |
| **2（声の自然さを聴く）** | Haas-ja-v1.0 | gemma4:e4b | Irodori-TTS-v4.1-Small-MF | 約 +0.10 秒（1 に比べ、音が出るまで +0.17） | 約 11.4 GB |
| 基準（今の本番） | large-v3-turbo | gemma3:4b | Style-Bert-VITS2 koharune-ami | 0 | 約 7.2 GB |

- 1 は、速さを保ったまま、書き起こしの誤りと LLM の困る応答を大きく減らす。T4 で動く。
- 2 は、合成の新しい世代の声。明瞭さ（かな CER 3.8%、短い 1 文の誤り）と速さでは Style-Bert-VITS2 に劣る。自然さは数値にしていないので、電話で聴いて決める。
- gemma4:12b は、応答の中身が e4b より良いとは言えず（原因を作る、できない作業を約束する）、最初の文が 0.35 秒遅く、VRAM が 2 倍なので推奨しない。
- G4 でしか載らない LLM（gemma4:26b-a4b、gemma4:31b、qwen3.6:35b-a3b）の速さは、G4 を確保できず測れていない。3060 で CPU を併用して中身だけ見た（各 24 応答）限りでは、どれも e4b より電話応対として良いとは言えない。26b-a4b と 31b は 12b と同じく、できない作業を引き受ける。qwen3.6:35b-a3b は日本語の誤りが目立つ。今のシステムプロンプトでは、大きいモデルの利点は出ていない。

環境変数（`ops.py up` / `ops.py e2e` に渡す。書かないものは今の既定値）:

```sh
# 1
STT_MODEL=third-intelligence/Haas-ja-v1.0 LLM_MODEL=gemma4:e4b \
TTS_REPO=litagin/sbv2_koharune_ami TTS_MODEL=koharune-ami TTS_VOICE=Neutral

# 2
STT_MODEL=third-intelligence/Haas-ja-v1.0 LLM_MODEL=gemma4:e4b \
TTS_REPO=Aratako/Irodori-TTS-v4.1-Small-MF TTS_MODEL=irodori TTS_VOICE=agent
```

## 電話の経路での確認（利用者が行う）

```sh
cd colab/ops
STT_MODEL=third-intelligence/Haas-ja-v1.0 LLM_MODEL=gemma4:e4b uv run python ops.py e2e            # 1
STT_MODEL=third-intelligence/Haas-ja-v1.0 LLM_MODEL=gemma4:e4b \
  TTS_REPO=Aratako/Irodori-TTS-v4.1-Small-MF TTS_MODEL=irodori TTS_VOICE=agent uv run python ops.py e2e   # 2
uv run python ops.py e2e --gpu G4 ...   # G4 で試すとき（cu130 版の torch が入る）
```

- E2E の内容チェック（`--expect-words 大男`）は、Haas でも通るはず（bench の 3 巡すべてで「大男」を書き起こした。gateway を通した E2E は未実施）。
- Irodori を選ぶと、VM に Irodori-TTS-Server を入れるので、起動が約 2〜3 分延びる（推定）。
- 今回の bench は AWS と本番の relay には触れていない。gateway を通した E2E は、どの組み合わせもまだ走らせていない。

## 未検証・既知の課題

- **G4 のすべて。** 仕様、CU/時、cu130 版の torch が sm_120 で動くこと、CTranslate2 4.9.1（compute_86 の PTX を同梱）が Blackwell で JIT して動くこと、NeMo と flash-linear-attention（Triton）、Irodori-TTS-Server（cu128 版の torch）、Ollama が G4 で動くこと、G4 でしか載らない LLM の速さと VRAM。cu130 の経路は 3060 で動くことだけ確かめた。
- Ollama の `nvfp4` / `mxfp8` タグは試していない。
- Style-Bert-VITS2 の `Unexpected phone: deNwa` の原因。バイトコードを先に作るようにしてから、新しい T4 の VM で 1 回、問題なく読み込めた（1 回だけ）。
- Haas の T4 での 0.186 秒が 3060 の 0.060 秒より遅い理由（CPU と推定、未計測）。CUDA グラフの問題は NeMo か haas-asr の不具合だが、上流には報告していない。
- Irodori の codec は版を固定していない。Irodori の短い文（「かしこまりました。」）の誤りが、声の崩れか判定役の誤りかは聴いていない。
- 同居の VRAM は、単独で測った値の合計（推定）。3 つを同時に載せては測っていない。
- gemma4:26b-a4b の応答の中身は、3060 で CPU を併用して見たもので、速さは G4 と無関係。
- Gemma 4 の Ollama のタグは、投機的デコード用の小さなモデル（draft）を一緒に読み込み、自動で使う。表の速さはそれを含む。
- gateway を通した E2E は、どの組み合わせもまだ走らせていない（利用者が行う）。
- Supertonic と Qwen3-ASR は gateway に入れていない。Supertonic は T4 の 2 vCPU で 1 文 1.7 秒、Qwen3-ASR は精度で turbo に負けたため。

## 再実行の手順

```sh
cd colab/ops
uv run python ops.py bench --gpu T4 --out t4.jsonl --max-cu 2
uv run python ops.py bench --gpu G4 --out g4.jsonl --max-cu 30 --ttl-minutes 240 -- \
  --llm gemma3:4b,gemma4:e4b,gemma4:12b,gemma4:26b-a4b,gemma4:31b,qwen3.6:35b-a3b
cd ../bench
uv run python summarize.py ../ops/t4.jsonl ../ops/g4.jsonl     # 表
uv run python summarize.py --responses ../ops/g4.jsonl         # LLM の応答をすべて
```

- `ops.py bench` は VM を必ず止め、最後に `colab sessions after stop: none` と使った CU を表示する。G4 が 503 のときは CU はかからない。
- ローカルの GPU では `cd colab/bench && uv run python bench.py --speech ../../tools/.data/speech_full_8k.wav --cache <dir> --irodori-server <Irodori-TTS-Server の checkout>`。
