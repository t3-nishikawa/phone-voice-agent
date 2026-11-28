# phone-voice-agent

Twilio の電話を LiveKit Agents の音声エージェント（STT → LLM → TTS）につなぐ。
設計は [docs/milestone-1.md](docs/milestone-1.md)。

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
| `compose.local.yml` | ローカル E2E 用の全スタック |

必要なもの: [uv](https://docs.astral.sh/uv/)、Docker（E2E のみ）。各サービスは個別の uv プロジェクト（Python 3.12）。

## 単体テスト

```sh
(cd relay && uv run pytest)               # 割り当て・タイムアウト・待機中の切断・署名・オリジン検証
(cd voice-infra/bridge && uv run pytest)  # μ-law（audioop と一致）、TwilioEvent、通話の状態遷移、送出ペース
(cd voice-infra/agent && uv run python -m livekit.agents download-files && uv run pytest)  # 実プラグイン × モック
(cd tools && uv run pytest)               # 偽 Twilio ⇔ 実 relay ⇔ 実 bridge（LiveKit の代わりにエコー）
```

## ローカル E2E

```sh
docker compose -f compose.local.yml up -d --build
cd tools
uv run python -I fetch_speech.py   # パブリックドメインの日本語音声を取得（tools/.data/、git 管理外）
uv run python -I check_vad.py      # その音声で silero VAD が反応することの確認
uv run python e2e.py               # 5 つの合否条件と、発話終了 → 返答までの時間を表示
```

`--calls 5` で 5 回続けて発信し、遅延の中央値・最小・最大を出す。終わったら
`docker compose -f compose.local.yml down`。モックへのリクエストは `.local/mock_models/requests.jsonl` に残る。
