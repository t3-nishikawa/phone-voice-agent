# マイルストーン2 設計: 実モデル（Colab T4）

## ゴール

マイルストーン1のモック（`tools/mock_models`）を実モデルに置き換える。モデルは Colab の T4（16GB、fp16、bf16 なし）で動かし、ngrok の固定ドメインで公開する。agent は `MODELS_BASE_URL` を差し替えるだけで動くこと。

## 方針

- **契約はモックと同じ。** OpenAI 互換の `POST /v1/audio/transcriptions`、`POST /v1/chat/completions`（SSE ストリーミング）、`POST /v1/audio/speech`。`Authorization: Bearer <MODELS_API_KEY>` を検証する。agent 側のコードは変えず、環境変数（`MODELS_BASE_URL` とモデル名）だけを変える。
- **1 プロセスの gateway が窓口。** トンネル 1 本、API キー 1 つで済ませる。LLM は gateway が裏の LLM サーバーへストリームのまま中継する。
- **ノートブックは薄くする。** 依存の導入、Colab Secrets の読み出し、起動スクリプトの呼び出し、ngrok の起動だけ。モデルの読み込みと gateway の起動は `colab/` 配下のスクリプトに置き、ローカルの GPU コンテナでも同じコードを動かして検証する。
- **ローカル検証は RTX 3060（12GB）で行う。** 3060 で 12GB に収まれば T4 の 16GB にも収まる。性能も近い（どちらも fp16 で動かす前提）。

## モデル候補（12GB に同居させる）

| 役割 | 第一候補 | 比較対象 | 選び方 |
|---|---|---|---|
| STT | faster-whisper + `kotoba-tech/kotoba-whisper-v2.0-faster`（fp16） | `large-v3-turbo` | 日本語の精度と処理時間 |
| LLM | Ollama + 7B 級 Instruct の 4bit 量子化（例: `qwen2.5:7b`） | 4B 級（例: `gemma3:4b`） | 日本語の電話応答として自然か、最初のトークンまでの時間 |
| TTS | Style-Bert-VITS2 JP-Extra | Kokoro-82M（日本語音声） | 自然さと最初の音声までの時間 |

LLM サーバーに Ollama を選ぶ理由: Colab にもローカルの Docker にも 1 コマンドで入り、OpenAI 互換のストリーミング API を持ち、T4 で動く。vLLM は T4（compute capability 7.5）での動作に不確かさがある。

TTS は電話の体験を最も左右するので、2 案を同じ文で試作し、実測と聴き比べ用の wav を残してから 1 つに絞る。

## 公開（ngrok）

- ngrok の無料アカウントの固定ドメイン 1 つを使う。authtoken とドメインは Colab Secrets（`NGROK_AUTHTOKEN`、`NGROK_DOMAIN`）、API キーは `MODELS_API_KEY` に置く。
- モデルは Google Drive にキャッシュし、セッションごとの再ダウンロードを避ける（Drive をマウントしない場合はそのまま毎回ダウンロード）。

## 検証（合否の条件）

1. gateway の契約テスト: マイルストーン1 の agent 側契約テスト（実際の openai プラグインで STT/LLM/TTS を叩く）が、モックの代わりに gateway に対して通る。
2. ローカル GPU で `compose.local.yml` に gateway を重ねた構成を起動し、`tools/e2e.py` の 5 条件が通る。条件 3 は内容まで見る。既知の発話サンプルの書き起こしに、期待する語が含まれること。
3. 計測: 話し終わり → 返答の最初の音声フレームの時間と、その内訳（STT の処理時間、LLM の最初のトークンまで、TTS の最初の音声まで）。3060 の値であり、T4 では別に測る必要があることを明記する。
4. VRAM の実測: 3 モデル同居時のピークが 12GB 以内。
5. Colab: ノートブックを実行して ngrok の URL が出て、その URL に対してローカルの E2E が通る。これは利用者が Colab を動かす手順で、最後に行う。

## 実装

```
colab/
  voice_models.ipynb     Colab で実行するノートブック（Secrets の読み出し → start.py → ngrok）
  gateway/               uv プロジェクト（Python 3.12.12、uv.lock で固定）
    gateway/app.py       OpenAI 互換の HTTP 層。モデルは SpeechToText / TextToSpeech の 2 つの型で差し込む
    gateway/engines.py   faster-whisper と Style-Bert-VITS2 のアダプタ
    start.py             モデルの取得と読み込み、Ollama の起動、gateway の起動。Colab とコンテナで同じものが動く
    install_ollama.sh    版を固定した Ollama（SHA-256 を確認）を入れる。Dockerfile とノートブックの両方が使う
    Dockerfile           CUDA ベース。Colab のランタイム（gateway と Ollama）を 1 コンテナで再現する
compose.models.yml       compose.local.yml に重ねる。--profile gpu でローカル GPU、付けなければ Colab の gateway
```

- 契約はモックと同じ。モックより厳しい点が 3 つある。未知のモデル名は 404（`model_not_found`）。TTS の `voice` はモデルのスタイル名（koharune-ami なら `Neutral` など）で、それ以外は 400。STT の `response_format` は `json` と `text` だけ。
- LLM は、受け取った本文をそのまま Ollama の `/v1/chat/completions` に渡し、SSE を 1 行ずつ返す。
- STT と TTS の推論はスレッドで走らせ、モデルごとに 1 本ずつ順番に処理する（`asyncio.Lock`）。
- リクエストのログはメモリ上の直近 500 件で、`GET /requests`（API キーが必要）で返す。到着時に 1 件追加し、処理の途中で所要時間を書き足す（STT は `seconds`、LLM は `first_token_s`、TTS は `first_audio_s`）。発話内容と応答文を含むので、ディスクには書かない。
- Hugging Face のモデルはリビジョンを固定して取得する（`start.py` の `REVISIONS`）。読み込むのは safetensors、CTranslate2、GGUF の形式だけ。deberta の `pytorch_model.bin`（pickle）は取得しない。
- Ollama は `OLLAMA_KEEP_ALIVE=-1`、`OLLAMA_NUM_PARALLEL=1`、`OLLAMA_CONTEXT_LENGTH=4096` で起動する。文脈長を明示するのは、Ollama が VRAM の量から既定の文脈長を変える（T4 と 3060 で KV キャッシュの大きさが変わる）のを防ぐため。

## 試作の比較

条件はすべて RTX 3060 12GB（WSL2 上で直接実行、fp16、温まった状態）。T4 の値ではない。試作のスクリプトと生の結果、試聴用の wav は git 管理外の `.local/samples/` に置いた。

### STT

入力は、E2E と同じ LibriVox「グッド・バイ」第 1 章（231 秒）。電話回線と同じ 8kHz μ-law を通してから、silero VAD（無音 0.55 秒で区切る、agent と同じ）で 45 発話に切った。冒頭の LibriVox の口上を除く 39 発話（196 秒）を、1 発話ずつ書き起こした。正解は青空文庫の本文（パブリックドメイン）。CER は句読点と空白を除いた文字誤り率。かな CER は、両方を pyopenjtalk で読みがなにしてから比べたもので、漢字の表記揺れを数えない。

| モデル | beam | CER | かな CER | 1 発話の処理時間 中央値（p90） | E2E の発話（正解「紋服の初老の大男は、文士。」） |
|---|---|---|---|---|---|
| kotoba-whisper-v2.0-faster | 1 | 20.3% | 6.6% | 0.318 秒（0.377） | 文福の首郎の大男は分子 |
| kotoba-whisper-v2.0-faster | 5 | 20.7% | 6.1% | 0.314 秒（0.418） | 文福の首郎の大男は分子 |
| large-v3-turbo | 1 | 17.0% | 5.8% | 0.317 秒（0.386） | 文福の書楼の大男は文子 |
| large-v3-turbo | 5 | 16.1% | 5.4% | 0.316 秒（0.387） | 門復の書楼の大男は文子。 |

- 処理時間の差は、走らせるたびの揺れ（同じ条件で中央値 0.28〜0.32 秒）より小さい。2 つは同じ 32 層のエンコーダーを持ち、Whisper は短い発話も 30 秒に詰めて符号化する。デコーダーが 2 層の kotoba が 4 層の turbo より速くならないことと、長い発話（p90）でも 0.07 秒しか延びないことから、律速はエンコーダーと推定する。
- どちらのモデルも、E2E の発話の「大男」を毎回正しく書き起こす。E2E の内容チェックはこの語を使う。

### LLM

Ollama 0.40.17、Q4_K_M。agent と同じシステムプロンプトと挨拶を文脈に入れ、電話の問い合わせ 6 種（E2E の発話を STT が書き起こした文を含む）を、2 回ずつ 2 巡した（各モデル 24 応答）。「最初の文まで」は、句点か疑問符が初めて出るまでの時間。agent の TTS は 1 文ずつ合成するので、最初の音声はここから始まる。

| モデル | VRAM（文脈 4096） | 最初のトークンまで 中央値（範囲） | 最初の文まで 中央値 | 応答の長さ 中央値 | 問題 |
|---|---|---|---|---|---|
| qwen2.5:7b | 4.8 GB | 0.033 秒（0.027〜0.054） | 0.202 秒 | 53 文字 | 24 応答中 3 つで、途中から中国語や英単語が混ざる（TTS がそのまま読む） |
| gemma3:4b | 2.9 GB | 0.049 秒（0.046〜0.052） | 0.101 秒 | 27.5 文字 | 24 応答中 2 つに「[ウェブサイトのURLを記載]」のような穴埋めが残る。天気などの事実を作る |
| qwen3:4b-instruct-2507（参考） | 3.2 GB | 0.025 秒（0.022〜0.038） | 0.075 秒 | 77 文字 | 毎回「ご質問ありがとうございます」で始まり、長い。改行を入れる |

### TTS

agent が合成する文（挨拶の 3 文と、LLM の応答に近い 5 文）を、各声で 3 回ずつ合成した（各 24 回）。gateway は 1 文を合成し終えてから返すので、合成時間がそのまま最初の音声までの時間になる。明瞭さは、合成音を電話回線（8kHz μ-law）に通し、採用した STT（large-v3-turbo）で書き起こしたときのかな CER で比べた。自然さの判断は、試聴用の wav で利用者が行う。

| 声 | 合成時間 中央値（範囲） | RTF | 明瞭さ（かな CER） | 書き起こしで崩れた語 |
|---|---|---|---|---|
| Style-Bert-VITS2 JP-Extra / koharune-ami | 0.097 秒（0.080〜0.144） | 0.038 | 0.0% | なし |
| Style-Bert-VITS2 JP-Extra / jvnv-F1-jp | 0.093 秒（0.076〜0.275） | 0.047 | 3.8% | 「お電話と」「こういう要件を」 |
| Kokoro-82M / jf_alpha | 0.070 秒（0.047〜0.175） | 0.020 | 4.4% | 営業 →「英王」、午後5時 →「大王子」 |
| Kokoro-82M / jf_tebukuro | 0.072 秒（0.045〜0.126） | 0.018 | 8.8% | 営業 →「AO」、午前 →「お前」 |

VRAM（torch の最大確保量）は、Style-Bert-VITS2 が BERT と声 2 つで 1.88 GiB、Kokoro が 0.67 GiB。どの声も、出力の先頭に約 0.26 秒の無音がある（E2E と同じ判定で、RMS 300 を超える最初の 20ms フレームまで）。

## 選定

- **STT: faster-whisper + large-v3-turbo（beam 5）。** 処理時間は kotoba と区別できず、精度は 4 つの条件すべてで上回った（かな CER 5.4% と 6.1%）。設計の第一候補（kotoba）から変えた。
- **LLM: gemma3:4b。** 敬語が最も自然で、応答が短く（中央値 27.5 文字）、他言語が混ざらない。最初のトークンまでの差（0.02 秒程度）は、STT の処理時間に比べて小さい。VRAM も 3 つの中で最も小さい。
- **TTS: Style-Bert-VITS2 JP-Extra + koharune-ami。** 電話回線を通しても書き起こしの誤りが 0 だった。Kokoro より 1 文あたり約 0.03 秒遅いが、1 通話の待ち時間全体（約 1.9 秒）に比べれば小さい。ライセンス（下表の AGPL-3.0）が受け入れられない場合は、Kokoro（Apache-2.0）に替える。そのときは gateway の TTS アダプタを書き換える。

## ライセンス

この用途は、電話応対エージェントのサーバーとして、モデルを自分たちで動かすこと。モデルの配布はしない。

| 対象 | ライセンス | この用途での注意 |
|---|---|---|
| faster-whisper、CTranslate2 | MIT | なし |
| whisper large-v3-turbo（`dropbox-dash/faster-whisper-large-v3-turbo`、OpenAI の重みの変換） | MIT | なし |
| kotoba-whisper-v2.0-faster（不採用） | MIT | なし |
| Ollama | MIT | なし |
| gemma3:4b | Gemma Terms of Use | 商用利用できる。Gemma の禁止用途ポリシーに従う。モデルを再配布するときは規約を引き継ぐ |
| qwen2.5:7b、qwen3:4b-instruct-2507（不採用） | Apache-2.0 | なし |
| Style-Bert-VITS2（ライブラリ） | AGPL-3.0 | gateway がこれを import する。社内で改変せずに使うだけなら問題ない。第三者がネットワーク越しに gateway を使う形で提供するなら、gateway のソースを AGPL-3.0 で公開できる状態にしておく |
| ku-nlp/deberta-v2-large-japanese-char-wwm（SBV2 の BERT） | CC BY-SA 4.0 | 使うだけなら問題ない。重みを改変して配る場合は表示と継承が要る |
| koharune-ami（`litagin/sbv2_koharune_ami`） | あみたろの声素材工房の規約 | 商用・非商用とも使える。年齢制限のある用途、新興宗教・政治・マルチ商法に深く関わる用途、誹謗中傷は禁止。生成音声を本人や他人の声として扱わない。生成音声を公開するときはクレジット（例: `Style-BertVITS2モデル: 小春音アミ、あみたろの声素材工房 (https://amitaro.net/)`）を分かりやすい場所に書く。電話サービスなら、サービスの説明ページなどに書く |
| jvnv-F1-jp（不採用） | CC BY-SA 4.0 | 表示と継承が要る |
| Kokoro-82M、misaki（不採用、代替候補） | Apache-2.0 | なし |
| pyopenjtalk-plus（MIT）、SudachiPy と辞書（Apache-2.0） | 左記 | なし |
| ngrok（Python SDK） | MIT または Apache-2.0 | 無料プランの固定ドメインは 1 つ |

## 計測（RTX 3060、ローカル GPU の compose）

`docker compose -f compose.local.yml -f compose.models.yml --profile gpu` の構成で `tools/e2e.py --expect-words 大男 --calls 5` を 2 回、計 10 通話。どの値も 3060 のもので、T4 では別に測る必要がある。

| 区間 | 中央値 | 範囲 | 何が決めているか |
|---|---|---|---|
| 発話終了 → 返答の最初の音声フレーム | **1.941 秒** | 1.895〜2.074 | 下の合計 |
| 発話終了 → STT 要求 | 0.649 秒 | 0.620〜0.675 | silero VAD の無音待ち（0.55 秒） |
| STT（gateway 内） | 0.670 秒 | 0.601〜0.744 | GPU の省電力状態からの復帰（下記） |
| STT 完了 → LLM 要求 | 0.010 秒 | 0.009〜0.013 | ターン検出（multilingual） |
| LLM の最初のトークン（gateway 内） | 0.052 秒 | 0.050〜0.060 | |
| 最初のトークン → TTS 要求 | 0.062 秒 | 0.050〜0.218 | 最初の文が終わるまでの生成 |
| TTS の最初の音声（gateway 内） | 0.124 秒 | 0.081〜0.165 | 1 文の合成 |
| TTS の音声 → 最初の音声フレーム | 0.367 秒 | 0.316〜0.398 | 合成音の先頭の無音（約 0.26 秒）と、agent → LiveKit → bridge → relay の伝送 |
| 割り込み開始 → `clear` | 0.815 秒 | 0.806〜0.851 | サンプル先頭の無音 0.22 秒 + `min_interruption_duration` 0.5 秒 |

gateway 内の 3 つの値は gateway が自分で測った時間なので、ホストとコンテナの時計がずれても変わらない。区間の間の値は、両方の時計の時刻を比べている。

- **STT の 0.67 秒は、モデルの処理時間より長い。** 同じ発話を gateway に直接送ると、連続して送れば 0.39〜0.41 秒（GPU は P2、約 1.9GHz）、3 秒以上空けると 0.56〜0.73 秒（送る直前の GPU は P8、210〜300MHz）だった。通話では agent が聞いている間 GPU は止まっているので、STT はいつも省電力状態から始まる。約 0.25 秒がこの復帰の分。T4 の挙動は別に測る。
- **VRAM:** 10 通話の間のピークは 8868 MiB（GPU 全体。Windows のデスクトップが使う約 1.0 GB を含む）。3 モデルが使うのは約 7.8 GB で、12GB にも T4 の 16GB にも収まる。
- **起動時間:** 空のボリュームから（ダウンロードを含む）151 秒、モデル取得済みのボリュームから 33 秒。
- **起動直後の 1 通話目（後から修正）:** 当初は、起動直後の最初の LLM 要求が 12.95 秒、続く 2 回が約 3 秒かかり、1 通話目が条件 4 で落ちた（2 回再現）。重みを読み込むだけで推論を走らせておらず、GPU カーネルの JIT コンパイルが最初の要求で起きていたため。`start.py` で会話 4 往復ぶんのウォームアップを走らせてから gateway を開くようにし、JIT のキャッシュ（`CUDA_CACHE_PATH`）をモデルと同じ場所（`MODEL_CACHE_DIR/cuda`、約 65MB）に置いた。修正後は 1 通話目も合格（LLM の最初のトークン 0.052 秒）。キャッシュがあると、ウォームアップの 1 回目は 13.06 秒から 0.33 秒に、起動は 46 秒から 16.8 秒に縮む（3060 で実測）。

## 検証結果

1. **契約テスト:** agent 側の契約テスト（`voice-infra/agent/tests/test_gateway_contract.py`、実際の openai プラグインで STT・LLM・TTS・AgentSession を呼ぶ）が gateway に対して 7 件すべて通った。モック向けの 8 件と、gateway の単体テスト 15 件も通る。
2. **E2E:** ローカル GPU の構成で、10 通話すべてが 5 条件を満たした。条件 3 では、書き起こしに「大男」が含まれることも確かめた。
3. **計測:** 上の表（3060）。
4. **VRAM:** ピーク 8868 MiB（デスクトップ込み）。12GB 以内。
5. **Colab:** 未実施。利用者が README の手順で行う。代わりに、Colab に似せた GPU コンテナ（Drive の代わりに `colab/` をマウントし、Secrets の代わりに環境変数を使う）で、ノートブックを上から順に実行した。gateway の起動と `/v1/models` の応答まで通った（モデルの保存先が空の状態から、gateway の起動まで 149 秒）。置き換えたのは `ngrok.forward` の 1 行だけ（authtoken が無いため）。

## 設計からの変更

- **STT は large-v3-turbo にした**（第一候補は kotoba）。理由は「選定」。
- **E2E の条件 4 の順番を変えた。** 割り込みは、長さが決まっている挨拶に対して行う。対照（自然に話し終えたときは `clear` が出ない）は、その割り込みへの agent の応答で見る。条件 3 は、そのあとの割り込みのない 1 ターンで測る（マイルストーン1 と同じ）。マイルストーン1 の順番（返答に割り込む）では、gemma3:4b の「かしこまりました。」のような 2 秒未満の返答だと、割り込む前に話し終えてしまう。実際に、旧い順番の E2E を実モデルで 10 通話走らせると、条件 4 まで進んだ 9 通話のうち 5 通話が「割り込み時に agent が話していない」で落ちた。返答の長さは LLM の出力次第なので、条件がそれに依存しないようにした。
- **Ollama は gateway と同じコンテナで動かす。** Colab と同じく `start.py` が `ollama serve` を起動する。そのため、Colab でしか通らない経路がない。
- **compose の重ね書きは `compose.models.yml` の 1 つにした。** ローカル GPU は `--profile gpu`。Colab のときは `MODELS_BASE_URL` と `MODELS_API_KEY` をシェルから渡す。モデル名を 1 か所に保つため。
- **コードは Google ドライブ経由で Colab に渡す**（リポジトリに git のリモートがないため）。ノートブックはドライブ上の `colab/gateway` を Colab のディスクにコピーしてから使う。
- **モデルの Drive キャッシュには、Hugging Face のキャッシュ（`hf/`）と Ollama のモデル（`ollama/`）をそのまま置く。** ノートブックの `CACHE_ON_DRIVE = False` で Colab のディスクに置く（毎回ダウンロードする）。
- **依存の調整:** Style-Bert-VITS2 2.5.0 が依存する `pyopenjtalk-dict` は numpy 1 向けにビルドされ、`pkg_resources` も要る。そのため、uv の override で外し、同じ `pyopenjtalk` モジュールを持つ `pyopenjtalk-plus` を使う。faster-whisper 1.2.1 は PyAV 19 で動かないので、`av==18.1.1` に固定した。transformers 5 は deberta を fp16 で読み込むので、読み込んだあと fp32 に戻す。torch は、T4（sm_75）を含み、CUDA 12 系のドライバーで動く cu126 版にした。

## Colab（T4）での結果

利用者がノートブックを実行し、ngrok の無料 dev domain で公開した gateway に、ローカルの通話スタック（agent、LiveKit、bridge、relay）を向けて計測した。

- **契約テスト:** `test_gateway_contract.py` が ngrok 経由で 7 件すべて通った。ngrok の警告ページは API クライアントには出ない。
- **E2E:** `up -d --build --wait` の直後から 5 通話、すべて 5 条件を満たした（内容チェック「大男」を含む）。

| 区間 | T4 + ngrok 中央値（範囲） | 3060 ローカル 中央値 |
|---|---|---|
| 発話終了 → 返答の最初の音声フレーム | **3.224 秒**（3.026〜3.581） | 1.941 秒 |
| STT（gateway 内） | 0.704 秒 | 0.670 秒 |
| LLM の最初のトークン（gateway 内） | 0.100 秒 | 0.052 秒 |
| TTS の最初の音声（gateway 内） | 0.195 秒 | 0.124 秒 |
| 割り込み開始 → `clear` | 0.818 秒 | 0.815 秒 |

- **差の 1.28 秒の内訳（推定）:** gateway 内の 3 つの合計の差は 0.15 秒だけ。残りの大半は ngrok 経由の往復で、1 通話の 1 ターンに STT・LLM・TTS の 3 回ある。接続を使い回したときの 1 往復は約 0.21 秒（curl で実測、ngrok の入口までは 8 ms なので、ngrok から Colab までが遠い）。加えて、T4 の LLM は最初の文を作り終えるまでが 3060 より約 0.3 秒遅い（「最初のトークン → TTS 要求」0.378 秒と 0.062 秒）。
- 区間の間の値（発話終了 → STT 要求など）は、ローカルと Colab の時計を比べているので、時計のずれを含む。表には gateway 内の値と、ローカルの時計だけで測った合計だけを載せた。
- **1 通話目の取りこぼし（修正済み）:** `up --wait` は agent の LiveKit への登録を待っていなかった。登録の 2 秒前に 1 通話目が発信され、その通話には agent が来なかった（ログで確認）。agent のイメージに、登録まで 503 を返す `:8081/` のヘルスチェックを付け、`--wait` が登録を待つようにした。修正後は起動直後の 1 通話目も合格。
- 1 回目の Colab 実行では、agent の登録後に発信した 1 通話目でも、挨拶が 5 秒以内に届かなかったことが 1 度あった。gateway の記録では、挨拶の TTS は通話開始の 0.2 秒後に届いて合成されていた。その後の 4 回の実行（計 15 通話）では再現しておらず、原因は分かっていない。

## 未検証・既知の課題

- 上の「原因が分かっていない 1 通話目」の 1 件。
- Google ドライブ上のモデルの読み込み速度。遅ければ `CACHE_ON_DRIVE = False` にする。
- 返答までの 3.2 秒のうち約 0.6 秒は ngrok 経由の往復。Colab のリージョンは選べないので、縮めるには、往復の回数を減らすか、モデルを近くで動かす必要がある。
- Whisper は無音だけの入力から「ご視聴ありがとうございました」を作る（試作で確認）。agent は VAD で区切った音声だけを送るので、通常は起きない。雑音で起きた場合の対策は未実施。
- gemma3:4b は事実（天気、料金）を作ることがあり、まれに「[…を記載]」のような穴埋めを残す。agent のシステムプロンプトは、設計どおり変えていない（agent のコードは変えない）。
- 合成音の先頭に約 0.26 秒の無音がある。gateway で削ると返答が約 0.2 秒早くなるが、文と文の間も短くなるので、聴いて判断してから行う。
- STT の前の GPU 省電力状態からの復帰（3060 で約 0.25 秒）。
- `up -d` を `--wait` なしで実行した直後に E2E を始めると、agent がまだ LiveKit に登録されておらず、1 通話目に agent が来ないことがある。agent のヘルスチェックを付けたので、`up -d --wait` を使えば起きない。
