---
name: aws-ops
description: phone-voice-agent の AWS（アカウント 823447272413、東京）を操作する手順と決まりごと。AWS CLI・Terraform・infra/ops/stack.sh を実行するとき、SSO のログイン切れ、AccessDenied、IAM の権限の相談、起動・停止・費用の確認、apply の前後に使う。
---

# AWS の操作（phone-voice-agent）

構成と設計の理由は [docs/milestone-3.md](../../../docs/milestone-3.md)。ここには操作の決まりごとと、実際に起きた失敗の対処だけを書く。

## AWS にあるもの

AWS が受け持つのは WebSocket の中継だけ。Twilio と Colab の bridge は CloudFront（URL は `infra/ops/terraform.sh output -raw public_url`）を通って relay に届く。LiveKit・bridge・agent・モデルは Colab の T4 VM で動き、bridge が `wss://<CloudFront>/bridge` に待機接続を張る。

- ネットワーク: VPC、パブリックサブネット 1 つ、インターネットゲートウェイ、relay のセキュリティグループ（80 番を CloudFront の origin-facing だけに開ける）
- relay: EC2 `pva-relay`（t4g.micro、gp3 10 GB）と、その起動状態。IAM ロールとインスタンスプロファイル `pva-relay`（権限境界 `pva-boundary` 付き）
- CloudFront: 動いている間は relay の公開 DNS 名を、止めている間は S3 バケットをオリジンにする。配布の URL は変わらない
- S3 `pva-artifacts-823447272413`: リリースの tarball（7 日で消える）
- SSM Parameter Store: relay が読むのは `/phone-voice-agent/relay/` だけ。Terraform が `ORIGIN_SECRET` と `RELAY_PUBLIC_URL` を、`stack.sh secrets` が `BRIDGE_TOKEN`、`BROWSER_KEY`、`TWILIO_AUTH_TOKEN` を書く

## 決まりごと

- **課金が始まる・資源を変える操作（`stack.sh up`、`terraform apply`、`destroy`）は、先に `stack.sh plan` の結果と費用を利用者に見せ、明示の承認を得てから実行する。** 承認は操作ごとに取る
- 自動判定で `stack.sh` の実行が拒否されたら、回り道をしない。利用者に `/permissions` で `Bash(infra/ops/stack.sh:*)` を許可してもらうか、`! <コマンド>` で本人に実行してもらう
- 秘密は `~/.config/phone-voice-agent/secrets.env`（権限 600、リポジトリの外）にだけ置く。値を表示しない。コマンドラインの引数やログにも出さない
- Terraform に秘密を渡さない。SSM のパラメーターは `stack.sh secrets` が作る。例外は CloudFront の `X-Origin-Secret` で、state（git 管理）に入る
- `BRIDGE_TOKEN` は Colab の bridge にも同じ値を渡す。`BROWSER_KEY` はブラウザの通話ページ（`/browser/`）に入れる接続キー。どちらも `secrets.env` になければ `secrets` が生成する
- 使い終わったら `stack.sh down` で止める。止めている間の費用は EBS の約 $0.96/月だけ

## 接続

- プロファイルは SSO の `pva`（ロール `pva-operator`、リージョン ap-northeast-1）。default プロファイルはないので、必ず `AWS_PROFILE=pva` か `--profile pva` を付ける
- 確認: `AWS_PROFILE=pva aws sts get-caller-identity`
- ログイン切れ（`Token has expired and refresh failed`）のときは、デバイスコード方式でログインを始め、表示された URL とコードを利用者に渡して承認してもらう。

  ```sh
  aws sso login --profile pva --use-device-code --no-browser   # バックグラウンドで実行し、出力の URL を利用者に見せる
  ```

  利用者が Windows 側でログインしても、WSL の `~/.aws/sso/cache` は更新されない。`~/.aws/sso/cache` の更新時刻で確かめる

## 権限の仕組み

`pva-operator` は IAM Identity Center の許可セットで定義する。AWS 管理ポリシー `PowerUserAccess` と `ReadOnlyAccess`、それにインラインポリシーが付く。インラインポリシーの内容は次のとおり。

- `pva-*` のロールは、**権限境界 `arn:aws:iam::823447272413:policy/pva-boundary` を付けたときだけ**作れる。インスタンスプロファイルも `pva-*` に限る。`iam:PassRole` は EC2 に渡す場合だけ
- IAM ポリシーは作れない・変えられない。境界のポリシー `pva-boundary` を変えるのは管理者
- 東京と us-east-1 以外のリージョンは拒否される（IAM・CloudFront などのグローバルなサービスは除く）
- 支払い・税の操作は拒否される

境界の中身は [infra/iam/pva-boundary.json](../../../infra/iam/pva-boundary.json)。SSM エージェント、`/phone-voice-agent/*` のパラメーターと SSM 経由の復号、リリース用 S3 の取得だけを許す。relay のロールのポリシーはその中の `/phone-voice-agent/relay` だけを読む。relay に新しい権限が要るときは、ロールのポリシー（`infra/terraform/compute.tf`）と境界の両方を広げる。境界は管理者が IAM の画面で新しいバージョンを作って変える。

- 許可セット（Identity Center）と IAM のポリシーは別物。境界は IAM →「ポリシー」に置く独立したポリシーで、許可セットやユーザーにはアタッチしない
- IAM のカスタマー管理ポリシー `pva-operator`（どこにもアタッチされていない古い下書き）は、許可セットの `pva-operator` とは関係がない

## コマンド

| コマンド | すること |
| --- | --- |
| `infra/ops/stack.sh plan [on\|off]` | apply で何が変わるかを表示する（AWS に書き込まない） |
| `infra/ops/stack.sh secrets` | `secrets.env` の `BRIDGE_TOKEN` と `BROWSER_KEY`（なければ生成）、`TWILIO_AUTH_TOKEN` を `/phone-voice-agent/relay/` に書く。値が同じなら書かない。`/phone-voice-agent/` の下で `relay/` 以外にあるパラメーターは消す |
| `infra/ops/stack.sh up` | relay を起動し、CloudFront のオリジンを relay の新しい DNS 名に替え、配備を待ち、コードを配り、`/healthz` が JSON を返すのを確かめ、state を commit して push する。`idle_bridges` は 0 でもよい（bridge は Colab から来る） |
| `infra/ops/stack.sh down` | relay を止め、state を commit して push する |
| `infra/ops/stack.sh destroy` | 全部消す（確認の入力がある）。SSM のパラメーターは残る |
| `infra/ops/terraform.sh <引数>` | 版を固定した Terraform を Docker で動かす（ホストには入れない） |

- どのコマンドも、途中で止まってもやり直せば続きから収束する。部分的に作られた資源も state に残る
- `up` と `down` は push の前に `git pull --rebase --autostash` を行う。上流のあるブランチ（ふつうは `main`）で実行する
- `up` は CloudFront の配備待ちと relay のビルドで数分から 15 分ほどかかる見込み（未実測）。バックグラウンドで実行してログをファイルに残す

## 状態の確かめ方（読み取りだけ）

```sh
infra/ops/terraform.sh state list
AWS_PROFILE=pva aws ec2 describe-instances --filters 'Name=tag:Name,Values=pva-*' \
  --query 'Reservations[].Instances[].[Tags[?Key==`Name`]|[0].Value,InstanceType,State.Name]' --output text
```

relay が動いていれば約 $0.016/時かかっている。

## 費用（東京、730 時間/月）

単価は AWS Price List API（2026-11-24 公開分）の値。t4g.micro $0.0108/時、gp3 $0.096/GB-月、パブリック IPv4 $0.005/時。

| 状態 | 内訳 | 月額 |
| --- | --- | --- |
| 動かしっぱなし | t4g.micro $7.88 + IPv4 $3.65 + gp3 10 GB $0.96 | 約 $12.5 |
| 止めている | gp3 10 GB $0.96（止めると自動割り当ての IPv4 は外れる） | 約 $0.96 |

CloudFront（毎月の無料枠 1 TB・1,000 万リクエストに収まる）、S3（tarball が数個）、SSM の標準パラメーターはほぼ 0。

## 過去の失敗と対処

| 症状 | 原因 | 対処 |
| --- | --- | --- |
| `stack.sh up` が `AWS session ... has expired` で止まる | SSO のトークン切れ | 上の「接続」の手順でログインし直す |
| `iam:CreateRole` が `AccessDenied` | ロールに権限境界が付いていない、または境界のポリシーがない | `aws_iam_role` に `permissions_boundary` を付ける。境界がなければ管理者に `infra/iam/pva-boundary.json` から `pva-boundary` の名前で作ってもらう |
| 境界を作ったはずなのに `pva-boundary` が見つからない | 既存のポリシーを編集した、または別の名前で作った | `aws iam list-policies --scope Local` で名前を確かめる。IAM のポリシーは名前を変えられないので、`pva-boundary` で新規に作り直してもらう |
