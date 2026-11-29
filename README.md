# phone-voice-agent

Twilio の電話を LiveKit Agents の音声エージェント（STT → LLM → TTS）につなぐ。
設計は [docs/milestone-1.md](docs/milestone-1.md)（ローカル E2E）、[docs/milestone-2.md](docs/milestone-2.md)（実モデル）、
[docs/milestone-3.md](docs/milestone-3.md)（Colab の自動化と AWS）、[docs/milestone-4.md](docs/milestone-4.md)（今の本番構成）。

```
Twilio ─(Media Streams)─ CloudFront ─ relay ─(WS 待機プール)─ bridge ─(WebRTC)─ livekit-server ─ agent ─(OpenAI 互換 API)─ モデル
                         └──── AWS 東京 ────┘   └──────────── Colab T4 の VM 1 台（127.0.0.1） ────────────┘
```

本番では AWS に置くのは relay（と前段の CloudFront）だけ。bridge は Colab から `wss://<CloudFront>/bridge` に外向きの待機接続を張る。
外部の SaaS（ngrok など）は使わない。

| ディレクトリ | 中身 |
| --- | --- |
| `relay/` | Twilio と bridge の WebSocket を中継する FastAPI（本番は CloudFront の背後） |
| `voice-infra/bridge/` | relay と LiveKit をつなぐ。μ-law 変換、送出ペース制御、割り込み時の `clear` |
| `voice-infra/agent/` | LiveKit Agents のワーカー（日本語、明示ディスパッチ） |
| `voice-infra/livekit.yaml` | livekit-server の設定（ローカルの compose と Colab で共通） |
| `tools/mock_models/` | OpenAI 互換のモック STT / LLM / TTS（リクエストを JSON Lines で記録） |
| `tools/` | 偽 Twilio クライアント、発話サンプル取得、VAD 確認、E2E |
| `web/` | ブラウザのマイクで agent と話すページと、LiveKit のトークンを発行する FastAPI（ローカル用） |
| `colab/gateway/` | 実モデルの OpenAI 互換 gateway（faster-whisper、Ollama、Style-Bert-VITS2）と、起動スクリプト `start.py` |
| `colab/ops/` | Colab の T4 に gateway・livekit-server・agent・bridge を立てる `up` / `down` / `status` と、本番の経路を通す E2E |
| `infra/` | AWS（relay と CloudFront）の Terraform と、起動・停止・デプロイのスクリプト |
| `compose.local.yml` | ローカル E2E 用の全スタック（モック） |
| `compose.models.yml` | `compose.local.yml` に重ね、agent をローカル GPU の実モデルにつなぐ |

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

実モデルと話すときは、`compose.models.yml` を `--profile gpu` で重ねる（次の節）。

本番の LiveKit（Colab の VM の中）にはブラウザからつながない。VM の外から届くのは bridge が張る外向きの WebSocket だけで、
WebRTC のメディアを運ぶ経路がない。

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

## 本番の構成で動かす（AWS の relay + Colab）

構成と、そう決めた理由は [docs/milestone-4.md](docs/milestone-4.md)。順番は AWS（relay）を先に起こし、次に Colab。
bridge は起動時に relay の待機プールへ入るので、relay が止まっていると Colab の `up` はすぐに止まる。

必要なもの: Docker、AWS CLI v2、python3、push できる upstream のある git のブランチ、
[google-colab-cli](https://pypi.org/project/google-colab-cli/)（ログインして `colab sessions` が通ること）。AWS は SSO のプロファイル `pva` を使う。
キーリングが使えない環境では `export PYTHON_KEYRING_BACKEND=keyrings.alt.file.PlaintextKeyring` を設定する。

秘密は `~/.config/phone-voice-agent/secrets.env`（権限 600、リポジトリの外）に置く。

```sh
BRIDGE_TOKEN=<relay と bridge が共有する鍵。なければ stack.sh secrets が生成して追記する>
TWILIO_AUTH_TOKEN=<Twilio の Auth Token。relay の署名検証と、ops.py e2e の偽 Twilio の署名に使う>
```

LiveKit の鍵と gateway の鍵は Colab の VM が起動のたびに作り、VM の外に出さない。

### AWS（relay）

1. AWS にサインインする。

	```sh
	aws sso login --profile pva
	```

2. 秘密を SSM Parameter Store（`/phone-voice-agent/relay/`）に入れる。使わなくなったパラメータはここで消える。

	```sh
	infra/ops/stack.sh secrets
	```

3. 何が変わるかを確かめてから起動する。デプロイされるのは `HEAD` なので、変更は先に commit する。

	```sh
	infra/ops/stack.sh plan on
	infra/ops/stack.sh up
	```

4. Twilio の電話番号の着信 Webhook を `https://<CloudFront のドメイン>/twiml`（HTTP POST）にする。
5. 使い終わったら止める。止めている間は EBS の分（月 $1 ほど）だけかかる。動かし続けると月 $12.5 ほど。

	```sh
	infra/ops/stack.sh down
	```

`up` と `down` は終わるときに `infra/terraform/terraform.tfstate` を commit して push する。途中で落ちたら、同じコマンドをもう一度実行する。
Terraform を直接使うときは `infra/ops/terraform.sh`（例: `infra/ops/terraform.sh output`）。すべてを消すのは `infra/ops/stack.sh destroy`。

### Colab（モデル・LiveKit・agent・bridge）

```sh
cd colab/ops
uv run python ops.py up       # T4 を確保して全部を起動し、relay の待機プールに入ったら PUBLIC_URL=... を表示する
uv run python ops.py status   # absent / creating / provisioning / serving / stopping / stranded
uv run python ops.py down     # VM を止め、relay から bridge が消えるまで待つ
uv run python ops.py e2e      # 起動 → 本番の経路で 5 通話の E2E → 停止
uv run pytest
```

- relay の URL は `infra/terraform/terraform.tfstate` の出力 `public_url` から読む。
- `up` は holder（バックグラウンドのプロセス）を起動する。holder は `colab new -s voice-models --gpu T4` で VM を作り、
  `git archive HEAD`（colab/gateway、voice-infra、tools）と秘密の env ファイルをアップロードし、`colab exec` で
  `remote_serve.py` を動かし続ける。Colab はカーネルが動いている間だけ VM を残す。ログは `~/.local/state/phone-voice-agent/colab-ops/holder.log`。
- `remote_serve.py` は VM の上で、gateway（`/healthz`）→ livekit-server（:7880）→ agent（:8081 が 200）→ bridge
  （relay の `/healthz` で `idle_bridges` が 2）の順に起動し、それぞれ準備ができるまで待つ。bridge は待機プールに入る前に
  agent へ 1 回だけ予行の通話をかけ、最初の通話の遅れ（WebRTC の初期化など）を先に払う。
- 状態は `colab sessions` と relay の `/healthz` の `idle_bridges` で判定する。stranded は、VM はあるが relay に bridge がなく、面倒を見るプロセスもない状態。`up` はこれを止めてから作り直す。
- `up` と `down` は何度実行しても同じ状態に落ち着く。
- VM は `up` から TTL（既定 120 分、`--ttl-minutes` で変える）が過ぎると、自分で `google.colab.runtime.unassign()` を呼んで消える。
- コミットしていない変更は送られない（`git archive HEAD`）。
- `up` から serving までは T4 で約 7 分（依存の導入 約 170 秒、モデルの取得と読み込み 約 220 秒、LiveKit・agent・bridge 約 20 秒）。
- `e2e` は VM の上で `tools/e2e.py` を動かす。偽 Twilio は Twilio と同じ署名を付けて CloudFront に発信し、通話は relay から bridge の待機接続を通って同じ VM に戻ってくる。
  LiveKit の API と gateway の `/requests` は VM の中で見る。最後に `colab sessions` が空であることを確かめる。
- 秘密の値は、コマンドライン、VM に送るコード、出力のどれにも出さない。VM で作った鍵は sha256 だけを出す。`uv run python ops.py check-log` は、`colab log` と holder のログに秘密がないことを確かめる。
