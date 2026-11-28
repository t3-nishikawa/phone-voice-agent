import sys

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

OUT = sys.argv[1]
pdfmetrics.registerFont(TTFont("JP", "/mnt/c/Windows/Fonts/BIZ-UDGothicR.ttc", subfontIndex=0))
pdfmetrics.registerFont(TTFont("JPB", "/mnt/c/Windows/Fonts/BIZ-UDGothicB.ttc", subfontIndex=0))
pdfmetrics.registerFontFamily("JP", normal="JP", bold="JPB", italic="JP", boldItalic="JPB")

INK = colors.HexColor("#1f2933")
MUTED = colors.HexColor("#52606d")
ACCENT = colors.HexColor("#1d4e89")
LINE = colors.HexColor("#c8d1db")
HEAD_BG = colors.HexColor("#e8eef5")
OK = colors.HexColor("#1e7b4a")
WARN = colors.HexColor("#a35d00")

base = dict(fontName="JP", textColor=INK, wordWrap="CJK")


def st(name, **kw):
    return ParagraphStyle(name, **{**base, **kw})


S = {
    "title": st("title", fontName="JPB", fontSize=22, leading=30, textColor=ACCENT),
    "subtitle": st("subtitle", fontSize=12, leading=18, textColor=MUTED),
    "h1": st("h1", fontName="JPB", keepWithNext=1, fontSize=15, leading=21, textColor=ACCENT, spaceBefore=6, spaceAfter=6),
    "h2": st("h2", fontName="JPB", keepWithNext=1, fontSize=11.5, leading=17, spaceBefore=8, spaceAfter=3),
    "body": st("body", fontSize=9.5, leading=15, spaceAfter=4),
    "bullet": st("bullet", fontSize=9.5, leading=15, leftIndent=12, bulletIndent=2, spaceAfter=1),
    "cell": st("cell", fontSize=8.3, leading=12),
    "cellb": st("cellb", fontName="JPB", fontSize=8.3, leading=12),
    "note": st("note", fontSize=8, leading=12, textColor=MUTED),
    "code": st("code", fontSize=8, leading=11.5, textColor=INK, backColor=colors.HexColor("#f3f5f7"), borderPadding=4, leftIndent=4, rightIndent=4, spaceAfter=6),
}

story = []


def h1(text):
    story.append(Paragraph(text, S["h1"]))


def h2(text):
    story.append(Paragraph(text, S["h2"]))


def p(text):
    story.append(Paragraph(text, S["body"]))


def bullets(items):
    for item in items:
        story.append(Paragraph(item, S["bullet"], bulletText="•"))
    story.append(Spacer(1, 3))


def note(text):
    story.append(Paragraph(text, S["note"]))


def table(rows, widths, header=True, bold_first_col=False):
    data = []
    for r, row in enumerate(rows):
        cells = []
        for c, value in enumerate(row):
            style = S["cellb"] if (header and r == 0) or (bold_first_col and c == 0) else S["cell"]
            cells.append(Paragraph(str(value), style))
        data.append(cells)
    t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1 if header else 0)
    style = [
        ("GRID", (0, 0), (-1, -1), 0.5, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), HEAD_BG))
    t.setStyle(TableStyle(style))
    story.append(t)
    story.append(Spacer(1, 6))


def box(d, x, y, w, h, label, sub=None, fill="#ffffff", stroke="#1d4e89", dash=None):
    d.add(Rect(x, y, w, h, rx=4, ry=4, fillColor=colors.HexColor(fill), strokeColor=colors.HexColor(stroke), strokeWidth=1, strokeDashArray=dash))
    if sub:
        d.add(String(x + w / 2, y + h / 2 + 2, label, fontName="JPB", fontSize=8, textAnchor="middle", fillColor=INK))
        d.add(String(x + w / 2, y + h / 2 - 8, sub, fontName="JP", fontSize=6.5, textAnchor="middle", fillColor=MUTED))
    else:
        d.add(String(x + w / 2, y + h / 2 - 3, label, fontName="JPB", fontSize=8, textAnchor="middle", fillColor=INK))


def arrow(d, x1, y1, x2, y2, label=None, color="#52606d", lx=0, ly=4):
    c = colors.HexColor(color)
    d.add(Line(x1, y1, x2, y2, strokeColor=c, strokeWidth=1))
    import math

    a = math.atan2(y2 - y1, x2 - x1)
    s = 5
    d.add(Polygon([x2, y2, x2 - s * math.cos(a - 0.4), y2 - s * math.sin(a - 0.4), x2 - s * math.cos(a + 0.4), y2 - s * math.sin(a + 0.4)], fillColor=c, strokeColor=c))
    if label:
        d.add(String((x1 + x2) / 2 + lx, (y1 + y2) / 2 + ly, label, fontName="JP", fontSize=6.5, textAnchor="middle", fillColor=MUTED))


def label(d, x, y, text, size=6.5, bold=False, anchor="start", color=None):
    d.add(String(x, y, text, fontName="JPB" if bold else "JP", fontSize=size, textAnchor=anchor, fillColor=color or MUTED))


def architecture():
    d = Drawing(170 * mm, 112 * mm)
    W = 170 * mm
    dark = colors.HexColor("#52606d")
    # top row
    box(d, 4, 272, 70, 28, "発信者", "電話（PSTN）")
    box(d, 100, 272, 90, 28, "Twilio", "番号 + Media Streams")
    box(d, 250, 272, 120, 28, "CloudFront", "*.cloudfront.net の証明書")
    arrow(d, 74, 286, 100, 286)
    arrow(d, 190, 286, 250, 286)
    label(d, 220, 290, "wss", anchor="middle")
    # VPC
    d.add(Rect(4, 6, 400, 250, rx=6, ry=6, fillColor=colors.HexColor("#f7f9fc"), strokeColor=LINE, strokeWidth=1))
    label(d, 10, 12, "AWS VPC（東京）  ※マイルストーン3で構築予定", size=7, bold=True)
    # public subnet
    d.add(Rect(14, 172, 380, 72, rx=4, ry=4, fillColor=colors.HexColor("#eef6ee"), strokeColor=colors.HexColor("#9cc5a1"), strokeWidth=0.8))
    label(d, 94, 234, "パブリックサブネット（0.0.0.0/0 → IGW）", size=6.5)
    box(d, 30, 182, 110, 32, "NAT インスタンス", "fck-nat（t4g.nano 想定）", dash=[3, 2])
    box(d, 250, 182, 130, 32, "relay（EC2）", "/twiml /twilio /bridge")
    arrow(d, 330, 272, 330, 214)
    label(d, 336, 246, "HTTP + 秘密ヘッダー")
    # private subnet
    d.add(Rect(14, 30, 380, 132, rx=4, ry=4, fillColor=colors.HexColor("#fdf3e7"), strokeColor=colors.HexColor("#e0b47a"), strokeWidth=0.8))
    label(d, 20, 36, "プライベートサブネット（0.0.0.0/0 → NAT）  voice-infra EC2（docker compose）", size=6.5)
    box(d, 24, 62, 110, 48, "bridge", "μ-law ⇔ PCM 変換")
    box(d, 160, 62, 80, 48, "LiveKit", "単一ノード")
    box(d, 266, 62, 124, 48, "agent", "VAD・ターン検出")
    arrow(d, 134, 86, 160, 86)
    arrow(d, 240, 86, 266, 86)
    label(d, 147, 90, "WebRTC", size=5.5, anchor="middle")
    # bridge -> NAT -> internet -> CloudFront
    arrow(d, 79, 110, 85, 182)
    label(d, 88, 140, "外向き WSS")
    d.add(Line(85, 214, 85, 262, strokeColor=dark, strokeWidth=1, strokeDashArray=[2, 2]))
    d.add(Line(85, 262, 280, 262, strokeColor=dark, strokeWidth=1, strokeDashArray=[2, 2]))
    arrow(d, 280, 262, 280, 272)
    label(d, 180, 264.5, "インターネット経由 → CloudFront → IGW → relay", size=6, anchor="middle")
    # Colab
    d.add(Rect(418, 40, 64, 110, rx=4, ry=4, fillColor=colors.HexColor("#eef1fb"), strokeColor=colors.HexColor("#5b6fb5"), strokeWidth=1))
    label(d, 450, 134, "Colab T4", size=8, bold=True, anchor="middle", color=INK)
    label(d, 450, 120, "gateway", anchor="middle")
    label(d, 450, 106, "STT: whisper", size=6, anchor="middle")
    label(d, 450, 94, "LLM: gemma3", size=6, anchor="middle")
    label(d, 450, 82, "TTS: SBV2", size=6, anchor="middle")
    arrow(d, 390, 86, 418, 86)
    label(d, 404, 74, "ngrok", size=6, anchor="middle")
    d.scale(W / 486, W / 486)
    d.width, d.height = W, 305 * W / 486
    return d



# ---------------------------------------------------------------- cover
story.append(Spacer(1, 40 * mm))
story.append(Paragraph("電話音声エージェント環境", S["title"]))
story.append(Paragraph("構築レポート（マイルストーン1・2）", S["title"]))
story.append(Spacer(1, 8 * mm))
story.append(Paragraph("Twilio Media Streams → WebSocket 中継 → LiveKit → カスケード型音声エージェント（Colab 上の STT / LLM / TTS）", S["subtitle"]))
story.append(Spacer(1, 14 * mm))
table(
    [
        ["項目", "内容"],
        ["作成日", "2026年11月29日"],
        ["対象期間", "2026年11月28日〜29日"],
        ["リポジトリ", "phone-voice-agent/（ブランチ feat/milestone-2-models、リモートなし）"],
        ["進捗", "マイルストーン1（ローカル E2E）完了 / マイルストーン2（実モデル・Colab）完了 / マイルストーン3（AWS 構築）未着手"],
        ["主な数値", "Colab T4 + ngrok で 5/5 通話合格、話し終わり → 返答の最初の音 中央値 3.22 秒"],
    ],
    [35, 125],
    bold_first_col=True,
)
story.append(PageBreak())

# ---------------------------------------------------------------- 1
h1("1. サマリー")
p("電話をかけると音声エージェントと会話できる環境を、要件定義から始めて、ローカルでの通しの検証（マイルストーン1）と、実モデルを Google Colab の T4 で動かす検証（マイルストーン2）まで終えた。AWS 上の構築（マイルストーン3）と、実際の Twilio 番号からの発信（マイルストーン4）は未着手。")
bullets(
    [
        "<b>通しの動作:</b> 偽の Twilio クライアント → relay → bridge → LiveKit → agent → STT / LLM / TTS → 発信者、の往復をスクリプト（tools/e2e.py）が 5 つの条件で自動判定する。モックでも実モデルでも全条件を満たした。",
        "<b>応答の速さ:</b> 話し終わりから返答の最初の音まで、ローカル GPU（RTX 3060）で中央値 1.94 秒、Colab T4 + ngrok で 3.22 秒。差の大半は ngrok 経由の往復（1 往復約 0.21 秒 × 3 回）。",
        "<b>採用モデル:</b> STT は faster-whisper large-v3-turbo、LLM は gemma3:4b（Ollama）、TTS は Style-Bert-VITS2 JP-Extra（声: 小春音アミ）。いずれも候補を同じ入力で実測比較して選んだ。",
        "<b>不具合:</b> 検証の中で 3 件を見つけて根本原因から直した（割り込み判定の誤り、起動直後の LLM の遅さ、agent 登録前の発信）。",
        "<b>品質:</b> 単体テスト 66 件と、実プラグインで gateway を呼ぶ契約テスト 7 件がすべて通過。コミットは 26 件（初期コミットを除く）。",
    ]
)

h2("マイルストーン一覧")
table(
    [
        ["#", "内容", "状態", "主な成果物"],
        ["1", "ローカル E2E（モックの STT/LLM/TTS + 偽 Twilio）", "完了", "relay / bridge / agent / mock_models / fake_twilio / e2e.py / compose.local.yml"],
        ["2", "実モデル（Colab T4 + ngrok）", "完了", "colab/gateway、voice_models.ipynb、compose.models.yml、モデル比較"],
        ["3", "AWS 構築（Terraform: VPC・EC2・CloudFront・NAT インスタンス）", "未着手", "—"],
        ["4", "Twilio 番号の接続と実発信", "未着手", "—"],
        ["5", "遅延の調整・割り込み・切断時の処理の詰め", "未着手", "—"],
    ],
    [8, 62, 16, 74],
)

# ---------------------------------------------------------------- 2
h1("2. 要件と意思決定の経緯")
h2("当初の要件")
bullets(
    [
        "電話は Twilio で受け、Media Streams で音声を流す。",
        "WebSocket 中継サーバーを立て、音声基盤側と Twilio 側の双方からの WebSocket を受けて中継する。",
        "音声基盤は LiveKit。カスケード構成（STT → LLM → TTS）で、モデルはすべて Google Colab で動かす。",
        "LiveKit の前段に、Twilio の音声を LiveKit 用に変換するブリッジを置く。LiveKit とブリッジは音声基盤サーバー上のコンテナ。",
        "中継はパブリックサブネット、LiveKit 系はプライベートサブネット。LiveKit 系から中継へは、一度インターネットに出てインターネットゲートウェイ経由で接続する。",
    ]
)
h2("意思決定の履歴")
table(
    [
        ["論点", "決定", "理由"],
        ["クラウド", "OCI 案から <b>全て AWS（東京）</b> に変更", "ドメインなしで Twilio の wss（正規の TLS 証明書が必須）を満たすため。AWS は CloudFront の既定ドメインに正規証明書が付く"],
        ["ドメイン", "<b>取得しない</b>。relay の前段に CloudFront を置く", "利用者がドメインを持っておらず取得もできない。ALB + ACM は自前ドメインが必要で使えない"],
        ["私設網からの出口", "<b>NAT インスタンス</b>（fck-nat 想定）", "NAT Gateway（月 $45 前後）よりコストを優先"],
        ["IaC", "Terraform", "利用者の指定。コスト重視"],
        ["Colab", "Google AI Pro のクレジットで、<b>安い T4</b> を前提", "コスト重視。12GB に収まる構成なら T4（16GB）に収まる"],
        ["Colab の公開", "ngrok の無料 dev domain（固定）", "ドメイン不要で URL が固定。Colab は外から接続を受けられないのでトンネルが必須"],
        ["会話言語", "日本語", "利用者の指定"],
        ["TTS のライセンス", "Style-Bert-VITS2（AGPL-3.0）を採用", "社内利用のため問題なしと利用者が判断"],
        ["開発の進め方", "pstack（poteto-mode）を導入して進める", "利用者の指定。実装は担当エージェントに任せ、検証は自分で回し直す"],
    ],
    [28, 52, 80],
)
note("※ OCI では私設網から IGW を直接使えず、NAT GW 経由となる。AWS でも同様で、経路は「private → NAT → インターネット → CloudFront → IGW → relay」となり、要件の「一度インターネットに抜けて IGW 経由」を満たす。")

# ---------------------------------------------------------------- 3
story.append(PageBreak())
h1("3. アーキテクチャ")
story.append(architecture())
note("図: 本番の構成（AWS 部分はマイルストーン3で構築予定）。マイルストーン1・2の検証では、AWS の部分（CloudFront・VPC）をローカルの docker compose で置き換えた。")
h2("通話の流れ")
bullets(
    [
        "Twilio が番号への着信で relay の <b>POST /twiml</b> を呼び、relay は &lt;Connect&gt;&lt;Stream url=\"wss://…/twilio\"&gt; を返す。",
        "Twilio は <b>WS /twilio</b> に μ-law 8kHz の音声を 20ms ごと（160 バイト）に JSON で送る。",
        "relay は <b>Twilio の JSON を加工せず</b>、bridge の待機接続 1 本にそのまま流す（双方向）。",
        "bridge は μ-law を PCM に変換して LiveKit の Room に発信者として参加し、agent の音声を受けて μ-law に戻し、20ms ごとに実時間のペースで送り返す。",
        "agent は silero VAD とターン検出で話し終わりを判定し、STT → LLM → TTS を gateway（OpenAI 互換 API）経由で呼ぶ。",
    ]
)
h2("relay と bridge の接続方式（待機プール）")
p("bridge はプライベートサブネットにいて外から接続を受けられないため、bridge から relay へ外向きに接続する。bridge は常に POOL_SIZE 本（既定 2 本）の待機接続を relay に張っておき、relay は Twilio の start イベントを受けたら 1 本を割り当てる。1 接続 = 1 通話で、割り当てられた bridge はすぐに補充の 1 本を張る。")
table(
    [
        ["案", "内容", "評価"],
        ["待機プール（採用）", "bridge が待機接続を常時張っておき、通話ごとに 1 本を割り当てる", "通話開始時に TLS ハンドシェイクが走らない。制御用のプロトコルが不要"],
        ["制御チャネル + 折り返し", "制御用の接続で通話の開始を伝え、bridge が通話ごとに接続し直す", "制御プロトコルが 1 つ増え、通話開始が 1 往復ぶん遅れる。不採用"],
    ],
    [35, 70, 55],
)
h2("セキュリティの考え方")
bullets(
    [
        "relay: Twilio の署名検証（X-Twilio-Signature）、CloudFront が付ける秘密ヘッダー（X-Origin-Secret）の確認、bridge のトークン認証。いずれも環境変数で有効化。",
        "relay の EC2 は、CloudFront の origin-facing プレフィックスリストからのみ受け付ける（予定）。voice-infra の EC2 にインバウンドは開けない。運用アクセスは SSM Session Manager。",
        "gateway（Colab）は API キー（Bearer）で保護。ngrok の URL は公開されるため、キーが唯一の防御となる。",
    ]
)

# ---------------------------------------------------------------- 4
h1("4. 開発体制（pstack）")
p("利用者の指定で、Cursor 社のプラグイン集にある pstack（cursor/plugins の pstack、v0.15.48）を Claude Code に導入した。主に poteto-mode の Feature プレイブックに沿い、設計は自分で決め、実装は担当エージェント（pstack:poteto-agent）に任せ、完了報告は鵜呑みにせず自分でテストと E2E を回し直す体制とした。")
table(
    [
        ["役割", "モデル設定（~/.claude/rules/pstack-models.md）"],
        ["feature / bug-fix / perf / hillclimb / judgment", "opus xhigh"],
        ["swarm workers（検証作業も含む）", "sonnet high（利用者の指定で変更）"],
        ["arena / interrogate のパネル", "fable high, opus high, inherit-parent（Gemini 枠は Claude Code で指定できないため親モデル）"],
    ],
    [60, 100],
)
p("この体制が実際に効いた場面として、マイルストーン2の担当エージェントの完了報告には出ていなかった「起動直後の 1 通話目の失敗」を、自分で E2E を回し直したことで見つけて直した（6章）。")

# ---------------------------------------------------------------- 5
story.append(PageBreak())
h1("5. マイルストーン1: ローカル E2E")
p("<b>目的:</b> モデルをモックにして、電話の音声経路（Twilio 相当 → relay → bridge → LiveKit → agent → 返送）が正しく動くことを、スクリプトで合否判定できる状態にする。")
h2("構成要素")
table(
    [
        ["コンポーネント", "場所", "役割"],
        ["relay", "relay/", "FastAPI。/twiml、WS /twilio、WS /bridge、/healthz。待機プール（BridgePool）で bridge を割り当てる"],
        ["bridge", "voice-infra/bridge/", "μ-law コーデック（audioop 不使用）、Twilio イベントのパース、通話の状態機械（CallSession）、送出ペース制御、LiveKit への参加と Room の後片付け"],
        ["agent", "voice-infra/agent/", "livekit-agents 1.9。STT/LLM/TTS は OpenAI 互換 API、VAD は silero、ターン検出は multilingual。日本語の挨拶"],
        ["LiveKit", "voice-infra/livekit.yaml", "単一ノード、redis なし。本番用 compose はホストネットワーク"],
        ["モックモデル", "tools/mock_models/", "OpenAI 互換のモック（書き起こし、SSE 配信のチャット、音声合成）。要求ログを GET /requests で返す"],
        ["偽 Twilio / E2E", "tools/", "Twilio と同じ JSON で relay を駆動し、5 条件を判定。公開音声（LibriVox「グッド・バイ」、CC0）を発話に使う"],
    ],
    [26, 38, 96],
)
h2("合否の 5 条件")
table(
    [
        ["#", "条件"],
        ["1", "POST /twiml が &lt;Connect&gt;&lt;Stream url&gt; を返す"],
        ["2", "start から 5 秒以内に挨拶の音声が返る（合計 1 秒以上の有声フレーム）"],
        ["3", "発話後 10 秒以内に返答が返り、STT → LLM → TTS の順に呼ばれ、LLM の入力に STT の文が含まれる"],
        ["4", "エージェントが話している最中に割り込むと clear が返る（普通に話し終えたときは clear しない）"],
        ["5", "stop 後に Room が削除され、relay の待機プールが元の本数に戻る"],
    ],
    [8, 152],
)
h2("結果")
bullets(
    [
        "モックの構成で 10/10 通話が全条件を満たした（担当エージェント）。自分でも作り直して 5 通話、さらに Docker の WSL 連携を有効化した後に 3 通話を回し、すべて合格。",
        "話し終わり → 返答の最初の音: 中央値 0.844〜0.864 秒。うち約 0.6 秒は silero VAD の無音待ち（min_silence_duration 既定 0.55 秒）。モックは即答なので推論時間は含まない。",
        "割り込み → clear: 中央値 約 0.82 秒（サンプル先頭の無音 0.22 秒 + min_interruption_duration 0.5 秒 + 伝送）。",
    ]
)
h2("設計からの主な変更")
table(
    [
        ["変更", "理由"],
        ["割り込み判定を agent 側で行い、データパケット phone.clear で bridge に伝える", "当初は「agent が speaking でなくなったら clear」としたが、普通に話し終えたときも同じ遷移が起き、毎回発話の末尾が切れていた。相手が話している最中に止まったときだけ合図するよう変更"],
        ["Room を作って bridge が参加してから agent を呼ぶ", "挨拶が誰にも購読されないうちに流れ始めるのを防ぐ"],
        ["判定は有声フレーム（RMS &gt; 300）で数える", "bridge は無音中も無音フレームを送り続けるため、media の数では判定が空振りする"],
    ],
    [70, 90],
)

# ---------------------------------------------------------------- 6
story.append(PageBreak())
h1("6. マイルストーン2: 実モデル（Colab T4）")
p("<b>目的:</b> モックを日本語の実モデルに置き換え、Colab の T4 で動かして ngrok で公開する。agent は環境変数（MODELS_BASE_URL とモデル名）を変えるだけで切り替わる。ローカルの RTX 3060（12GB）を T4 の代わりの検証環境とした（12GB に収まれば T4 の 16GB に収まる）。")
h2("構成")
bullets(
    [
        "<b>colab/gateway/:</b> 1 プロセスの FastAPI。モックと同じ契約（書き起こし、チャット、音声合成、API キー、/healthz）。LLM は Ollama へストリームのまま中継。要求ログはメモリ上のみ（発話内容を含むためディスクに書かない）。",
        "<b>start.py:</b> モデルの取得（リビジョン固定、safetensors / CTranslate2 / GGUF のみ）、Ollama の起動、各モデルの読み込みとウォームアップ。Colab とローカルのコンテナで同じものが動く。",
        "<b>voice_models.ipynb:</b> 薄いノートブック。依存の導入、Colab Secrets の読み出し、start.py の起動、ngrok の公開。",
        "<b>compose.models.yml:</b> compose.local.yml に重ねる。--profile gpu でローカル GPU、付けなければ Colab の gateway に向く。",
    ]
)
h2("モデルの比較と選定（すべて RTX 3060 での実測）")
p("<b>STT</b>（LibriVox「グッド・バイ」第 1 章 39 発話・196 秒を電話回線と同じ 8kHz μ-law に通し、青空文庫の本文と比較）")
table(
    [
        ["モデル", "beam", "CER", "かな CER", "1 発話の処理時間（中央値）"],
        ["kotoba-whisper-v2.0-faster", "5", "20.7%", "6.1%", "0.314 秒"],
        ["<b>large-v3-turbo（採用）</b>", "5", "16.1%", "5.4%", "0.316 秒"],
    ],
    [55, 15, 20, 25, 45],
)
p("<b>LLM</b>（Ollama Q4_K_M、agent と同じシステムプロンプト、各 24 応答）")
table(
    [
        ["モデル", "VRAM", "最初のトークン", "最初の文", "長さ", "問題"],
        ["qwen2.5:7b", "4.8 GB", "0.033 秒", "0.202 秒", "53 字", "24 応答中 3 つで中国語・英語が混ざる"],
        ["<b>gemma3:4b（採用）</b>", "2.9 GB", "0.049 秒", "0.101 秒", "27.5 字", "2 つに穴埋め表記が残る。事実を作ることがある"],
        ["qwen3:4b-instruct（参考）", "3.2 GB", "0.025 秒", "0.075 秒", "77 字", "毎回定型句で始まり長い"],
    ],
    [36, 16, 22, 18, 15, 53],
)
p("<b>TTS</b>（各 24 回合成。明瞭さは、合成音を電話回線に通して STT で書き起こしたときのかな CER）")
table(
    [
        ["声", "最初の音声まで（中央値）", "明瞭さ（かな CER）"],
        ["<b>Style-Bert-VITS2 JP-Extra / 小春音アミ（採用）</b>", "0.097 秒", "0.0%"],
        ["Style-Bert-VITS2 JP-Extra / jvnv-F1-jp", "0.093 秒", "3.8%"],
        ["Kokoro-82M / jf_alpha", "0.070 秒", "4.4%"],
        ["Kokoro-82M / jf_tebukuro", "0.072 秒", "8.8%"],
    ],
    [90, 40, 30],
)
h2("ライセンス上の注意")
bullets(
    [
        "Style-Bert-VITS2 ライブラリは AGPL-3.0。社内利用のため採用（利用者確認済み）。第三者にネットワーク越しに提供する場合は gateway のソースを公開できる状態にする必要がある。",
        "小春音アミの声（あみたろの声素材工房）は商用利用可。生成音声を公開する場合はクレジット表記が必要。年齢制限のある用途・宗教・政治・マルチ商法への深い関与・誹謗中傷は禁止。",
        "gemma3:4b は Gemma Terms of Use（禁止用途ポリシーに従う）。whisper・faster-whisper・Ollama は MIT。",
    ]
)

h2("計測結果")
table(
    [
        ["区間", "ローカル RTX 3060", "Colab T4 + ngrok"],
        ["<b>話し終わり → 返答の最初の音（中央値）</b>", "<b>1.941 秒</b>（1.895〜2.074）", "<b>3.224 秒</b>（3.026〜3.581）"],
        ["STT（gateway 内）", "0.670 秒", "0.704 秒"],
        ["LLM の最初のトークン（gateway 内）", "0.052 秒", "0.100 秒"],
        ["TTS の最初の音声（gateway 内）", "0.124 秒", "0.195 秒"],
        ["割り込み → clear", "0.815 秒", "0.818 秒"],
        ["VRAM のピーク", "8,868 MiB（デスクトップ約 1GB を含む）", "未計測"],
        ["E2E の合否", "担当エージェント 10/10、修正後の再確認 3/3 通話合格", "修正後 5/5 通話合格"],
    ],
    [62, 50, 48],
)
bullets(
    [
        "<b>3060 の 1.94 秒の内訳:</b> VAD の無音待ち 約 0.65 秒、STT 約 0.67 秒（GPU の省電力状態からの復帰 約 0.25 秒を含む）、合成音の先頭の無音と伝送 約 0.37 秒。LLM はほぼ効いていない。",
        "<b>Colab との差 1.28 秒:</b> gateway 内の処理時間の差は合計 0.15 秒のみ。大半は ngrok 経由の往復で、接続を使い回した 1 往復が約 0.21 秒（ngrok の入口までは 8ms）、1 回の応答で STT・LLM・TTS の 3 往復。さらに T4 は最初の 1 文を作り終えるまでが約 0.3 秒遅い。",
        "区間の間の値はローカルと Colab の時計を比べるため時計のずれを含む。上表は gateway 内の値と、ローカルの時計だけで測った合計のみを載せた。",
    ]
)

h2("見つけて直した不具合")
table(
    [
        ["#", "症状", "原因", "修正と効果"],
        ["1", "（M1）普通に話し終えたときも clear が出て、発話の末尾が毎回切れる", "「speaking から離れたら clear」の条件が、自然な終了と割り込みを区別していなかった", "相手が話している最中に止まったときだけ agent が合図。自然終了の clear 0 回、割り込み時 1 回を E2E で確認"],
        ["2", "起動直後の 1 通話目で LLM の最初の応答が 3.3 秒、割り込みの返答が再生されず条件 4 で失敗（2 回再現）", "ウォームアップが重みの読み込みだけで推論を走らせておらず、最初の推論で GPU カーネルの JIT コンパイルが起きていた（12.95 秒）", "起動時に会話 4 往復の推論を済ませてから受付開始。JIT キャッシュ（CUDA_CACHE_PATH、約 65MB）を保存。1 通話目も合格、再起動時のウォームアップ 13.06 → 0.33 秒、起動 46 → 16.8 秒"],
        ["3", "起動直後の 1 通話目に agent が来ない", "compose up --wait が agent の LiveKit 登録を待たず、登録の 2 秒前に発信していた（ログで確認）", "登録まで 503 を返す :8081/ を Docker のヘルスチェックに設定。起動直後から 5/5 合格"],
    ],
    [6, 42, 52, 60],
)

# ---------------------------------------------------------------- 7
story.append(PageBreak())
h1("7. テストと検証の一覧")
table(
    [
        ["対象", "件数", "内容"],
        ["relay", "12", "割り当て、待機なしでのタイムアウト、待機中の切断、Twilio 署名（公式の例で照合）、オリジン検証"],
        ["bridge", "29", "μ-law（Python 3.12 の audioop と全サンプル一致）、Twilio イベントのパース、通話の状態遷移、送出ペースと clear のタイミング"],
        ["agent", "8（+7）", "実際の openai プラグインでモックを呼ぶ契約テスト。+7 は gateway が動いているときだけ走る契約テスト（ローカル GPU と Colab の両方で 7/7 合格）"],
        ["tools", "2", "偽 Twilio ⇔ 実 relay ⇔ 実 bridge（LiveKit の代わりにエコー）、待機プールが空のときの切断"],
        ["colab/gateway", "15", "HTTP 契約（偽のモデルと偽の Ollama、GPU 不要）"],
        ["E2E（モック）", "—", "5 条件。中央値 0.85〜0.89 秒"],
        ["E2E（3060 実モデル）", "—", "5 条件 + 書き起こしの内容（「大男」）。中央値 1.94 秒"],
        ["E2E（Colab T4）", "—", "同上。中央値 3.22 秒"],
        ["ノートブック", "—", "Colab に似せた GPU コンテナで nbclient により上から実行（ngrok 部分のみ置換）。その後、利用者が実際の Colab で実行し、ngrok 経由で疎通"],
    ],
    [32, 16, 112],
)

# ---------------------------------------------------------------- 8
h1("8. 未解決の課題とリスク")
table(
    [
        ["区分", "内容", "対応方針"],
        ["原因不明", "最初の Colab 実行で、agent 登録後の 1 通話目の挨拶が 5 秒以内に届かなかったことが 1 度あった（TTS は時間どおり合成済み）。以後 15 通話では再現せず", "記録して経過観察。再現したら bridge の購読状況を調べる"],
        ["遅延", "Colab + ngrok で 3.2 秒。うち約 0.6 秒は ngrok の往復、約 0.65 秒は VAD の無音待ち", "マイルストーン5で、往復の削減、VAD の無音待ちの調整、合成音の先頭の無音（約 0.26 秒）の除去を検討"],
        ["モデルの挙動", "Whisper が無音を「ご視聴ありがとうございました」と書き起こすことがある。gemma3 が事実を作ることがある", "プロンプトと入力側の対策をマイルストーン5で検討"],
        ["運用", "Colab はセッションの時間制限と切断がある。Colab の利用規約上の制約にも注意", "本番運用では常時稼働の GPU 環境への移行を検討"],
        ["セキュリティ", "検証時の MODELS_API_KEY が推測しやすい値だった", "ランダムな値（例: openssl rand -hex 32）への変更を利用者に依頼済み"],
        ["未検証", "本番用 voice-infra/compose.yml は構文チェックのみ。WebSocket 接続時の Twilio 署名は実 Twilio で未確認。Google ドライブ上のモデル読み込み速度", "マイルストーン3・4で確認"],
        ["環境", "Docker Desktop の再起動で WSL 連携が外れたことがある", "外れたら Settings → Resources → WSL integration で再度有効化"],
    ],
    [20, 80, 60],
)

# ---------------------------------------------------------------- 9
h1("9. 次のステップ")
table(
    [
        ["#", "内容", "確認ポイント"],
        ["3", "Terraform で AWS（東京）を構築: VPC、パブリック / プライベートサブネット、IGW、NAT インスタンス、relay と voice-infra の EC2（ARM）、CloudFront、Security Group、SSM", "費用が発生するため、作成前に利用者の確認を取る。NAT → インターネット → CloudFront → IGW → relay の経路の疎通"],
        ["4", "Twilio の番号の Webhook を CloudFront の URL に設定し、実際に電話をかける", "Twilio の署名検証、CloudFront 経由の WebSocket の安定性"],
        ["5", "遅延の調整、割り込み、切断時の処理", "上記の課題の解消と再計測"],
    ],
    [8, 90, 62],
)

# ---------------------------------------------------------------- appendix
story.append(PageBreak())
h1("付録 A. コミット履歴")
commits = [
    ("aa382d4", "docs(milestone-1): add local E2E design and agent project skeleton"),
    ("38e45b9", "feat(bridge): add μ-law codec and Twilio event parsing"),
    ("2142cad", "feat(relay): add Twilio WebSocket relay with an idle bridge pool"),
    ("bb25121", "feat(mock-models): add OpenAI-compatible mock STT, LLM and TTS"),
    ("a855410", "feat(agent): add Japanese cascade agent worker"),
    ("440b515", "feat(bridge): add call session, paced outbound and LiveKit leg"),
    ("3e9efa8", "build: pin pytest-timeout 2.4.0 since 2.5.0 is yanked"),
    ("6f749a3", "feat(tools): add fake Twilio client, speech sample fetch and VAD check"),
    ("b061dbc", "feat(mock-models): serve the request log at GET /requests"),
    ("f23ef46", "fix(bridge): log third-party libraries at WARNING"),
    ("d3a03f4", "build(agent): run Hugging Face offline after downloading models"),
    ("9ec239d", "feat(voice-infra): add single-node LiveKit config and production compose"),
    ("5992488", "feat: add compose.local.yml for the local E2E stack"),
    ("d0fa92e", "feat(tools): add the milestone 1 E2E"),
    ("79c3d0c", "docs: add README and record milestone 1 deviations and results"),
    ("d88b12d", "docs(milestone-2): add real-model design for Colab T4"),
    ("bd5999f", "feat(gateway): add the OpenAI-compatible model gateway"),
    ("455129c", "feat(gateway): load the real models and start Ollama from one script"),
    ("b44ef74", "feat: add compose.models.yml to run the agent on real models"),
    ("7819eea", "test(agent): run the plugin contract against a live model gateway"),
    ("16da18c", "feat(tools): check what STT heard and split latency by gateway stage"),
    ("c32edbb", "feat(colab): add the notebook that serves the models from a Colab T4"),
    ("d4aaee3", "chore(voice-infra): point .env.example at the Colab gateway's models"),
    ("5d62c69", "docs: record the milestone 2 model picks, numbers and run steps"),
    ("f91b6ad", "fix(gateway): warm up the LLM with real turns before serving"),
    ("f3b88e3", "fix(agent): report healthy only after LiveKit registers the worker"),
]
table([["コミット", "内容"]] + [[h, m] for h, m in commits], [22, 138])
note("ブランチ: feat/milestone-1-local-e2e（aa382d4〜79c3d0c）、feat/milestone-2-models（その上に d88b12d〜f3b88e3）。リモートリポジトリがないため PR は未作成。")

h1("付録 B. 主な実行手順")
h2("単体テスト")
story.append(Paragraph("(cd relay &amp;&amp; uv run pytest)<br/>(cd voice-infra/bridge &amp;&amp; uv run pytest)<br/>(cd voice-infra/agent &amp;&amp; uv run pytest)<br/>(cd tools &amp;&amp; uv run pytest)<br/>(cd colab/gateway &amp;&amp; uv run pytest)", S["code"]))
h2("ローカル E2E（モック）")
story.append(Paragraph("docker compose -f compose.local.yml up -d --build --wait<br/>cd tools &amp;&amp; uv run python -I fetch_speech.py &amp;&amp; uv run python e2e.py --calls 5", S["code"]))
h2("実モデル（ローカル GPU）")
story.append(Paragraph("docker compose -f compose.local.yml -f compose.models.yml --profile gpu up -d --build --wait<br/>cd tools &amp;&amp; uv run python e2e.py --expect-words 大男 --calls 5", S["code"]))
h2("実モデル（Colab）")
story.append(Paragraph("export MODELS_BASE_URL=https://&lt;NGROK_DOMAIN&gt;/v1<br/>read -rs MODELS_API_KEY &amp;&amp; export MODELS_API_KEY<br/>docker compose -f compose.local.yml -f compose.models.yml up -d --build --wait<br/>cd tools &amp;&amp; uv run python e2e.py --models-url \"${MODELS_BASE_URL%/v1}\" --models-api-key \"$MODELS_API_KEY\" --expect-words 大男 --calls 5", S["code"]))


def on_page(canvas, doc):
    canvas.saveState()
    canvas.setFont("JP", 7.5)
    canvas.setFillColor(MUTED)
    if doc.page > 1:
        canvas.drawString(18 * mm, 287 * mm, "電話音声エージェント環境 構築レポート")
        canvas.drawRightString(192 * mm, 287 * mm, "2026-11-29")
    canvas.drawCentredString(105 * mm, 10 * mm, f"{doc.page}")
    canvas.restoreState()


doc = SimpleDocTemplate(
    OUT,
    pagesize=A4,
    leftMargin=18 * mm,
    rightMargin=18 * mm,
    topMargin=18 * mm,
    bottomMargin=16 * mm,
    title="電話音声エージェント環境 構築レポート",
    author="Claude Code",
    subject="マイルストーン1・2の実施内容",
)
doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
print("wrote", OUT)
