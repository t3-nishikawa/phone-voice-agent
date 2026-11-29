# マイルストーン 4: AWS は relay だけ、残りは Colab の 1 台に

マイルストーン 3 の本番構成では、モデルの gateway を Colab に置き、ngrok の固定ドメインで公開していた。外部の SaaS は使えない
という制約がはっきりしたので（2026-11-29）、ngrok を外す。代わりに、Colab から AWS へ向けて外向きの WebSocket を張る。

## 決めたこと

AWS に置くのは WebSocket の中継（CloudFront → relay の EC2）だけにする。livekit-server、bridge、agent、gateway + Ollama は
Colab T4 の VM 1 台で、ふつうのプロセスとして動かす。互いの通信は 127.0.0.1 で閉じる。

```
Twilio ──https/wss──▶ CloudFront ──▶ relay (EC2 t4g.micro, 公開サブネット)
                                       ▲
                                       │ bridge が張る外向きの wss 待機接続 ×2（Bearer BRIDGE_TOKEN）
                                       │
               Colab T4 VM: bridge ─WebRTC─ livekit-server ─ agent ─HTTP─ gateway(STT/TTS) + Ollama(LLM)
```

- relay は変えていない。もともと bridge が外から `wss://<CloudFront>/bridge` に待機接続を張る作りなので、bridge の居場所が
  AWS の voice の EC2 から Colab に移っても、relay から見た違いはない。
- ngrok を使った gateway の公開、または自前の HTTP-over-WebSocket トンネルも考えた。どちらも agent → gateway の 3 往復
  （STT、LLM、TTS）が Colab と AWS の間を行き来する。全部を Colab に寄せれば、その往復が VM の中で済み、新しい部品も要らない。
- LiveKit の鍵と gateway の鍵は VM の外で使われないので、VM が起動のたびに作る。VM に送る秘密は `BRIDGE_TOKEN` だけで、
  E2E のときだけ偽 Twilio の署名に使う `TWILIO_AUTH_TOKEN` も送る。

### AWS から消したもの

NAT インスタンス（fck-nat t4g.nano）、プライベートサブネットとその経路、voice の EC2（t4g.medium）、その IAM ロール・
セキュリティグループ・SSM パラメータ。`terraform apply` は 0 追加、3 変更、17 削除で、CloudFront のディストリビューションと
relay は作り直していない（`moved` ブロックで state のアドレスだけ移した）。公開 URL `d1pm0nebqi671x.cloudfront.net` と
Twilio の着信先はそのまま使える。

SSM のパスは `/phone-voice-agent/relay/` の 1 つにまとめた。読むのは relay だけになったので、`shared/` と分ける意味がない。
`stack.sh secrets` は、このパスの外に残った古いパラメータを消す。権限境界 `pva-boundary` は変えていない
（`parameter/phone-voice-agent/*` が新しいパスも含む）。

| 構成 | 動かし続けたとき | 止めているとき |
| --- | --- | --- |
| マイルストーン 3（NAT、relay、voice） | 月 $53.93 | 月 $3.26 |
| マイルストーン 4（relay だけ） | 月 $12.49（t4g.micro $7.88、IPv4 $3.65、EBS $0.96） | 月 $0.96（EBS） |

単価は AWS Price List API（東京、2026-11-24 版）。CloudFront と S3 は無料枠の内側。

### Colab の VM の中

`colab/ops/remote_serve.py` が `colab exec` の中で次の順に起動し、それぞれ準備ができるまで待つ。

| 順 | プロセス | 準備ができた印 | 実測（2026-11-29） |
| --- | --- | --- | --- |
| 1 | 依存の導入（Ollama、uv、livekit-server 1.13.11 の sha256 確認、4 つの `uv sync`、agent のモデル） | 終了 | 170 秒 |
| 2 | gateway（`start.py`。gemma3:4b、Whisper、Style-Bert-VITS2 の取得と読み込み、LLM のウォームアップ） | `/healthz` が ok | 220 秒 |
| 3 | livekit-server | :7880 が 200 | 2 秒 |
| 4 | agent | :8081 が 200（LiveKit に登録済み） | 12 秒 |
| 5 | bridge（予行の通話 → 待機プール） | relay の `/healthz` で `idle_bridges` が 2 | 7 秒 |

VM の RAM は約 13 GB のうち約 6.5 GB、GPU のメモリは 15 GB のうち約 7.5 GB を使った。

### 最初の通話だけ挨拶が遅れた件

初めの 2 回の E2E は、どちらも 1 通話目だけが条件 2（5 秒以内に 1 秒分の挨拶）で落ちた（4/5）。2 回目にログを取ると、
bridge の最初の LiveKit への参加だけが遅く、参加を待つ間に捨てた音声が 57 フレーム（1.14 秒）あった。2 通話目以降は
7〜13 フレームだった。新しい bridge のプロセスは、最初の接続で WebRTC の初期化を払う。agent の側でも初回だけ import が
重なっていた。

bridge は待機プールに入る前に、agent へ 1 回だけ予行の通話をかけ、挨拶の音声が届いたら切るようにした
（`voice-infra/bridge/bridge/warmup.py`）。ローカルの compose では bridge が agent の healthcheck を待つ
（待たないと、予行のディスパッチを受ける agent がまだいない）。これで 3 回目は 5/5 になった。本物の電話でも、起動直後の
1 本目が遅れなくなる。

## E2E

`cd colab/ops && uv run python ops.py e2e` は、Colab の起動 → VM の上で `tools/e2e.py --calls 5 --expect-words 大男` → 停止を
1 回の `colab exec` で行う。偽 Twilio は Twilio と同じ `X-Twilio-Signature` を付けて CloudFront に発信する。通話は relay から
bridge の待機接続を通って同じ VM に戻ってくるので、Twilio → CloudFront → relay → bridge → LiveKit → agent → gateway の
本番の経路を全部通る。LiveKit の API（ルームが消えたか）と gateway の `/requests`（STT → LLM → TTS の順か）は VM の中で見る。

結果（2026-11-29、3 回目、予行の通話あり）: 5/5 合格、0.14 CU。

| 区間 | 中央値 | 最小 | 最大 |
| --- | --- | --- | --- |
| 発話終了 → 最初の返答フレーム | 2.659 秒 | 2.609 秒 | 3.031 秒 |
| 　発話終了 → STT リクエスト（VAD の無音） | 0.783 秒 | | |
| 　STT（gateway） | 0.722 秒 | | |
| 　STT → LLM リクエスト（ターン終了の判定） | 0.025 秒 | | |
| 　LLM の最初のトークン（gateway） | 0.098 秒 | | |
| 　最初のトークン → TTS リクエスト（最初の文） | 0.293 秒 | | |
| 　TTS の最初の音声（gateway） | 0.255 秒 | | |
| 　TTS の音声 → 最初の返答フレーム | 0.470 秒 | | |
| 割り込み → clear | 1.012 秒 | 0.981 秒 | 1.046 秒 |
| 挨拶の最初の音声（通話開始から） | 2.51〜2.94 秒 | | |

マイルストーン 3 の本番 E2E（中央値 3.121 秒）とは、そのままは比べられない。あのときの偽 Twilio は手元（日本）にあり、
今回は Colab の VM にある。今回の音声は VM → CloudFront → 東京の relay → CloudFront → VM と行き来する。それでも
agent ↔ gateway の 3 往復が VM の中で済むようになり、ngrok の往復（マイルストーン 2 で約 0.6 秒）は消えた。
「TTS の音声 → 最初の返答フレーム」の 0.47 秒には、この往復が入っている（推定）。

秘密の漏れ: `check-log` は `colab log` と holder のログに 11 個の秘密（VM で作った鍵は sha256 で照合）のどれもないことを確かめた。

## 未確認・残り

- ブラウザーは本番の LiveKit にはつながらない（VM の外から届く経路は bridge の外向き WebSocket だけ）。代わりにブラウザーを
  もう 1 台の電話にした。relay の `/browser/` のページが、Twilio と同じ Media Streams を `/browser/ws` に送り、relay が電話と同じく
  待機中の bridge につなぐ（接続キー `BROWSER_KEY`）。ローカルの compose ではブラウザーの E2E（挨拶、割り込み、返答、終話、
  キー違い、bridge なし、マイク拒否）が通る。本番（CloudFront 越しの wss、Colab の実モデル、実際のマイクとスピーカーの
  エコー）ではまだ試していない。
- relay の `/healthz` の `idle_bridges` は、どの VM の bridge かを区別しない。ops は VM を 1 台しか動かさないので、それで足りる。
  `down` は relay から bridge が消えるまで待ち、止めた VM の bridge を次の `up` が自分のものと取り違えないようにする。
