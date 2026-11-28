# マイルストーン 3: AWS 本番構成と Colab の自動起動

目的: 電話（Twilio）→ CloudFront → relay（パブリックサブネット）⇔ bridge / LiveKit / agent（プライベートサブネット）→ Colab の実モデル、を
AWS 東京リージョンで動かす。使うときだけ起動し、終わったら止める。起動と停止は人の手を介さずスクリプト 1 本で済ませる。

作業は 2 つに分かれ、書くファイルが重ならないので並行して進める。

| 作業 | 置き場所 | 完了の条件 |
| --- | --- | --- |
| A. Colab の自動化 | `colab/ops/` | 「Colab 起動 → ローカル E2E → Colab 停止」を 1 コマンドで実行し、T4 で合格する。最後に `colab sessions` が空 |
| B. AWS（Terraform） | `infra/` | `terraform plan` まで。apply はユーザーの承認後 |

## 秘密情報

ローカルの `~/.config/phone-voice-agent/secrets.env`（権限 600、リポジトリの外）が唯一の置き場所。

| キー | 用途 | 置き場所 |
| --- | --- | --- |
| `MODELS_API_KEY` | agent → gateway の Bearer | ローカル → Colab（アップロードした env ファイル）、SSM |
| `NGROK_AUTHTOKEN`, `NGROK_DOMAIN` | Colab の公開 | ローカル → Colab |
| `BRIDGE_TOKEN`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `TWILIO_AUTH_TOKEN` | relay / bridge / LiveKit | ローカル → SSM Parameter Store（SecureString） |

- Terraform には秘密を渡さない。SSM のパラメーターは Terraform の外のスクリプトで作る。state を git に入れるため。
- 例外は `ORIGIN_SECRET`（CloudFront が relay に付けるヘッダー）。CloudFront の設定そのものなので state に入る。
  relay のセキュリティグループは CloudFront のプレフィックスリストからしか受けないので、このヘッダーが守るのは「他人の CloudFront 経由」だけ。private リポジトリの state に入ることを受け入れる。
- Colab の `colab exec` に渡したコードはセッションの履歴に残る。秘密はコードに埋めず、`colab upload` した env ファイルから読む。

## A. Colab の自動化

### 状態

Colab のランタイムは次の状態を持つ。判定の根拠はローカルのファイルではなく、`colab sessions` と公開 URL の `/healthz` に置く。

```
absent ──up──▶ creating ──▶ provisioning ──▶ serving ──down / TTL──▶ stopping ──▶ absent
```

- `creating`: `colab new -s voice-models --gpu T4`
- `provisioning`: コードと env ファイルをアップロードし、依存を入れる（`colab/voice_models.ipynb` の 2〜4 と同じ手順）
- `serving`: gateway と ngrok を動かす `colab exec` を、ローカルのバックグラウンドプロセス（holder）が持ち続ける。
  Colab はカーネルが動いている間だけ VM を残すので、この exec が VM を生かす
- `up` と `down` は冪等にする。`serving` で `up` すれば URL を返すだけ、`absent` で `down` しても何もしない

### TTL

- リモートの exec は、決めた時間（既定 2 時間）が過ぎたら自分で終わる。ローカルのマシンが落ちても、VM は Colab の無操作判定で回収される
- holder は exec が終わったら `colab stop` を呼ぶ

### 一続きの実行

`colab/ops` の 1 コマンドで、`up` → `compose.local.yml` + `compose.models.yml` を Colab に向けて起動 → `tools/e2e.py --calls 5` →
compose を停止 → `down` を実行する。途中で失敗しても `down` は必ず実行する。最後に `colab usage` の残高を表示する。

## B. AWS

### 構成

| リソース | 中身 |
| --- | --- |
| VPC | 1 AZ（ap-northeast-1a）、パブリックとプライベートのサブネット、IGW |
| NAT | fck-nat の AMI、t4g.nano、パブリックサブネット |
| relay | t4g.micro、パブリックサブネット、パブリック IP（Elastic IP なし）、ポート 80 は CloudFront のプレフィックスリストからだけ |
| voice-infra | t4g.medium、プライベートサブネット。bridge、livekit-server、agent をホストネットワークのコンテナで動かす |
| CloudFront | オリジンは relay のパブリック DNS 名（HTTP）。キャッシュなし。`X-Origin-Secret` を付ける。証明書は `*.cloudfront.net` |
| 操作 | SSM Session Manager（SSH なし）。コードは S3 のバケット経由で配り、インスタンスの上でビルドする |

- インスタンスは Graviton（arm64）。イメージは arm64 でビルドできる必要がある
- bridge → relay の接続は `wss://<CloudFront>/bridge`。NAT → インターネット → CloudFront → IGW → relay の順に通る（要件）

### relay のアドレスが変わる

relay は Elastic IP を持たないので、起動のたびにパブリック DNS 名が変わる。CloudFront のオリジンを Terraform の変数 1 つで追従させる。

- 変数 `power`（`on` / `off`）で 3 台の起動状態を決める（`aws_ec2_instance_state`）
- オリジンの DNS 名は、起動状態の変更の後に読むデータソースから取る。`power = off` のときは固定の仮の名前にする
- `infra/ops` の `up` は `terraform apply -var power=on` → CloudFront の配備完了を待つ → コードを配る → `/healthz` を確認 → state を commit して push する。
  `down` は `power=off` で apply して、state を commit して push する

### state

- backend は local。`infra/terraform/terraform.tfstate` を git に入れる。`.terraform/` は入れない。`.terraform.lock.hcl` は入れる
- 操作する人は 1 人なので、ロックは使わない。`up` と `down` は push の前に `git pull --rebase` する
- Terraform はホストに入れず、版を固定した公式の Docker イメージで動かす（`~/.aws` をマウントし、`AWS_PROFILE=pva`）

### 費用（東京、24 時間 365 日動かした場合の目安）

t4g.medium 約 $31、t4g.micro 約 $8、t4g.nano 約 $4、パブリック IPv4 2 個 約 $7、EBS 約 $4、CloudFront は無料枠内。合計は月 $55〜60 ほど。
使うときだけ起動すれば、止めている間は EBS の約 $4/月だけになる。

### 未確認のリスク

- CloudFront は、データの流れない WebSocket をどれだけ保つか。bridge の待機接続は通話がないと無音になる。apply 後に 15 分以上の待機で確かめる
- Twilio の署名検証は公開 URL（`RELAY_PUBLIC_URL`）で計算する。CloudFront の後ろでも合うかを確かめる
