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
