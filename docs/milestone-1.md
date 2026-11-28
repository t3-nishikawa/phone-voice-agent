# マイルストーン1 設計: ローカル E2E

## ゴール

偽 Twilio クライアントから発信し、relay → bridge → LiveKit → agent → モック STT/LLM/TTS → 音声返却 までをローカルで通す。合否はスクリプト（`tools/e2e.py`）が判定する。

## 構成

```
tools/fake_twilio  ──HTTP POST /twiml──▶ relay ──TwiML(<Stream url>)
tools/fake_twilio  ──WS /twilio────────▶ relay ◀──WS /bridge── bridge ──WebRTC── livekit-server ── agent ──HTTP── tools/mock_models
```

本番（AWS）との差分は relay の前段の CloudFront が無いことと、モデルが Colab ではなくモックであることだけにする。

## プロトコル

### Twilio ⇔ relay
Twilio Media Streams の JSON そのもの（`connected` / `start` / `media` / `mark` / `dtmf` / `stop`、relay→Twilio は `media` / `mark` / `clear`）。音声は μ-law 8kHz mono、20ms = 160 byte を base64。

### relay ⇔ bridge
**Twilio の JSON を加工せず透過する。** relay は音声を解釈しない。

接続モデルは「待機プール」。

- bridge は `wss://<relay>/bridge` に `Authorization: Bearer <BRIDGE_TOKEN>` 付きで常時 `POOL_SIZE` 本の待機接続を張る。
- relay は Twilio の `start` を受けたら待機接続を 1 本取り出し、バッファしていた `connected` / `start` から順に流し、以後双方向に中継する。
- 1 接続 = 1 通話。通話が終わったら両側を閉じる。bridge は割り当てられた時点で補充の接続を 1 本張る。
- 待機接続が無いまま `RELAY_ACQUIRE_TIMEOUT_S` 経過したら Twilio 側を閉じる（通話終了）。

却下した案: 制御チャネル + 通話ごとの折り返し接続。制御プロトコルが 1 つ増え、通話開始時に TLS ハンドシェイク 1 往復ぶん遅れる。

## データ形状

### relay
- `IdleBridge`: 待機中の bridge 接続 1 本。`ws` と `peer: asyncio.Future[WebSocket]`（割り当てられた Twilio 側）を持つ。
- `BridgePool`: `IdleBridge` の FIFO。`add` / `discard` / `acquire(timeout)`。所有者はこれ 1 つ。
- 各 WebSocket の読み手はそのハンドラ 1 つだけ。bridge ハンドラは bridge→Twilio、Twilio ハンドラは Twilio→bridge を書く。

### bridge
- `TwilioEvent`: 受信 JSON を境界でパースした判別共用体（`Connected | Start | Media | Mark | Dtmf | Stop`）。未知イベントは無視してログ。
- `CallSession` の状態: `awaiting_start → joining → active → ended`。`joining` 中に届いた上りの `media` は捨てる（エージェントはまだ聞いていない）。
- 上り: μ-law → int16 → `rtc.AudioSource(8000, 1)` に 20ms フレームで投入。
- 下り: エージェントの音声トラックを `rtc.AudioStream(track, sample_rate=8000, num_channels=1)` で受け、160 サンプル単位に詰め直して μ-law 化し、送出キューへ。ペーサーが 20ms ごとに 1 フレーム送る（先行は最大 `OUTBOUND_LEAD_MS`、既定 60ms）。Twilio 側に音声を溜めないため。
- 割り込み: エージェントが topic `phone.clear` のデータパケットを送ってきたら、送出キューを捨てて `clear` を送る。
  - 変更（実装時）: 当初は「`lk.agent.state` が `speaking` から変わったら」としていた。だが livekit-agents 1.9 は話し終えたときも `speaking → listening` に遷移する（`agent_activity.py` の `_on_pipeline_reply_done` / `_tts_task`）。そのため発話のたびに末尾を `clear` で切ることになり、合否条件 4 も素通りになる。割り込みかどうかを知っているのはエージェントなので、エージェント側で「`speaking` から抜けた瞬間に `session.user_state == "speaking"`」のときだけパケットを送る（`agent/session.py` の `signal_barge_in`）。
- 通話ごとに Room `call-<CallSid>` を作り、bridge が参加してトラックを公開してから `AGENT_NAME` を明示ディスパッチする（挨拶が購読前に始まらないように）。終了時（`stop` / WS 切断 / エージェント退出）に Room を削除する。エージェントが退出したら relay への WS を閉じる（→ Twilio 側も閉じて通話終了）。
- エージェントが黙っている間も `AudioStream` は無音フレームを出し続け、bridge はそれを 20ms 間隔で送る（実測: 挨拶後 5.42 秒で 272 フレーム、間隔の中央値 20.0ms・最大 20.5ms）。

### μ-law コーデック
numpy の純関数 `ulaw_decode(bytes) -> np.ndarray[int16]` / `ulaw_encode(np.ndarray[int16]) -> bytes`。Python 3.13 で `audioop` が消えるため自前実装。テストでは Python 3.12 の `audioop` を独立した正解として突き合わせる。

### agent
- livekit-agents 1.9 の `AgentServer` + `rtc_session(agent_name=AGENT_NAME)`（明示ディスパッチのみ）。
- `AgentSession(stt=openai.STT, llm=openai.LLM, tts=openai.TTS, vad=silero, turn_detection=...)`。STT/LLM/TTS はすべて `MODELS_BASE_URL`（OpenAI 互換）を叩く。言語は日本語。
- 接続直後に固定の挨拶を `session.say` で話す。

### モックモデル（`tools/mock_models`）
マイルストーン2 の Colab ゲートウェイと同じ契約の OpenAI 互換 API。`Authorization: Bearer <MODELS_API_KEY>` を検証する。

- `POST /v1/audio/transcriptions`: 固定の日本語文を返す。
- `POST /v1/chat/completions`: ストリーミング（SSE）対応。最後のユーザー発話を含む固定形式の返答を返す。
- `POST /v1/audio/speech`: 文字数に比例した長さ（1 文字 0.12 秒、句読点と括弧は無音）の音声（音として判別できる波形）を要求された `response_format`（`wav` / `pcm`。それ以外は 400）で返す。`livekit-plugins-openai` が付ける `stream_format=sse` は無視し、音声のバイト列をそのまま返す（プラグインは Content-Type で判別する）。
- 各リクエストを JSON Lines で記録し、`GET /requests` で返す。E2E はこれで呼び出し内容を検証する（ローカル compose はバインドマウントを使わない。Docker のファイル共有が無い環境でも動かすため）。

## 検証（合否の条件）

`tools/e2e.py` が次をすべて満たしたら合格とする。「音声フレーム」は μ-law を復号した RMS が 300 を超える `media`（bridge は無音フレームも送り続けるため、`media` の数では判定できない）。

1. `POST /twiml` が `<Connect><Stream url="ws(s)://.../twilio">` を返す。
2. `start` 送信から 5 秒以内に挨拶の音声フレームが合計 1 秒以上返る。
3. 発話サンプルを流し終えてから 10 秒以内に返答の音声フレームが返る。モックのログに STT → LLM → TTS の順で呼び出しがあり、LLM の入力に STT の文が含まれる。
4. エージェントが話している最中に発話を流すと `clear` が返る。対照として、挨拶が自然に終わったときには `clear` が返っていないこと。
5. `stop` 送信後、Room が削除され、relay の待機プールが `POOL_SIZE` 本に戻る（`GET /healthz` で確認）。対照として、`stop` 前にはその Room が存在していたこと。

あわせて計測値を出す: 発話終了 → 返答音声の最初のフレームまでの時間と、その内訳（モックの記録時刻で区切る）。

発話サンプルは LibriVox「グッド・バイ」（太宰治、CC0）の 1 区間（2.96 秒、VAD 区間 0.22〜2.94 秒）。`tools/fetch_speech.py` が SHA-1 を確かめて取得し、`tools/check_vad.py` が μ-law を通したあとでも silero VAD が反応することを確かめる。

### 計測結果（2026-11-28、ローカル、5 通話）
- 発話終了 → 返答の最初の音声フレーム: 中央値 0.848 秒（0.829〜0.870）。内訳: 発話終了 → STT 要求 0.60〜0.63 秒（silero の `min_silence_duration` 既定 0.55 秒が支配的）、STT → LLM 約 0.025 秒、LLM → TTS 約 0.025 秒（ターン検出の `min_delay` 0.5 秒は VAD の無音待ちと重なるので上乗せされない）、TTS → 最初の音声フレーム 0.18〜0.20 秒（うち 0.12 秒はモック返答の先頭「「」の無音、残り約 0.07 秒が下りの伝送）。モックは即答なので、実モデルの推論時間はここに含まれない。
- 割り込み開始 → `clear`: 中央値 0.830 秒（0.822〜0.856）。サンプル先頭の無音 0.22 秒 + `min_interruption_duration` 0.5 秒 + 検出と伝送。

単体テスト: μ-law（audioop と一致）、`TwilioEvent` のパース、relay の割り当て（待機あり / 待機なしでタイムアウト / 待機中の切断）。
