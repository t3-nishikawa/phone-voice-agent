import sys

from report_kit import *  # noqa: F403

OUT = sys.argv[1]


def architecture():
    d = Drawing(170 * mm, 112 * mm)
    W = 170 * mm
    dark = colors.HexColor("#52606d")
    box(d, 4, 272, 70, 28, "発信者", "電話（PSTN）")
    box(d, 100, 272, 90, 28, "Twilio", "番号 + Media Streams")
    box(d, 250, 272, 120, 28, "CloudFront", "*.cloudfront.net の証明書")
    arrow(d, 74, 286, 100, 286)
    arrow(d, 190, 286, 250, 286)
    label(d, 220, 290, "wss", anchor="middle")
    d.add(Rect(4, 6, 400, 250, rx=6, ry=6, fillColor=colors.HexColor("#f7f9fc"), strokeColor=LINE, strokeWidth=1))
    label(d, 10, 12, "AWS VPC（東京、1 AZ）  Terraform で構築、stack.sh で起動・停止", size=7, bold=True)
    d.add(Rect(14, 172, 380, 72, rx=4, ry=4, fillColor=colors.HexColor("#eef6ee"), strokeColor=colors.HexColor("#9cc5a1"), strokeWidth=0.8))
    label(d, 94, 234, "パブリックサブネット（0.0.0.0/0 → IGW）", size=6.5)
    box(d, 30, 182, 110, 32, "NAT インスタンス", "fck-nat t4g.nano")
    box(d, 250, 182, 130, 32, "relay  t4g.micro", "/twiml /twilio /bridge")
    arrow(d, 330, 272, 330, 214)
    label(d, 336, 246, "HTTP + X-Origin-Secret")
    d.add(Rect(14, 30, 380, 132, rx=4, ry=4, fillColor=colors.HexColor("#fdf3e7"), strokeColor=colors.HexColor("#e0b47a"), strokeWidth=0.8))
    label(d, 20, 36, "プライベートサブネット（0.0.0.0/0 → NAT）  voice-infra t4g.medium（docker compose）", size=6.5)
    box(d, 24, 62, 110, 48, "bridge", "μ-law ⇔ PCM 変換")
    box(d, 160, 62, 80, 48, "LiveKit", "単一ノード")
    box(d, 266, 62, 124, 48, "agent", "VAD・ターン検出")
    arrow(d, 134, 86, 160, 86)
    arrow(d, 240, 86, 266, 86)
    label(d, 147, 90, "WebRTC", size=5.5, anchor="middle")
    arrow(d, 79, 110, 85, 182)
    label(d, 88, 140, "外向き WSS（待機 2 本）")
    d.add(Line(85, 214, 85, 262, strokeColor=dark, strokeWidth=1, strokeDashArray=[2, 2]))
    d.add(Line(85, 262, 280, 262, strokeColor=dark, strokeWidth=1, strokeDashArray=[2, 2]))
    arrow(d, 280, 262, 280, 272)
    label(d, 180, 264.5, "インターネット経由 → CloudFront → IGW → relay", size=6, anchor="middle")
    d.add(Rect(418, 40, 64, 110, rx=4, ry=4, fillColor=colors.HexColor("#eef1fb"), strokeColor=colors.HexColor("#5b6fb5"), strokeWidth=1))
    label(d, 450, 134, "Colab T4", size=8, bold=True, anchor="middle", color=INK)
    label(d, 450, 120, "gateway", anchor="middle")
    label(d, 450, 106, "STT: whisper", size=6, anchor="middle")
    label(d, 450, 94, "LLM: gemma3", size=6, anchor="middle")
    label(d, 450, 82, "TTS: SBV2", size=6, anchor="middle")
    label(d, 450, 56, "colab/ops で", size=5.5, anchor="middle")
    label(d, 450, 48, "自動起動・停止", size=5.5, anchor="middle")
    arrow(d, 390, 86, 418, 86)
    label(d, 404, 74, "ngrok", size=6, anchor="middle")
    d.scale(W / 486, W / 486)
    d.width, d.height = W, 305 * W / 486
    return d


def colab_states():
    d = Drawing(170 * mm, 16 * mm)
    W = 170 * mm
    names = [("absent", "VM なし"), ("creating", "colab new"), ("provisioning", "依存の導入"), ("serving", "gateway + ngrok"), ("stopping", "colab stop")]
    for i, (name, sub) in enumerate(names):
        box(d, 4 + i * 96, 4, 80, 30, name, sub, fill="#eef1fb" if name == "serving" else "#ffffff")
        if i:
            arrow(d, 4 + i * 96 - 16, 19, 4 + i * 96, 19)
    d.scale(W / 486, W / 486)
    d.width, d.height = W, 40 * W / 486
    return d


doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
                        title="電話音声エージェント環境 構築レポート", author="phone-voice-agent")


def footer(canvas, doc_):
    canvas.saveState()
    canvas.setFont("JP", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(20 * mm, 10 * mm, "電話音声エージェント環境 構築レポート（2026-11-29）")
    canvas.drawRightString(190 * mm, 10 * mm, str(doc_.page))
    canvas.restoreState()


# ---------------------------------------------------------------- cover
story.append(Spacer(1, 40 * mm))
story.append(Paragraph("電話音声エージェント環境", S["title"]))
story.append(Paragraph("構築レポート", S["title"]))
story.append(Spacer(1, 8 * mm))
story.append(Paragraph("Twilio の電話を AWS 上の WebSocket 中継と LiveKit を通して、Colab の GPU で動く日本語の音声エージェント（STT → LLM → TTS）につなぐ", S["subtitle"]))
story.append(Spacer(1, 14 * mm))
table([
    ["項目", "内容"],
    ["作成日", "2026-11-29"],
    ["リポジトリ", "github.com/t3-nishikawa/phone-voice-agent（private、main）"],
    ["対象範囲", "マイルストーン1（ローカル E2E）、2（実モデル）、3（AWS 本番）、Colab の自動起動・停止、ブラウザーから話すフロントエンド、本物の電話での確認"],
    ["結論", "本物の電話（+81 50-1809-7600）で、エージェントがあいさつし、質問に日本語で答えた。本番構成の E2E は 5/5 合格。検証後はすべて停止済み"],
], [32, 128], bold_first_col=True)
story.append(PageBreak())

# ---------------------------------------------------------------- 1
h1("1. 概要")
p("電話をかけると音声エージェントと話せる環境を作った。電話は Twilio で受け、Media Streams の音声を WebSocket の中継サーバー（relay）に流す。"
  "relay はパブリックサブネットにあり、プライベートサブネットの LiveKit 系（bridge、LiveKit、agent）からの接続も受けて、両者をつなぐ。"
  "agent は STT・LLM・TTS を順に使うカスケード構成で、モデルはすべて Google Colab の T4 で動かす。")
p("ドメインを持たない前提なので、Twilio が求める正規の TLS は CloudFront の既定の証明書（*.cloudfront.net）で満たした。"
  "relay は Elastic IP を持たず、起動のたびに変わるアドレスへ CloudFront の接続先を自動で付け替える。")
h2("到達点")
table([
    ["段階", "内容", "結果"],
    ["マイルストーン1", "モックのモデルでローカル E2E", "5 つの合否条件すべて合格。発話終了から返答まで中央値 約 0.85 秒"],
    ["マイルストーン2", "実モデル（ローカル RTX 3060、Colab T4）", "3060 で中央値 1.94 秒。Colab T4 + ngrok で 5/5 合格、中央値 3.224 秒"],
    ["Colab 自動化", "colab/ops（起動・停止・E2E を 1 コマンド）", "T4 で 5/5 合格、中央値 2.961 秒。終了後に VM が残らないことを毎回確認"],
    ["マイルストーン3", "AWS 東京を Terraform で構築", "CloudFront 経由で 5/5 合格、中央値 3.121 秒。待機接続は 16.5 分保持"],
    ["本物の電話", "+81 50-1809-7600 に着信", "2 回目の通話（52 秒）でエージェントが応答。署名の検証も有効"],
    ["ブラウザー版", "Material 3 のページ（web/）", "モックと実モデルの両方でブラウザーの E2E に合格。Lighthouse のアクセシビリティ 100"],
], [30, 55, 85])

# ---------------------------------------------------------------- 2
story.append(PageBreak())
h1("2. 全体構成")
story.append(architecture())
note("点線は bridge → relay の接続経路。要件どおり、NAT からインターネットに出て CloudFront を経由し、IGW から relay に入る。")
h2("要件と対応")
table([
    ["要件", "対応", "確かめ方"],
    ["電話は Twilio で受け、Media Streams で流す", "TwiML の &lt;Connect&gt;&lt;Stream&gt; で relay の /twilio に接続", "本物の着信で /twiml 200、WebSocket 接続、通話 52 秒"],
    ["WebSocket の中継サーバーを置く", "relay（FastAPI）。Twilio と bridge の双方から WebSocket を受ける", "単体テスト、E2E、本番のログ"],
    ["音声基盤は LiveKit、カスケード構成", "LiveKit Agents 1.9 の agent（VAD、ターン検出、STT → LLM → TTS）", "E2E で割り込み時の clear まで確認"],
    ["モデルはすべて Colab", "1 つの OpenAI 互換 gateway（faster-whisper、Ollama の gemma3:4b、Style-Bert-VITS2）", "本番の通話でも gateway を使用"],
    ["LiveKit の前段にブリッジ", "bridge が μ-law 8kHz と PCM を変換し、送出ペースと割り込みを制御", "μ-law の結果が audioop と一致"],
    ["LiveKit と bridge は音声基盤サーバーのコンテナ", "voice-infra の EC2 で docker compose（ホストネットワーク）", "SSM 経由の配備が成功"],
    ["中継はパブリック、LiveKit 系はプライベート", "サブネットを分け、relay は CloudFront からの 80 番だけを受ける", "relay への直接アクセスは応答なし"],
    ["LiveKit → 中継は一度インターネットに出る", "bridge は wss://&lt;CloudFront&gt;/bridge に接続（NAT → CloudFront → IGW）", "/healthz の idle_bridges が 2"],
], [44, 70, 56])

# ---------------------------------------------------------------- 3
story.append(PageBreak())
h1("3. マイルストーン1：ローカル E2E")
p("Docker で全サービスを 1 台に立て、偽の Twilio クライアントから通話を流して、全体の流れを確かめた。モデルは OpenAI 互換のモックで、リクエストを記録する。")
h2("設計の要点")
bullets([
    "relay と bridge は「待機プール」でつなぐ。bridge が relay の /bridge に待機中の WebSocket を 2 本張っておき、Twilio の start イベントが来たら 1 本を割り当てる。Twilio の JSON はそのまま中継する",
    "割り込み（barge-in）では、利用者が話している間に agent が話し終えたら、agent が phone.clear を送る。bridge はそれを Twilio の clear に変換し、送出は 60 ミリ秒先までに抑える",
    "合否条件は 5 つ。接続、あいさつの受信、発話への返答、割り込みで clear が届くこと、終話でルームが消えて待機プールが戻ること",
])
h2("結果")
p("5 つの合否条件すべてに合格し、発話終了から最初の返答までの中央値は約 0.85 秒だった。途中で見つかった割り込みの不具合（自然な発話の終わりでも clear が出ていた）は、"
  "agent 側で利用者が話しているときだけ phone.clear を送るように直した。")

h1("4. マイルストーン2：実モデル")
table([
    ["役割", "モデル", "動かし方"],
    ["STT", "faster-whisper large-v3-turbo", "gateway の中で CTranslate2"],
    ["LLM", "gemma3:4b", "Ollama 0.40.17 を gateway が SSE で中継"],
    ["TTS", "Style-Bert-VITS2 JP-Extra（koharune-ami、Neutral）", "gateway の中、24kHz"],
], [20, 70, 80])
bullets([
    "ローカルの RTX 3060 で中央値 1.94 秒、VRAM のピークは 8,868 MiB",
    "Colab T4 + ngrok では 5/5 合格、中央値 3.224 秒。うち約 0.6 秒は ngrok の往復（約 0.21 秒 × 3）",
    "初回の LLM が 12.95 秒かかる問題（CUDA の JIT）は、起動時に実際の会話でウォームアップし、CUDA のキャッシュを保存して直した。ウォームアップの 1 回目は 13.06 秒から 0.33 秒に、起動は 46 秒から 16.8 秒になった",
    "agent が LiveKit に登録される前に通話が来ると拾われない問題は、Docker の HEALTHCHECK で登録を待つようにして直した",
])

# ---------------------------------------------------------------- 5
story.append(PageBreak())
h1("5. Colab の自動起動・停止（colab/ops）")
p("公式の Colab CLI（google-colab-cli 0.8.0）を使い、ブラウザーを開かずに T4 の起動から停止までを自動にした。"
  "コマンドは up（起動して URL を表示）、down（停止）、status（状態の表示）、e2e（起動 → ローカル E2E → 停止）の 4 つ。")
h2("状態の持ち方")
story.append(colab_states())
bullets([
    "状態は手元のファイルではなく、colab sessions の一覧と公開 URL の /healthz から決める。up も down も、何度実行しても同じ状態に収まる",
    "VM はあるのに gateway も holder も動いていない状態（holder が落ちた後など）は stranded とし、up はそれを止めてから起動し直す",
    "Colab はカーネルが動いている間だけ VM を残す。手元の holder プロセスが長時間の colab exec を持ち続けて、VM を生かす",
    "VM は期限（既定 2 時間）が来ると自分で割り当てを解除する。手元のマシンが落ちても VM が残り続けない",
    "秘密はコードに埋めず、アップロードした env ファイルから読み、読んだらすぐ消す。Colab の履歴に秘密が残らないことを毎回自動で確認する",
])
h2("実測")
table([
    ["項目", "値"],
    ["E2E（T4、5 通話）", "5/5 合格、中央値 2.961 秒（最小 2.941、最大 3.115）"],
    ["起動にかかる時間", "6〜10 分（依存の導入 約 3 分、モデルの読み込み 4〜7 分）"],
    ["1 回の E2E の費用", "0.17 CU（T4 約 10 分）。1 時間あたり約 1 CU（推定）"],
    ["期限での停止", "手元のプロセスを強制終了しても、期限の 25 秒後に VM が消えた"],
], [45, 125])
h2("途中で見つけた問題")
bullets([
    "止めた VM が 1〜2 分ほど ngrok のドメインに応答し続け、直後の up が古い VM を新しいものと取り違えた。ngrok の応答にセッションの印を付け、いまのセッションの応答だけを見るようにした",
    "Google ドライブのマウントはブラウザーでの同意が必要で、自動ではつなげなかった。モデル（約 6.2GB）は起動のたびに取り直す",
    "作業用の環境（Claude Code）では、ターンを終えると終わったバックグラウンドタスクの残りのプロセスが片付けられ、holder が止められた（推定）。holder が終わるまでタスクを生かしておく起動のしかたで回避した。普通のターミナルでは起きない",
])

# ---------------------------------------------------------------- 6
story.append(PageBreak())
h1("6. マイルストーン3：AWS 本番構成")
h2("構成（Terraform、42 リソース）")
table([
    ["種類", "中身"],
    ["ネットワーク", "VPC（1 AZ）、パブリックとプライベートのサブネット、IGW、ルート、セキュリティグループ"],
    ["EC2", "NAT（fck-nat、t4g.nano）、relay（t4g.micro）、voice-infra（t4g.medium）。すべて arm64"],
    ["CloudFront", "キャッシュなし、HTTPS のみ、X-Origin-Secret ヘッダー、Authorization と Twilio の署名ヘッダーを転送"],
    ["IAM", "サーバーごとのロール。SSM の読み取りはサーバーごとのパスに限る（relay は MODELS_API_KEY を読めない）"],
    ["その他", "S3（リリースの配布）、SSM Parameter Store（秘密）"],
], [30, 140])
h2("relay のアドレス追従")
bullets([
    "変数 power（on / off）で 3 台の起動状態を決め、CloudFront の接続先は起動後に読み直す relay の DNS 名から取る。apply 1 回で付け替わる",
    "止めている間は、自分の private な S3 バケットを接続先にする（403 を返す）。止めた relay の古い IP が他人に渡っても、秘密ヘッダーがそこへ流れない",
    "infra/ops/stack.sh の up は apply → CloudFront の反映待ち → コードの配備 → /healthz の確認 → state の commit と push を行う。down は止めて state を push する",
])
h2("秘密情報")
p("秘密は手元の ~/.config/phone-voice-agent/secrets.env（権限 600）にまとめ、SSM には stack.sh secrets で書く。Terraform には渡さないので、git に入る state に秘密は入らない。"
  "例外は CloudFront の X-Origin-Secret で、private リポジトリの state に入ることを受け入れた。")
h2("権限境界")
p("初回の apply は iam:CreateRole の AccessDenied で止まった。SSO のロール pva-operator は、権限境界 pva-boundary を付けたロールだけを作れる設計だった。"
  "Terraform のロールに境界を付け、境界のポリシー（infra/iam/pva-boundary.json）は管理者に作ってもらった。境界はサーバーが使う範囲（SSM エージェント、自分のパスの SSM パラメーター、リリース用 S3）だけを許す。")

# ---------------------------------------------------------------- 7
story.append(PageBreak())
h1("7. 本番での検証")
h2("E2E（偽の Twilio → CloudFront → 本番）")
table([
    ["項目", "結果"],
    ["5 通話", "5/5 合格。発話終了 → 最初の返答の中央値 3.121 秒（最小 3.009、最大 3.203）"],
    ["内訳（中央値）", "無音検出 1.028 秒、STT 0.697 秒、ターン判定 0.262 秒、LLM 最初のトークン 0.058 秒、文の区切り待ち 0.356 秒、TTS 最初の音声 0.177 秒、送出まで 0.473 秒"],
    ["割り込み", "5 通話すべてで clear が届いた（中央値 0.831 秒）"],
    ["待機接続の寿命", "最後の通話から 16.5 分、bridge のログは 0 行（切断も再接続もなし）、idle_bridges は 2 のまま"],
    ["relay への直接アクセス", "応答なし（セキュリティグループで遮断）"],
    ["止めている間", "CloudFront の反映後、/healthz は 403"],
    ["配備の時間", "voice-infra 75 秒（agent の arm64 ビルドを含む）、relay 18 秒"],
], [35, 135])
note("Colab をローカルの構成から使ったとき（2.961 秒）との差 約 0.16 秒は、手元 → CloudFront → AWS の経路の分と推定している。")
h2("本物の電話（+81 50-1809-7600）")
table([
    ["通話", "時刻（JST）", "結果"],
    ["1 回目", "14:07:01、20 秒", "無音。経路（/twiml 200 → WebSocket → bridge → LiveKit → agent）は通ったが、Colab の VM が 13:46 に止まっていて、TTS が ngrok のオフライン（ERR_NGROK_3200）で失敗"],
    ["2 回目", "14:30:37、52 秒", "成功。エージェントがあいさつし、質問に日本語で答えた。利用者の発話 3 回に対して LLM の返答 3 回、TTS 5 回（あいさつを含む）、TTS の最初の音声まで中央値 0.272 秒。agent のエラー 0 件"],
], [18, 30, 122])
bullets([
    "Twilio の Auth Token を SSM に入れ、relay は署名を検証している。署名なしの /twiml は 403、Twilio からの本物の着信は 200",
    "番号の着信先は https://&lt;CloudFront&gt;/twiml（POST）。元は Twilio のデモ（https://demo.twilio.com/welcome/voice/）",
])

# ---------------------------------------------------------------- 8
story.append(PageBreak())
h1("8. ブラウザーから話すフロントエンド（web/）")
p("LiveKit には画面がないので、電話をかけずにブラウザーで agent と話せるページを作った。Chrome チームの Modern Web Guidance のスキルでガイドを検索しながら作り、見た目は Material Design 3 にそろえた。")
h2("作り")
bullets([
    "FastAPI の小さなサービスが、ページと POST /api/token を出す。トークンには agent の呼び出し（agent dispatch）を含め、API シークレットはブラウザーに渡さない",
    "画面は 1 つの状態機械（待機 → 接続中 → 通話中〔聞いている／考えている／話している〕→ 終了／エラー）から描く。会話は lk.transcription のテキストストリームで文字でも流れる",
    "エラーは 3 種類（マイクの拒否、agent が 15 秒以内に来ない、LiveKit につながらない）。それぞれ日本語で理由を出し、「もう一度かける」を示す",
    "Modern Web Guidance から取り入れたもの：color-scheme によるダークモード、&lt;progress&gt; の接続表示、prefers-reduced-motion、aria-pressed、コンテナクエリと dvh、CSP と Trusted Types、トーストを使わないエラー表示",
])
h2("確かめたこと")
table([
    ["項目", "結果"],
    ["ブラウザーの E2E（モック）", "通話中に到達、状態が聞いている → 考えている → 話していると変化、文字起こし、ミュート、終話でルームが消える"],
    ["ブラウザーの E2E（Colab の実モデル）", "合格。利用者の発話が文字になり、agent が日本語で返答"],
    ["エラー表示", "マイクの拒否、agent の停止、LiveKit の停止で、それぞれの表示を確認"],
    ["Lighthouse 13.6", "デスクトップで性能・アクセシビリティ・ベストプラクティス・SEO がすべて 100"],
    ["テスト", "web 5 件、状態機械 11 件。電話の E2E も引き続き合格"],
], [50, 120])
h2("置き場所")
p("ブラウザー版は手元の Docker で、ローカルの LiveKit と agent を使い、モデルは本番と同じ Colab の gateway を使う。"
  "本番の LiveKit につなぐ方法も試した。SSM のポート転送で 7880（シグナリング）と 7881（TCP の音声）を手元に持ってきたが、ブラウザーは TCP の候補に一度も接続せず、"
  "UDP の候補だけを試して失敗した（本番のサーバーに TCP の接続が 1 本も来なかった）。SSM は UDP を通せないため、この方法は取りやめた。"
  "本番につなぐには、TURN サーバーを公開サブネットに置くなどの追加が要る。")

# ---------------------------------------------------------------- 9
story.append(PageBreak())
h1("9. 発生した問題と対処")
table([
    ["問題", "原因", "対処"],
    ["割り込みでないのに clear が出る", "発話の自然な終わりでも割り込みと判定", "利用者が話しているときだけ agent が phone.clear を送る"],
    ["初回の LLM が 13 秒", "CUDA の JIT", "実際の会話でのウォームアップと CUDA キャッシュ"],
    ["最初の通話に agent が来ない", "compose の起動待ちが agent の登録を待っていない", "HEALTHCHECK で LiveKit への登録を待つ"],
    ["止めた直後の up が古い VM を使う", "停止後も ngrok のドメインが 1〜2 分残る", "応答にセッションの印を付けて照合"],
    ["apply が AccessDenied", "ロールに権限境界がない", "境界を付け、境界のポリシーを管理者が作成"],
    ["SSO のログインが反映されない", "Windows 側でログインしても WSL の ~/.aws は更新されない", "WSL でデバイスコード方式のログイン"],
    ["state の push が衝突", "別の作業が同時に push していた", "rebase して push（stack.sh は次回も自動で再試行）"],
    ["電話が無音", "Colab の holder が作業環境の後片付けで止まった（推定）", "holder が終わるまでタスクを生かす起動のしかた"],
    ["ブラウザーから本番の LiveKit に届かない", "SSM は TCP のみで、ブラウザーは TCP の候補を使わなかった", "ブラウザー版はローカルの構成で使う"],
], [42, 58, 70])

h1("10. 費用")
table([
    ["項目", "金額"],
    ["AWS を 24 時間動かした場合", "月 約 $53.9（1 時間 約 $0.069）。内訳は t4g.medium $31.54、t4g.micro $7.88、t4g.nano $3.94、パブリック IPv4 2 個 $7.30、EBS $3.26"],
    ["AWS を止めている間", "月 約 $3.3（EBS のみ）。CloudFront は無料枠内"],
    ["今回の検証で動かした時間", "延べ 約 2 時間（推定、約 $0.15）"],
    ["Colab", "自動化の開発から本番検証までで 1.52 CU（595.78 → 594.26）"],
], [45, 125])
note("AWS の単価は AWS Price List API（東京、2026-11）の値。T4g はクレジット無制限のため、継続的な高負荷では vCPU 時間あたり $0.04 が加わる。")

# ---------------------------------------------------------------- 11
h1("11. 今の状態と残っていること")
h2("今の状態")
bullets([
    "AWS の 3 台、Colab、ローカルの Docker の構成はすべて停止済み",
    "コード、Terraform の state、ドキュメント、このレポートは GitHub の main にある",
    "Twilio の番号の着信先は CloudFront のまま。止めている間にかかってきた電話は、Twilio がエラーで切る",
])
h2("残っていること")
bullets([
    "本番の LiveKit にブラウザーから届かせるなら、TURN サーバーの追加が要る",
    "Colab の exec を 1 時間より長く続けた場合は未検証（VM のアクセストークンが 1 時間で切れる）",
    "本番に配備済みの LiveKit には、ブラウザー用に試した 127.0.0.1 の案内が残っている。電話には影響せず、次の up で消える",
    "Style-Bert-VITS2 のライブラリは AGPL-3.0。社内利用の前提で採用している",
    "Twilio の着信先を、止めている間は Twilio のデモなどに戻すかは運用で決める",
])

# ---------------------------------------------------------------- appendix
story.append(PageBreak())
h1("付録：操作手順")
h2("Colab")
story.append(Paragraph("export PYTHON_KEYRING_BACKEND=keyrings.alt.file.PlaintextKeyring<br/>cd colab/ops<br/>uv run python ops.py up       # 起動して MODELS_BASE_URL を表示<br/>uv run python ops.py status<br/>uv run python ops.py down<br/>uv run python ops.py e2e      # 起動 → ローカル E2E → 停止", S["code"]))
h2("AWS")
story.append(Paragraph("infra/ops/stack.sh plan [on|off]   # 変更の確認（書き込みなし）<br/>infra/ops/stack.sh secrets          # secrets.env を SSM へ<br/>infra/ops/stack.sh up               # 起動、CloudFront の付け替え、配備、/healthz、state の push<br/>infra/ops/stack.sh down             # 停止、state の push", S["code"]))
h2("本番の E2E")
story.append(Paragraph("set -a; . ~/.config/phone-voice-agent/secrets.env; set +a<br/>aws ssm start-session --target &lt;voice&gt; --document-name AWS-StartPortForwardingSession \\<br/>&nbsp;&nbsp;--parameters '{\"portNumber\":[\"7880\"],\"localPortNumber\":[\"17880\"]}' &amp;<br/>cd tools &amp;&amp; uv run python e2e.py --relay-url https://&lt;CloudFront&gt; --livekit-url http://127.0.0.1:17880 \\<br/>&nbsp;&nbsp;--models-url https://&lt;NGROK_DOMAIN&gt; --expect-words 大男 --calls 5", S["code"]))
h2("ブラウザー版（ローカル + Colab）")
story.append(Paragraph("export MODELS_BASE_URL=https://&lt;NGROK_DOMAIN&gt;/v1   # MODELS_API_KEY も環境変数で<br/>docker compose -f compose.local.yml -f compose.models.yml up -d --build --wait<br/># http://localhost:8000 を開く", S["code"]))
h2("主なファイル")
table([
    ["パス", "中身"],
    ["relay/", "Twilio と bridge の WebSocket を中継する FastAPI"],
    ["voice-infra/", "bridge、agent、LiveKit の設定、本番の compose"],
    ["colab/gateway/、colab/ops/", "実モデルの gateway と、Colab の自動起動・停止"],
    ["infra/terraform/、infra/ops/、infra/iam/", "Terraform、起動・停止のスクリプト、権限境界"],
    ["web/", "ブラウザー版のフロントエンド"],
    ["tools/", "偽の Twilio、E2E、発話サンプルの取得"],
    ["docs/milestone-1〜3.md", "設計と結果の記録"],
], [55, 115])

doc.build(story, onFirstPage=footer, onLaterPages=footer)
print("wrote", OUT)
