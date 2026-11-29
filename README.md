# phone-voice-agent

Twilio の電話を LiveKit Agents の音声エージェント（STT → LLM → TTS）につなぐ。
設計は [docs/milestone-1.md](docs/milestone-1.md)（ローカル E2E）と [docs/milestone-2.md](docs/milestone-2.md)（実モデル）。

```
Twilio ─(Media Streams)─ relay ─(WS 待機プール)─ bridge ─(WebRTC)─ livekit-server ─ agent ─(OpenAI 互換 API)─ モデル
```

| ディレクトリ | 中身 |
| --- | --- |
| `relay/` | Twilio と bridge の WebSocket を中継する FastAPI（本番は CloudFront の背後） |
| `voice-infra/bridge/` | relay と LiveKit をつなぐ。μ-law 変換、送出ペース制御、割り込み時の `clear` |
| `voice-infra/agent/` | LiveKit Agents のワーカー（日本語、明示ディスパッチ） |
| `voice-infra/compose.yml` | 本番用（EC2 1 台、ホストネットワーク）。`.env.example` を `.env` にコピーして使う |
| `tools/mock_models/` | OpenAI 互換のモック STT / LLM / TTS（リクエストを JSON Lines で記録） |
| `tools/` | 偽 Twilio クライアント、発話サンプル取得、VAD 確認、E2E |
| `web/` | ブラウザのマイクで agent と話すページと、LiveKit のトークンを発行する FastAPI（ローカル用） |
| `colab/gateway/` | 実モデルの OpenAI 互換 gateway（faster-whisper、Ollama、Style-Bert-VITS2）と、起動スクリプト `start.py` |
| `colab/voice_models.ipynb` | Colab の T4 で gateway を動かし、ngrok で公開するノートブック |
| `colab/ops/` | ノートブックと同じことをコマンドで行う `up` / `down` / `status` と、Colab に向けた E2E |
| `compose.local.yml` | ローカル E2E 用の全スタック（モック） |
| `compose.models.yml` | `compose.local.yml` に重ね、agent を実モデルにつなぐ（ローカル GPU か Colab） |

必要なもの: [uv](https://docs.astral.sh/uv/)、Docker（E2E のみ）。各サービスは個別の uv プロジェクト（Python 3.12）。
実モデルをローカルで動かすには、VRAM 12GB 以上の NVIDIA GPU と、GPU を使える Docker も要る。

## 単体テスト

```sh
(cd relay && uv run pytest)               # 割り当て・タイムアウト・待機中の切断・署名・オリジン検証
(cd voice-infra/bridge && uv run pytest)  # μ-law（audioop と一致）、TwilioEvent、通話の状態遷移、送出ペース
(cd voice-infra/agent && uv run python -m livekit.agents download-files && uv run pytest)  # 実プラグイン × モック
(cd tools && uv run pytest)               # 偽 Twilio ⇔ 実 relay ⇔ 実 bridge（LiveKit の代わりにエコー）
(cd colab/gateway && uv run pytest)       # gateway の HTTP 契約（偽のモデルと偽の Ollama、GPU 不要）
(cd web && uv run pytest)                 # トークンのクレーム（ルーム、identity、agent のディスパッチ、有効期限）とヘッダー
node --test web/tests/                    # ブラウザの通話の状態機械（Node 20 以上）
```

agent の契約テストのうち `tests/test_gateway_contract.py` は、`MODELS_BASE_URL` を設定したときだけ、動いている gateway に対して走る（手順は次の節）。

## ローカル E2E

```sh
docker compose -f compose.local.yml up -d --build
cd tools
uv run python -I fetch_speech.py   # パブリックドメインの日本語音声を取得（tools/.data/、git 管理外）
uv run python -I check_vad.py      # その音声で silero VAD が反応することの確認
uv run python e2e.py               # 5 つの合否条件と、発話終了 → 返答までの時間を表示
```

`--calls 5` で 5 回続けて発信し、遅延の中央値・最小・最大を出す。終わったら
`docker compose -f compose.local.yml down`。モックへのリクエストは `http://localhost:8090/requests` で見られる
（`Authorization: Bearer dev-models-key`）。

## ブラウザから話す

電話を使わずに、ブラウザのマイクで agent と話せる。`compose.local.yml` の `web` が、ページと `POST /api/token` を
http://localhost:8000 で出す（localhost にだけ公開）。トークンは通話ごとに新しいルームを作り、agent のディスパッチを
載せる。API シークレットはブラウザに渡らない。

```sh
docker compose -f compose.local.yml up -d --build --wait
```

http://localhost:8000 を開いて「通話を始める」を押し、マイクを許可する。モックの STT は何を話しても
「明日の天気を教えてください。」を返す。`compose.models.yml` を重ねた構成でも、同じページで実モデルと話せる。

ブラウザの E2E は、Playwright の headless Chromium に発話サンプル（`tools/.data/`）をマイクとして渡す。

```sh
cd web
uv run playwright install chromium
uv run python e2e.py --screenshots /tmp/web-shots   # in-call、listening → thinking → speaking、書き起こし、ミュート、終話でルームが消える
uv run python e2e.py --expect-error mic-denied      # マイクをブロックしたときの表示
docker compose -f ../compose.local.yml stop agent   # エージェントが来ないときの表示（15 秒待つ）
uv run python e2e.py --expect-error no-agent
docker compose -f ../compose.local.yml start agent
```

ホストのブラウザが LiveKit に届くように、ローカルの livekit は 127.0.0.1 の ICE 候補も出す（`NODE_IP` と
`LIVEKIT_RTC_ADVERTISE_INTERNAL_IP`）。コンテナのアドレスの候補も残るので、bridge と agent は今までどおりつながる。

実モデルと話すときは、Colab の gateway を起動し（`colab/ops`）、`compose.models.yml` を重ねて起動する。agent は本番と同じコードで、モデルも本番と同じ gateway を使う。

```sh
set -a; . ~/.config/phone-voice-agent/secrets.env; set +a
export MODELS_BASE_URL=https://$NGROK_DOMAIN/v1
unset LIVEKIT_API_KEY LIVEKIT_API_SECRET   # ローカルの livekit は開発用の鍵を使う
docker compose -f compose.local.yml -f compose.models.yml up -d --build --wait
```

本番（AWS）の LiveKit にはブラウザからつながない。本番の LiveKit はプライベートサブネットにあり、CloudFront は WebRTC の
メディアを運べない。SSM のポートフォワードで 7880（シグナリング）と 7881（ICE over TCP）を手元に持ってくる方法を
2026-11-29 に試したが、Chromium 系のブラウザは 127.0.0.1:7881 の TCP 候補に接続せず、UDP の候補だけを試して失敗した
（SSM は UDP を通さない）。本番につなぐには TURN サーバーを公開サブネットに置くなどの追加が要る。

## 実モデルをローカルの GPU で動かす

agent はモックのときと同じで、環境変数（`MODELS_BASE_URL` とモデル名）だけが変わる。モデルとその選び方は
[docs/milestone-2.md](docs/milestone-2.md)。

1. Docker から GPU が見えることを確かめる。

	```sh
	docker run --rm --gpus all nvidia/cuda:12.6.3-base-ubuntu24.04 nvidia-smi
	```

2. 実モデルの構成を起動する。`--wait` は gateway がモデルを読み込み終えるまで待つ。初回はイメージのビルドに 10 分以上かかる。モデル（約 6GB）は Docker ボリューム `phone-voice-agent-models` に取得するので、2 回目からは 30 秒ほどで起動する。

	```sh
	docker compose -f compose.local.yml -f compose.models.yml --profile gpu up -d --build --wait
	```

3. E2E を走らせる。`--expect-words 大男` で、条件 3 は書き起こしの中身も確かめる（発話サンプルは「紋服の初老の大男は、文士。」）。各通話で、遅延を gateway の中の時間（STT、LLM の最初のトークン、TTS の最初の音声）とその間に分けて表示する。

	```sh
	cd tools
	uv run python e2e.py --expect-words 大男 --calls 5
	```

4. agent の契約テストを gateway に対して走らせる。

	```sh
	cd voice-infra/agent
	MODELS_BASE_URL=http://localhost:8090/v1 MODELS_API_KEY=dev-models-key \
	STT_MODEL=dropbox-dash/faster-whisper-large-v3-turbo LLM_MODEL=gemma3:4b \
	TTS_MODEL=koharune-ami TTS_VOICE=Neutral uv run pytest tests/test_gateway_contract.py
	```

5. 止める。

	```sh
	docker compose -f compose.local.yml -f compose.models.yml --profile gpu down
	```

gateway のログは `docker compose -f compose.local.yml -f compose.models.yml logs -f models`。

## Colab の gateway を使う

Colab の T4 で gateway を動かし、ngrok の固定ドメインで公開する。起動から停止までをコマンドで行う方法（`colab/ops`）と、ブラウザーでノートブックを実行する方法がある。

### コマンドで起動・停止する

[google-colab-cli](https://pypi.org/project/google-colab-cli/) を入れてログインし、`colab sessions` が通ることを確かめる。キーリングが使えない環境では `export PYTHON_KEYRING_BACKEND=keyrings.alt.file.PlaintextKeyring` を設定する。

秘密は `~/.config/phone-voice-agent/secrets.env`（権限 600、リポジトリの外）に置く。`MODELS_API_KEY` は 32 文字以上にする。

```sh
MODELS_API_KEY=<agent と共有する鍵>
NGROK_AUTHTOKEN=<ngrok の Authtoken>
NGROK_DOMAIN=<ngrok の固定ドメイン>
```

```sh
cd colab/ops
uv run python ops.py up       # T4 を確保して gateway を公開し、MODELS_BASE_URL=... を表示する
uv run python ops.py status   # absent / creating / provisioning / serving / stopping / stranded
uv run python ops.py down     # VM を止める
uv run pytest                 # 状態の判定、secrets の読み込み、holder のロック、/healthz の応答元の判定
```

- `up` と `down` は何度実行しても同じ状態に落ち着く。serving のときの `up` は URL を表示するだけで、absent のときの `down` は何もしない。
- 状態は `colab sessions` と公開 URL の `/healthz` で判定する。stranded は、VM はあるが gateway が応答せず、面倒を見るプロセスもない状態。`up` はこれを止めてから作り直す。
- `up` は holder（バックグラウンドのプロセス）を起動する。holder は `colab new -s voice-models --gpu T4` で VM を作り、`git archive HEAD colab/gateway` と秘密の env ファイルをアップロードし、`colab exec` で `remote_serve.py` を動かし続ける。この exec がノートブックの 2〜6 と同じ準備をして gateway を公開する。Colab はカーネルが動いている間だけ VM を残す。ログは `~/.local/state/phone-voice-agent/colab-ops/holder.log`。
- VM は `up` から TTL（既定 120 分、`--ttl-minutes` で変える）が過ぎると、自分で `google.colab.runtime.unassign()` を呼んで消える。手元のマシンが落ちても、TTL を超えて残らない。exec が先に終われば、holder が `colab stop` を呼ぶ。
- コミットしていない変更は送られない（`git archive HEAD`）。
- `up` から serving までは T4 で 6〜10 分かかる（5 回の起動で、依存の導入 145〜179 秒、モデルの取得と読み込み 225〜429 秒）。
- モデル（約 6.2GB）は毎回 `/content` にダウンロードする。Google ドライブのマウントはブラウザーでの許可が要るため、コマンドからは使えない。毎回かかる分は、gemma3:4b の取得（32〜95 秒）、Whisper と Style-Bert-VITS2 の取得と読み込み（約 50〜65 秒）、CUDA カーネルのコンパイルを含む LLM の最初のウォームアップ（約 50 秒）。
- `down` や TTL の後も、止めた VM は 1〜2 分ほど動き続け、ngrok のドメインに応答することがある。ngrok は応答に `X-Colab-Endpoint`（VM の endpoint）を付けるので、状態の判定は今の VM の応答だけを数える。
- 秘密の値は、コマンドライン、VM に送るコード、出力のどれにも出さない。VM 上の env ファイルは読んだ直後に消す。`uv run python ops.py check-log` は、`colab log` と holder のログに秘密の値がないことを確かめる。

### ブラウザーでノートブックを実行する

手順の詳細はノートブックの中にある。

1. アップロードする `colab` フォルダを作る。`git archive` を使うと、`.venv` などの管理外のファイルが入らない。

	```sh
	mkdir -p ~/colab-upload && git archive HEAD colab | tar -x -C ~/colab-upload
	```

2. Google ドライブの「マイドライブ」に `phone-voice-agent` フォルダを作り、その中に `~/colab-upload/colab` をフォルダごとアップロードする。
3. ドライブで `phone-voice-agent/colab/voice_models.ipynb` を開く（Google Colaboratory で開く）。
4. ノートブックの「0. 準備」に従って、ランタイムを T4 GPU にし、Colab のシークレット `MODELS_API_KEY`、`NGROK_AUTHTOKEN`、`NGROK_DOMAIN` を登録する。`MODELS_API_KEY` は 32 文字以上にする。
5. セルを上から順に実行する。最後のセルが、agent に設定する値（`MODELS_BASE_URL=https://<NGROK_DOMAIN>/v1` とモデル名）を表示する。

### ローカルの E2E を Colab の gateway に向ける

`ops.py e2e` は、`up`、compose の起動、`tools/e2e.py --expect-words 大男 --calls 5`、compose の停止、`down` を続けて行う。途中で失敗しても、Ctrl-C で止めても、compose の停止と `down` は必ず走る。最後に `colab usage`、使った compute unit、段階ごとの時間を表示する。

```sh
cd colab/ops
uv run python ops.py e2e
```

手で行うときは次のとおり。ローカル GPU の構成が動いていたら、先に止める。`--profile gpu` を付けずに起動すると、agent はシェルの `MODELS_BASE_URL` と `MODELS_API_KEY` を使う。

```sh
export MODELS_BASE_URL=https://<NGROK_DOMAIN>/v1
read -rs MODELS_API_KEY && export MODELS_API_KEY   # Colab の MODELS_API_KEY を貼り付けて Enter
docker compose -f compose.local.yml -f compose.models.yml up -d --build
cd tools
uv run python e2e.py --models-url "${MODELS_BASE_URL%/v1}" --expect-words 大男 --calls 5
```

終わったら `docker compose -f compose.local.yml -f compose.models.yml down` で止め、`unset MODELS_BASE_URL MODELS_API_KEY` を実行する。
変数が残っていると、ローカル GPU の構成でも agent は Colab を向く。

### 本番の agent を Colab の gateway に向ける

`voice-infra/.env` の `MODELS_BASE_URL`、`MODELS_API_KEY`、モデル名を、ノートブックが表示した値にする（`voice-infra/.env.example` に既定値がある）。
固定ドメインなので、Colab を起動し直しても URL は変わらない。

## AWS で動かす

東京リージョンに relay、NAT、voice-infra（bridge、livekit-server、agent）を立て、CloudFront の後ろで電話を受ける。
構成と、そう決めた理由は [docs/milestone-3.md](docs/milestone-3.md) の「B. AWS」と「B の結果」。

必要なもの: Docker、AWS CLI v2、python3、push できる upstream のある git のブランチ。AWS は SSO のプロファイル `pva` を使う。
通話には Colab の gateway も動いている必要がある（「Colab の gateway を使う」）。

1. AWS にサインインする。

	```sh
	aws sso login --profile pva
	```

2. 秘密を SSM Parameter Store に入れる。`~/.config/phone-voice-agent/secrets.env` には `MODELS_API_KEY` と `NGROK_DOMAIN` が要る。
	`BRIDGE_TOKEN` と LiveKit の鍵は、なければ生成して同じファイルに追記する。Twilio の署名を検証するなら、先に `TWILIO_AUTH_TOKEN=<値>` を追記する。

	```sh
	infra/ops/stack.sh secrets
	```

3. 何が変わるかを確かめる。

	```sh
	infra/ops/stack.sh plan on
	```

4. 起動する。デプロイされるのは `HEAD` なので、変更は先に commit する。最後に公開 URL を表示する。

	```sh
	infra/ops/stack.sh up
	```

5. Twilio の電話番号の着信 Webhook を `https://<CloudFront のドメイン>/twiml`（HTTP POST）にする。
6. 使い終わったら止める。止めている間は EBS の分（月 $3.3 ほど）だけかかる。

	```sh
	infra/ops/stack.sh down
	```

`up` と `down` は終わるときに `infra/terraform/terraform.tfstate` を commit して push する。途中で落ちたら、同じコマンドをもう一度実行する。
Terraform を直接使うときは `infra/ops/terraform.sh`（例: `infra/ops/terraform.sh output`）。すべてを消すのは `infra/ops/stack.sh destroy`。
