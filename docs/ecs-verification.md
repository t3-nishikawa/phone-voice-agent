# ECS 検証: relay を CloudFront VPC Origin + 内部 LB + Fargate で動かす

relay を EC2 ではなく ECS で動かせるかを実機で確かめた（2026-12-04、東京リージョン）。CloudFront の VPC Origin に
指定できるのは NLB、ALB、EC2 だけなので、ECS では内部 LB を前に置く必要がある。内部 NLB と内部 ALB の 2 つの構成を
同じ条件で作って測り、どちらも全項目に合格した。測定後はどちらも destroy した。

- 検証用 Terraform: [infra/terraform-ecs-verify/](../infra/terraform-ecs-verify/)（`lb_type=nlb|alb`）。本番の `infra/terraform/` とは state も VPC も分けてある
- ベンチ: [tools/ecs_verify_bench.py](../tools/ecs_verify_bench.py)、電話 E2E: [tools/e2e.py](../tools/e2e.py)、ブラウザ E2E: [tools/browser_e2e/e2e.py](../tools/browser_e2e/e2e.py)

## 結論

- **ECS で動かすなら NLB と ALB のどちらでもよい。** 性能差は測定誤差の範囲で、時間単価も同じ。NLB のほうが 1 AZ で済み、
  L4 で中身を変えずに流す。ALB は 2 AZ 必須で、今回はタスクの入れ替えが速かった（各 1 回の測定で原因は未確定。
  下の「障害復旧」）
- **24 時間動かすなら現行 EC2 のほうが安い**（月 $12.49 と $30.5）。ECS が安くなるのは、停止中に LB と VPC Origin を
  消す運用で、稼働が月 37 時間未満のときだけ
- 判断の目安: 常時稼働なら EC2 のまま。間欠稼働で、デプロイをコンテナに揃えたいなら ECS + NLB

## 構成

```
Twilio / bridge ──https/wss──▶ CloudFront ──VPC Origin (http:80)──▶ 内部 NLB または ALB ──▶ Fargate タスク :8080
                                                (プライベートサブネット)      (パブリックサブネット)
```

- **NAT も VPC Endpoint も置かない。** タスクはパブリックサブネットに置いて `assign_public_ip=true` にし、ECR、SSM、
  CloudWatch Logs へは IGW 経由で出る。NAT（月 $45 超）や Endpoint 4 個（月 $41）を置くと総額が 2〜3 倍になる。
  タスクの SG の受信は LB の SG からの 8080 番だけ。公開 IP:8080 に直接 curl してもタイムアウトする（両構成で確認）。
  なおセキュリティ要件上タスクへ公開 IP を付与できない場合はプライベートサブネット配置も可能であり、その場合の経路別コストは下の「プライベートサブネット配置時の経路比較」に示す
- **LB はプライベートサブネットに置く。** VPC に IGW があることは VPC Origin の必須条件（VPC 自体には IGW を付けてある）
- **LB の SG は `CloudFront-VPCOrigins-Service-SG` からの 80 番だけを受ける。** この SG は最初の VPC Origin を作ったときに
  CloudFront が VPC 内に作るので、Terraform では VPC Origin の作成後に data source で引いて参照する
- **`X-Origin-Secret` は多層防御として残す。** CloudFront がカスタムヘッダーで付け、relay の `OriginSecretMiddleware` が確かめる
- **タスクは 1 つだけにする。** `BridgePool` は relay のメモリ上にあり、bridge の待機接続を持つタスクと通話が届くタスクが
  ずれると `no idle bridge` で切れる。そのため `desired_count=1`、`deployment_minimum_healthy_percent=0`、
  `deployment_maximum_percent=100` にする。その代わりタスクの入れ替え中は止まる（StopTask からの復旧は NLB で 199.7 s、
  ALB で 100.8 s だった）
- **NLB の IP ターゲットは `preserve_client_ip=false` を明示する。** 実機接続前の見直しで落とし穴として入れた設定で、
  この値で動くことを確かめた（`true` での挙動は試していない）。あわせて `connection_termination=true`、`deregistration_delay=10` にし、ALB は `idle_timeout=300` にした
- タスク: Fargate ARM64、0.25 vCPU / 512 MiB。イメージは `docker buildx build --platform linux/arm64 --push relay/` で ECR へ
- AZ: NLB は apne1-az4（ap-northeast-1a）の 1 AZ。ALB は 2 AZ 必須なので apne1-az4 と apne1-az1（ap-northeast-1c）。
  VPC Origin が使えない apne1-az3 は避ける

## 実測結果（NLB と ALB）

どちらも同じ手順・同じイメージ・同じテストで測った。ローカルの compose（LiveKit + agent + mock_models + bridge）の
bridge を検証用 CloudFront の `/bridge` につなぎ、電話 E2E とブラウザ E2E は mock モデルで回した。

| 項目 | NLB（1 AZ） | ALB（2 AZ） |
|---|---|---|
| `GET /healthz` TTFB（N=30） p50 / p95 / p99 | 10.47 / 52.83 / 56.60 ms | 10.99 / 26.43 / 45.78 ms |
| `POST /twiml` 正しい署名 TTFB（N=30） | 13.58 / 19.16 / 19.68 ms | 10.98 / 17.48 / 18.02 ms |
| `POST /twiml` 誤った署名 TTFB（N=30、HTTP 403） | 10.25 / 18.57 / 19.64 ms | 10.00 / 14.76 / 15.59 ms |
| WebSocket エコー RTT（N=50） | 15.96 / 16.62 / 16.93 ms | 15.09 / 16.19 / 17.58 ms |
| 20 ms フレームの到着間隔ジッタ（N=249） | 0.27 / 1.24 / 3.69 ms | 0.39 / 2.23 / 3.78 ms |
| フレーム欠落 / 40 ms 超の間隔 | 0/250 / 0 | 0/250 / 0 |
| アイドル WebSocket の維持 | 65.02 s（PONG 4 回） | 65.01 s（PONG 4 回） |
| `/bridge` 誤トークン | HTTP 403 | HTTP 403 |
| 公開 IP:8080 への直接アクセス | タイムアウト（5.033 s、curl exit 28） | タイムアウト（5.001 s、curl exit 28） |
| 電話 E2E（5 通話） | 5/5 合格 | 5/5 合格 |
| 発話終了 → 最初の応答（中央値、範囲） | 0.907 s（0.892〜0.917） | 0.924 s（0.897〜0.950） |
| 割り込み → clear（中央値、範囲） | 0.838 s（0.826〜0.860） | 0.854 s（0.833〜0.859） |
| ブラウザ E2E 正常系 | 合格（送信ペース 100.1%） | 合格（送信ペース 100.1%） |
| ブラウザ E2E 誤キー | 0.4 s で拒否、idle_bridges 2 のまま | 0.5 s で拒否、idle_bridges 2 のまま |
| 障害復旧（StopTask → idle_bridges が 2 に戻るまで） | 199.703 s | 100.828 s |
| 　うち旧タスクの停止完了まで | 144.5 s | 59.6 s |
| 　うち新タスク起動 → ターゲット登録 | 30 s | 28 s |
| VPC Origin の作成時間（参考） | 10 分 14 秒 | 8 分 9 秒 |

読み方:

- 各項目 1 回の測定で、N は 30〜50 しかない。数 ms の差を優劣として読まないこと。NLB の `/healthz` p95 52.83 ms は
  少数の外れ値によるもので、同じ回の `/twiml` には出ていない
- 電話 E2E の差（中央値で 17 ms）は、mock モデルの応答時間と LiveKit の処理に比べて小さく、構成の差とは言えない
- 障害復旧の差は、LB が新しいターゲットを通すまでの時間ではなく、主に**旧タスクの停止完了までの時間**から来ている。
  `deployment_maximum_percent=100` なので、新タスクは旧タスクが止まってから起動する。NLB では停止の開始から完了までに
  144.5 s かかり、ALB では 59.6 s だった（ECS のタスクの stoppingAt / stoppedAt）。新タスクの起動から登録までは
  ほぼ同じ（30 s と 28 s）。`lb.tf` のヘルスチェックと `deregistration_delay=10` は両構成で共通だが、実効値を記録したのは
  ALB（間隔 30 s、healthy 3 回）だけで、NLB の実効値は記録していない。1 回ずつの測定なので原因は確定していない
- ブラウザ E2E の送信ペースは、WSL の壁時計のずれを避けるため monotonic 時計で測った版（標準の e2e.py との差は
  cadence の時間計測だけ）で判定した。NLB の回では標準版がこのずれで 3 回中 2 回不合格になったため、両構成とも
  monotonic 版で測っている
- 両構成とも同じ relay イメージ（manifest `sha256:f587d836…`）を使った

## コスト（東京リージョン、月 730 時間）

単価は AWS Price List API（2026-11-25〜12-03 版）の値。Fargate ARM vCPU $0.04045/h、メモリ $0.00442/GB-h、
ALB / NLB とも $0.0243/h、パブリック IPv4 $0.005/h。

| 構成 | 1 時間あたり | 24 時間稼働の月額 | 停止中①（LB を残し desired=0） | 停止中②（LB と VPC Origin を消す） |
|---|---|---|---|---|
| ECS Fargate ARM + NLB | $0.0416 | $30.5 | $17.7 | 約 $0.05 |
| ECS Fargate ARM + ALB | $0.0416 | $30.5 | $17.7 | 約 $0.05 |
| ECS Fargate Spot ARM + NLB / ALB | $0.0330 | $24.3 | $17.7 | 約 $0.05 |
| 現行 EC2 t4g.micro（LB なし） | $0.0158 | $12.49 | $0.96（EBS） | — |
| ECS on EC2 t4g.micro + LB | $0.0401 | $32.3 | $20.6 | $2.88（EBS 30 GB） |

- 内訳: Fargate（0.25 vCPU / 0.5 GB）月 $9.00、LB の時間課金 月 $17.74、タスクの公開 IPv4 月 $3.65。
  LCU / NLCU は通話を 24 時間流し続けても ALB で月 $1.05、NLB で月 $0.79 で、実際の使い方では月 $0.1 未満
- **EC2 との損益分岐: 0.96 ÷ (0.0416 − 0.0158) ≒ 月 37 時間。** 停止中に LB と VPC Origin を消す運用で、
  稼働が月 37 時間未満なら ECS のほうが安い（ECS の停止中の約 $0.05 を差し引くと約 35 時間）。その代わり起動のたびに VPC Origin の作成と CloudFront の反映で
  10〜15 分余計にかかる（今回の実測で VPC Origin 8〜10 分 + 配信 3 分強）
- Fargate Spot は中断されると通話と待機中の bridge をすべて失う。節約は月 $6 程度なので、電話の受け口には勧めない
- 未検証: Fargate Spot ARM の東京単価は Price List API になく、2024 年 9 月の記事の値（vCPU $0.0122/h、メモリ $0.00133/GB-h）で
  計算した。CloudFront VPC Origin 自体に追加料金がないことは、公式ドキュメントでは確認できていない

### プライベートサブネット配置時の経路比較（東京、月 730 時間）

タスクにパブリック IP を一切付けない要件がある場合は、ECS タスクもプライベートサブネットへ配置できる。その際、ECR（`ecr.api` / `ecr.dkr` / S3）・SSM（`ssm`）・CloudWatch Logs（`logs`）への外向き HTTPS 経路として次の 3 案が考えられる。

| タスク配置と外向き経路 | 追加コスト（純増/月） | 24 時間稼働の月額合計 | トレードオフ |
|---|---:|---:|---|
| パブリックサブネット + 公開 IP（本検証構成） | 基準（IPv4 $3.65 込み） | **$30.5** | 最安。SG で LB:8080 のみ許可のため外部直接到達は不可（実測確認済み） |
| プライベートサブネット + VPC Endpoint 4 種 + S3 Gateway EP | +$37.23（EP $40.88 − IPv4 $3.65） | $67.7 | インターネット非経由の完全閉域。間欠稼働で停止時に EP も消す場合は稼働 $0.0926/h・停止約 $0.05 |
| プライベートサブネット + NAT Gateway（1 AZ） | +$41.61+（NAT $45.26 + 転送費 − IPv4 $3.65） | $72.1+ | 構成は単純だが最も高価 |
| プライベートサブネット + NAT インスタンス（`fck-nat t4g.nano`） | +$4.09（EC2+IPv4+EBS $7.74 − IPv4 $3.65） | $34.6 | 安いが、EC2 管理を無くすための ECS 移行なのに NAT 用 EC2 が復活してしまう |

## IAM の要件

ECS 構成を apply するには、管理者による次の 2 点の変更が必要だった（2026-12-04 に反映済み）。

1. **`pva-operator` 許可セットの `iam:PassRole` に `ecs-tasks.amazonaws.com` を加える。** 変更前は EC2 に渡す場合だけで、
   ECS のタスク実行ロールを渡せず、タスク定義の登録とサービスの作成ができなかった
2. **権限境界 `pva-boundary` を v2 にする。** v1（[infra/iam/pva-boundary.json](../infra/iam/pva-boundary.json)）に次を加えた
   - `ecr:GetAuthorizationToken`（Resource `*`）
   - `ecr:BatchCheckLayerAvailability`、`ecr:GetDownloadUrlForLayer`、`ecr:BatchGetImage`（`repository/pva-*`）
   - `logs:CreateLogStream`、`logs:PutLogEvents`（`log-group:/ecs/pva-*`）

タスク実行ロール `pva-ecs-verify-exec` は境界付きで作り、ECR の pull、ログ出力、`/phone-voice-agent/ecs-verify/*` の
`ssm:GetParameters`、SSM 経由の `kms:Decrypt` だけを許す。relay は AWS の API を呼ばないので task role は付けない。
リポジトリ内の `pva-boundary.json` は v1 のままで、AWS 上の既定バージョンは v2。ECS を本番に採るなら、このファイルも
v2 に合わせる。

## 本番に採る場合に変わること

- デプロイの流れが、S3 に tar を置いて SSM Run Command で compose を動かす方式から、arm64 イメージを ECR に push して
  ECS サービスを更新する方式に変わる。`bootstrap.sh`、`remote-deploy.sh`、S3 の releases は不要になる
- ECS の `secrets` は参照先の SSM パラメーターが 1 つでも欠けるとタスクが起動しない。`stack.sh secrets` は
  `TWILIO_AUTH_TOKEN` が空だと書き込まないので、パラメーターを必ず作るようにする
- VPC Origin を消す前に、CloudFront 配信の更新が反映され終わっている必要がある（検証用は `wait_for_deployment = true`）

## 後片付けの確認

両構成とも `terraform destroy` で 36 リソースを消し、AWS CLI で次の残存が 0 件であることを確かめた。

- ECS クラスタ（一覧から消え、記録は INACTIVE）、有効なタスク定義、ECR リポジトリ `pva-ecs-verify-relay`
- ELBv2 のロードバランサーとターゲットグループ（`pva-ecs-verify-nlb` / `-alb`）
- CloudFront 配信、VPC Origin、カスタムのオリジンリクエストポリシー
- VPC `pva-ecs-verify` と、その中の ENI
- CloudWatch Logs `/ecs/pva-ecs-verify`、SSM `/phone-voice-agent/ecs-verify/*`、IAM ロール `pva-ecs-verify-exec`
- ローカルの compose のコンテナとネットワーク

本番の `infra/terraform/terraform.tfstate` は検証前後で sha256 が一致し、本番の CloudFront 配信のメタデータ
（最終更新時刻を含む）も変わっていない。
