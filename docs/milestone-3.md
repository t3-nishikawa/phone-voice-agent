# マイルストーン 3: AWS 本番構成と Colab の自動起動

> 2026-11-29 に構成を変えた。ngrok をやめ、AWS には relay だけを残して、bridge・LiveKit・agent・モデルを Colab に移した。
> 今の構成は [milestone-4.md](milestone-4.md)。この文書の「B. AWS」と本番の結果は、変更前の記録として残す。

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

### A の結果（2026-11-29、Colab T4 で実測）

`cd colab/ops && uv run python ops.py e2e` が 5/5 で合格した（`--expect-words 大男`）。

| 項目 | 値 |
| --- | --- |
| 発話終了 → 最初の返答フレーム | 中央値 2.961 秒（最小 2.941、最大 3.115）。マイルストーン 2 は 3.224 秒で、差は実行ごとのばらつきの範囲 |
| gateway の中 | STT 0.673 秒、LLM の最初のトークン 0.055 秒、TTS の最初の音声 0.191 秒 |
| `up`（起動 → 公開） | 484.5 秒。内訳は作成 3.6、依存の導入 173.4、モデルの読み込み 294.3、ngrok 3.9。5 回の起動で 6〜10 分 |
| E2E 5 通話 / `down` | 88.6 秒 / 5.2 秒 |
| 費用 | 1 回の E2E（T4 約 10 分）で 0.17 CU。1 時間あたり約 1 CU（推定） |

確かめたこと:

- 終了後は毎回 `colab sessions` が空で、稼働中のランタイムは 0
- `serving` のときの 2 回目の `up` は 0.86 秒で URL を返すだけ。何も動いていないときの `down` は何もせず終わる
- TTL で VM が止まる。ローカルのプロセスを SIGKILL しても、期限の 25 秒後には VM が消えていた
- Ctrl-C でも compose の停止と `down` が走る
- 秘密の値は `colab log` にも holder のログにも出ない（`ops.py check-log` が毎回確認する）

設計からの変更:

- **状態 `stranded` を足した**: VM はあるが、gateway も holder も動いていない（holder が落ちた後など）。`up` はこれを止めてから起動し直す
- **VM は TTL で自分を終える**: Colab の無操作判定を待たず、`google.colab.runtime.unassign()` を呼ぶ。exec が固まったときのために、VM 上の別プロセスも期限の 15 秒後に同じことをする。TTL は `up` から数える
- **止めた VM が ngrok のドメインを 1〜2 分持ち続ける**: `down` の直後の `up` が、古い VM の gateway を新しいものと取り違えた。ngrok の応答に `X-Colab-Endpoint` を付け、いまのセッションのものだけを健康とみなすようにした
- **モデルは毎回 `/content` に取り直す**: `colab drivemount` はブラウザーでの同意が要り、ヘッドレスでは失敗する。約 6.2GB で、起動のたびに 1〜3 分かかる
- **`tools/e2e.py` は `MODELS_API_KEY` を環境変数から読む**: キーをプロセスの一覧に出さないため

未確認: 1 時間を超える exec。VM のアクセストークンは 1 時間で切れるので、接続が切れる可能性がある。切れても gateway が応答している間は、holder は `/healthz` を見て動かし続ける設計だが、実際には試していない。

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
- オリジンの DNS 名は、起動状態の変更の後に読むデータソースから取る。`power = off` のときは固定の名前（自分の S3 バケット。理由は「B の結果」）にする
- `infra/ops` の `up` は `terraform apply -var power=on` → CloudFront の配備完了を待つ → コードを配る → `/healthz` を確認 → state を commit して push する。
  `down` は `power=off` で apply して、state を commit して push する

### state

- backend は local。`infra/terraform/terraform.tfstate` を git に入れる。`.terraform/` は入れない。`.terraform.lock.hcl` は入れる
- 操作する人は 1 人なので、ロックは使わない。`up` と `down` は push の前に `git pull --rebase` する
- Terraform はホストに入れず、版を固定した公式の Docker イメージで動かす（`~/.aws` をマウントし、`AWS_PROFILE=pva`）

### 費用（東京、月額）

単価は AWS Price List API（`aws pricing get-products`、2026-11 の価格）から取った。1 か月は 730 時間とする。

| 項目 | 単価 | 24 時間 365 日 | 停止中 |
| --- | --- | --- | --- |
| t4g.medium（voice-infra） | $0.0432/時 | $31.54 | $0 |
| t4g.micro（relay） | $0.0108/時 | $7.88 | $0 |
| t4g.nano（NAT） | $0.0054/時 | $3.94 | $0 |
| パブリック IPv4 2 個（relay と NAT） | $0.005/時 | $7.30 | $0（停止すると解放される） |
| EBS gp3 34 GB（voice 20、relay 10、NAT 4） | $0.096/GB 月 | $3.26 | $3.26 |
| CloudFront | 無料枠（月 1 TB、1,000 万リクエスト）の中 | $0 | $0 |
| S3、SSM パラメーター（標準）、Session Manager | | 1 セント未満 | 1 セント未満 |
| 合計 | | **約 $53.9** | **約 $3.3** |

- 動かしている 1 時間ごとに約 $0.069 かかる。1 日 2 時間を 30 日なら、停止中の分と合わせて月 $7.4 ほど。
- 3 台とも T4g の既定の unlimited クレジットで動く。t4g.medium の CPU ベースラインは 1 vCPU あたり 20%。
  これを超え続けると $0.04/vCPU 時が加わる（Price List）。agent の待機中の CPU は x86 で 1 コアの約 6%（Graviton では未測定）。
- NAT からインターネットへの転送は $0.114/GB。AWS の無料枠の月 100 GB を超えたときだけかかる。
  通話 1 時間の音声は Twilio 向けと Colab 向けを合わせて 0.1〜0.2 GB ほどの見積もり（未測定）。

### 未確認のリスク

- CloudFront は、データの流れない WebSocket をどれだけ保つか。bridge の待機接続は通話がないと無音になる。apply 後に 15 分以上の待機で確かめる
- Twilio の署名検証は公開 URL（`RELAY_PUBLIC_URL`）で計算する。CloudFront の後ろでも合うかを確かめる

## B の結果（`terraform plan` まで）

apply はしていない。AWS への書き込みもしていない。CloudTrail の `ReadOnly=false` のイベントは、作業中の東京と us-east-1 で 0 件だった。

### ファイル

| ファイル | 中身 |
| --- | --- |
| `infra/terraform/` | ルートモジュール。`terraform.tfstate` は最初の apply で作られ、git に入る |
| `infra/terraform/bootstrap.sh` | user_data。Docker、Compose、buildx を版とチェックサムを固定して入れる |
| `infra/ops/terraform.sh` | `hashicorp/terraform:1.17.2` をダイジェストで固定して動かす。`~/.aws` をマウントし、`AWS_PROFILE=pva` を渡す |
| `infra/ops/stack.sh` | `secrets`、`up`、`down`、`plan`、`destroy` |
| `infra/ops/remote-deploy.sh` | インスタンスの上で SSM Run Command から動く。リリースを展開し、SSM から `.env` を書き、compose を起動する |
| `infra/relay/compose.yml` | relay を :80 で動かす本番の定義 |

版: Terraform 1.17.2、AWS provider 6.73.0、random 3.9.1、`al2023-ami-2023.12.20261120.0-kernel-6.18-arm64`、
`fck-nat-al2023-hvm-1.4.0-20261109-arm64-ebs`、`docker-25.0.18-1.amzn2023.0.4`、Compose v5.7.1、buildx v0.38.2。
`.terraform.lock.hcl` には linux_amd64 と linux_arm64 のハッシュを入れた。Docker のイメージはホストに合わせてどちらかで動く。

### plan

`infra/ops/stack.sh plan on` は 42 個のリソースを作る。内訳は VPC とネットワークが 18、IAM が 8、EC2 が 6（インスタンス 3、起動状態 3）、
CloudFront が 2、S3 が 4、SSM パラメーターが 3、`random_password` が 1。

オリジンの追従は plan の出力 `origin_domain` で見える。

- `power=on`: `origin_domain = (known after apply)`。`data.aws_instance.relay[0]` は apply の中で読まれる
- `power=off`: `origin_domain = "pva-artifacts-823447272413.s3.ap-northeast-1.amazonaws.com"`。relay のデータソースは読まない

何もない状態の plan では、インスタンスがまだないので値が決まらないのは当然である。止まっているインスタンスを起動する場合も 1 回の apply で
新しい名前を拾うことは、同じ Terraform で組んだ小さなモデル（`terraform_data` が起動状態、`local_file` が DNS 名）で確かめた。
停止中に名前を変えてから `plan -var power=on` すると、データソースは
`(depends on a resource or a module with changes pending)` として apply まで読まれない。1 回の apply で新しい名前が出力に入り、次の plan は `No changes` になる。

### 設計からの変更

- **パブリック IP はサブネットの `map_public_ip_on_launch` で付ける。** インスタンスの `associate_public_ip_address = true` は使えない。
  provider 6.73.0 は止まったインスタンスでこの属性を `false` と読む（`ec2_instance.go` の read 処理）。この属性は ForceNew なので、
  止めた後の plan は relay を作り直そうとする。
- **止めている間のオリジンは、自分の S3 バケットの名前にした。** 仮の名前ではない。relay が止まると、その古いパブリック IP は
  他のアカウントのインスタンスに渡ることがある。そこへ `X-Origin-Secret` を送らないためである。非公開のバケットは 403 を返す。
  存在しない名前（`.invalid` など）を CloudFront が受け付けるかは、書き込みなしでは確かめられない。
- **オリジンリクエストポリシーに `Authorization` を入れた。** CloudFront は GET の `Authorization` を外してからオリジンに送る
  （AWS のドキュメント「HTTP request headers and CloudFront behavior」）。bridge の `/bridge` への WebSocket のアップグレードは GET で、
  Bearer トークンをこのヘッダーで送る。入れないと bridge は relay につながらない。ほかには `X-Twilio-Signature`、`Sec-WebSocket-Key`、
  `Sec-WebSocket-Version`、`Sec-WebSocket-Protocol`、`Sec-WebSocket-Extensions` を渡し、クエリ文字列はすべて渡す。キャッシュポリシーは CachingDisabled のまま。
- **user_data で buildx v0.38.2 も入れる。** AL2023 の docker RPM に付く buildx は 0.12.2 で、Compose v5.7.1 は
  `compose build requires buildx 0.17.0 or later` で止まる。AL2023 のコンテナで実際に起きた。
- **SSM のパスを役割で分けた。** `/phone-voice-agent/shared/`（`BRIDGE_TOKEN`）、`/phone-voice-agent/relay/`、`/phone-voice-agent/voice/` の 3 つ。
  IAM はパス単位で許すので、インターネットに面した relay は `MODELS_API_KEY` と LiveKit の鍵を読めない。
  Terraform が書くのは `relay/ORIGIN_SECRET`、`relay/RELAY_PUBLIC_URL`、`voice/RELAY_BRIDGE_URL` の 3 つで、残りは `stack.sh secrets` が書く。
  `voice/MODELS_BASE_URL` は `NGROK_DOMAIN` から作る。
- **CloudFront の配備は apply では待たない**（`wait_for_deployment = false`）。`up` が `aws cloudfront wait distribution-deployed` で待つ。`down` は待たずに終わる。
- オリジンの応答タイムアウトは 60 秒にした（既定は 30 秒）。WebSocket に効くかはドキュメントに書かれていない。

### `up` と `down`

`up` は次の順に進む。途中で落ちても、もう一度実行すれば同じ状態に収まる。

1. 前の実行が commit せずに落ちて state が変わっていたら commit し、`git pull --rebase --autostash` する。
2. `terraform apply -var power=on` で起動し、CloudFront の配備を待つ。
3. `HEAD` の `relay`、`voice-infra`、`infra/ops`、`infra/relay`、`infra/terraform/bootstrap.sh` を `git archive` で固め、
   `s3://<バケット>/releases/<sha>.tar.gz` に上げる（7 日で消える）。state は `ORIGIN_SECRET` を含むので入れない。
4. 2 台が SSM に Online になるのを待ち、`AWS-RunShellScript` で `remote-deploy.sh <relay|voice> <sha>` を動かす。
5. `https://<CloudFront>/healthz` が `idle_bridges` 1 以上を返すまで待つ。bridge → NAT → CloudFront → relay の待機接続が張れた証拠になる。
6. 終了時（失敗しても）state を commit して push する。

`down` は手順 1 の後に `power=off` で apply し、state を commit して push する。`destroy` は `phone-voice-agent` と打たせてから消す。
`secrets` が書いた SSM パラメーターは `destroy` の後も残る。

`remote-deploy.sh` は役割の `.env.example` を元に、SSM にあるキーだけを置き換えた `.env`（権限 600）を書く。
`change-me` などの仮の値が残っていたら compose を起動せずに止まる。同じリリースで再実行しても、コンテナは再起動しない。

### 確かめたこと

| 対象 | 方法 | 結果 |
| --- | --- | --- |
| `fmt -check`、`validate`、`plan`（on と off） | 実アカウントに対して実行 | すべて成功。42 個 |
| `bootstrap.sh` | `amazonlinux:2023` arm64（AMI と同じ 2023.12.20261120）で 2 回 | 2 回目は何も変えない。Compose v5.7.1、buildx v0.38.2 |
| `remote-deploy.sh` | 特権の `amazonlinux:2023`（amd64）で dockerd 25.0.18 を動かし、偽の `aws` で SSM を返す | relay と voice が起動し `/healthz` は `idle_bridges: 2`。再実行で再起動なし。新しいリリースで古いものを削除。`ORIGIN_SECRET` を入れるとヘッダーなしの `/twiml` は 403、ありは 200。秘密が欠けると compose の前で止まる |
| `stack.sh secrets` | 偽のパラメーターストアと仮の `secrets.env` | 3 つのキーを生成し、既存のキーは変えない。権限は 600。2 回目は書き込み 0 |
| `stack.sh` の state の扱い | 偽の terraform と bare リポジトリ | 落ちた実行の state を先に commit し、無関係な編集は autostash で残る |
| arm64 イメージ | `docker buildx build --platform linux/arm64`（qemu） | 3 つともビルドでき、ネイティブのモジュールを aarch64 で import できた（下の表） |

| イメージ | ビルド時間（qemu） | 大きさ | 待機中のメモリ（qemu、`docker stats`） |
| --- | --- | --- | --- |
| relay | 13 秒 | 320 MB | 78 MiB |
| bridge | 11 秒 | 556 MB | 106 MiB |
| agent | 102 秒 | 2.85 GB | 1.35 GiB（同じ条件の x86 ネイティブでは 1.00 GiB） |

メモリは 4 つ（livekit-server、agent、bridge、relay）を compose で起動し、agent が LiveKit に登録されてから 4 分後に測った。
agent のメモリの大半はターン検出モデルを読む推論プロセス（約 800 MB）。qemu の値はエミュレーターの分だけ多い。
livekit-server は 69 MiB。voice の 3 つを合わせて待機中は 1.2〜1.5 GiB で、t4g.medium の 4 GiB に収まる。Graviton の実機では測っていない。

### apply の後でしか確かめられないこと

- **CloudFront 越しの待機 WebSocket の寿命。** CloudFront のクォータの表では、オリジンから 10 分データが来ないと接続を閉じる。
  bridge（aiohttp の `heartbeat=20`）と relay（uvicorn の既定）はどちらも 20 秒ごとに ping を送るので、閉じないはず。
  `up` の後 15 分以上待って、`/healthz` の `idle_bridges` が 2 のままかを見る。
- **Twilio の署名。** relay は `RELAY_PUBLIC_URL`（`https://<CloudFront>`）にパスとクエリを足した URL で計算する。CloudFront はパスとクエリをそのまま渡し、
  `X-Twilio-Signature` も渡す。実際の着信で `/twiml` と `/twilio` が 403 にならないかを見る。`TWILIO_AUTH_TOKEN` はまだ `secrets.env` にない。
  ない間、relay は署名を検証しない。
- `Authorization` が WebSocket のアップグレードでも渡ること。ドキュメントは GET 全般について書いており、WebSocket には触れていない。`/healthz` の `idle_bridges` で分かる。
- fck-nat の単一 ENI の構成で、プライベートサブネットからインターネットに出られること。SSM エージェントが NAT 越しに登録されること。
- 止めている間の CloudFront → S3（HTTP）が 403 を返すこと。
- t4g.medium の上での agent の初回ビルドの時間（qemu では 102 秒）。`--wait-timeout` は 900 秒。

## 本番での結果（2026-11-29）

初回の apply は `iam:CreateRole` の `AccessDenied` で止まった。ロールに権限境界 `pva-boundary` を付けていなかったため（次の節）。
境界を付け、管理者が境界のポリシーを作った後の `up` は成功した。

E2E は手元の偽 Twilio から `wss://<CloudFront>` に向けて流した。LiveKit の API（通話後にルームが消えたかの確認）には、SSM のポート転送
（`AWS-StartPortForwardingSession`、ローカル 17880 → voice の 7880）で届かせた。モデルは `colab/ops` で起動した Colab の T4。

```sh
set -a; . ~/.config/phone-voice-agent/secrets.env; set +a   # LIVEKIT_API_KEY/SECRET と MODELS_API_KEY を環境変数で渡す
uv run python e2e.py --relay-url https://<CloudFront> --livekit-url http://127.0.0.1:17880 \
  --models-url https://<NGROK_DOMAIN> --expect-words 大男 --calls 5
```

| 項目 | 結果 |
| --- | --- |
| E2E 5 通話 | 5/5 合格。発話終了 → 最初の返答フレームは中央値 3.121 秒（最小 3.009、最大 3.203）。Colab をローカルの構成から使ったときは 2.961 秒で、差の約 0.16 秒は手元 → CloudFront → AWS の経路の分（推定） |
| bridge → NAT → インターネット → CloudFront → relay | 通る。`/healthz` の `idle_bridges` が 2。`Authorization` は WebSocket のアップグレードでも渡る |
| relay への直接アクセス | 応答なし（セキュリティグループで遮断） |
| 待機 WebSocket の寿命 | 最後の通話から 16.5 分、bridge のログは 0 行（切断も再接続もなし）、`idle_bridges` は 2 のまま |
| SSM | 両方のサーバーが NAT 越しに登録された |
| 配備（SSM のコマンド） | voice 75 秒（agent の arm64 イメージのビルドを含む）、relay 18 秒 |
| 止めている間 | CloudFront の反映が終わった後、`/healthz` は 403（S3）。反映中は古いオリジンに向いたエッジでタイムアウトになる |

未確認: Twilio の実際の着信と署名の検証。`TWILIO_AUTH_TOKEN` がまだない。

### 権限境界 `pva-boundary`（管理者が 1 回だけ作る）

SSO のロール `pva-operator` は、権限境界 `pva-boundary` を付けた `pva-*` のロールだけを作れる。
境界のポリシー自体は operator には作れないので、管理者が [infra/iam/pva-boundary.json](../infra/iam/pva-boundary.json) から作る。
中身は、サーバーが使う範囲だけ。SSM エージェントの動作、`/phone-voice-agent/*` のパラメーターの読み取りと SSM 経由の復号、リリース用 S3 からの取得。

```sh
aws iam create-policy --policy-name pva-boundary --policy-document file://infra/iam/pva-boundary.json --profile <管理者のプロファイル>
```

境界を変えるときは `aws iam create-policy-version --set-as-default` を管理者が実行する（operator には禁止されている）。
