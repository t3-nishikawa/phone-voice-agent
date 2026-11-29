"""Formal TeX-styled technical build report generator for phone-voice-agent.

Generates a formal Japanese engineering report (jsarticle/jlreq-inspired typography,
booktabs tables, numbered equations, and TikZ-style inline SVG architecture/sequence
diagrams) and compiles it to PDF via headless Chromium (Playwright).

Usage:
    web/.venv/bin/python docs/reports/make_final_report.py docs/reports/final-report-2026-11-29.pdf
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from diagrams import (
    fig_agent_gateway,
    fig_bridge_pipeline,
    fig_colab_lifecycle,
    fig_latency_breakdown,
    fig_relay_internals,
    fig_seq_call_setup,
    fig_seq_turn_bargein,
    fig_system_architecture,
)


def _font_url(candidates: list[str]) -> str | None:
    for path in candidates:
        if Path(path).exists():
            return f"file://{path}"
    return None


def _build_font_css() -> str:
    rules: list[str] = []
    specs = [
        ("TeXMincho", "400", "normal", [
            "/mnt/c/Windows/Fonts/yumin.ttf",
            "/mnt/c/Windows/Fonts/BIZ-UDMinchoM.ttc",
            "/usr/share/fonts/opentype/ipafont-mincho/ipam.ttf",
            "/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf",
        ]),
        ("TeXMincho", "700", "normal", [
            "/mnt/c/Windows/Fonts/yumindb.ttf",
            "/mnt/c/Windows/Fonts/BIZ-UDMinchoM.ttc",
            "/mnt/c/Windows/Fonts/BIZ-UDGothicB.ttc",
            "/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf",
        ]),
        ("TeXGothic", "400", "normal", [
            "/mnt/c/Windows/Fonts/BIZ-UDGothicR.ttc",
            "/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf",
        ]),
        ("TeXGothic", "700", "normal", [
            "/mnt/c/Windows/Fonts/BIZ-UDGothicB.ttc",
            "/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf",
        ]),
        ("TeXLatin", "400", "normal", [
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
            "/mnt/c/Windows/Fonts/times.ttf",
        ]),
        ("TeXLatin", "700", "normal", [
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
            "/mnt/c/Windows/Fonts/timesbd.ttf",
        ]),
        ("TeXLatin", "400", "italic", [
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf",
            "/mnt/c/Windows/Fonts/timesi.ttf",
        ]),
        ("TeXMono", "400", "normal", [
            "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        ]),
        ("TeXMono", "700", "normal", [
            "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        ]),
    ]
    for family, weight, style, paths in specs:
        url = _font_url(paths)
        if url:
            rules.append(
                f'@font-face {{ font-family: "{family}"; src: url("{url}"); '
                f"font-weight: {weight}; font-style: {style}; }}"
            )
    return "\n".join(rules)


CSS_TEMPLATE = """
__FONT_CSS__

@page {
  size: A4;
  margin: 22mm 19mm 21mm 19mm;
  @top-left {
    content: "電話音声エージェント基盤 設計・構築および検証報告書";
    font-family: "TeXLatin", "TeXMincho", serif;
    font-size: 7.5pt;
    color: #334155;
    border-bottom: 0.45pt solid #475569;
    padding-bottom: 3pt;
    margin-bottom: 7pt;
    vertical-align: bottom;
    white-space: nowrap;
  }
  @top-center {
    content: "";
    border-bottom: 0.45pt solid #475569;
    padding-bottom: 3pt;
    margin-bottom: 7pt;
    vertical-align: bottom;
  }
  @top-right {
    content: "PVA-TR-2026-1129";
    font-family: "TeXLatin", serif;
    font-size: 7.5pt;
    color: #334155;
    border-bottom: 0.45pt solid #475569;
    padding-bottom: 3pt;
    margin-bottom: 7pt;
    vertical-align: bottom;
    white-space: nowrap;
  }
  @bottom-center {
    content: "— " counter(page) " / " counter(pages) " —";
    font-family: "TeXLatin", serif;
    font-size: 8.5pt;
    color: #334155;
    vertical-align: top;
    padding-top: 6pt;
  }
}

@page :first {
  margin-top: 18mm;
  @top-left { content: none; border: none; }
  @top-center { content: none; border: none; }
  @top-right { content: none; border: none; }
  @bottom-center { content: none; }
}

* { box-sizing: border-box; }

html, body {
  margin: 0;
  padding: 0;
  color: #111827;
  font-family: "TeXLatin", "TeXMincho", serif;
  font-size: 9.2pt;
  line-height: 1.62;
  font-feature-settings: "palt" 0;
  -webkit-print-color-adjust: exact;
  print-color-adjust: exact;
}

/* Title Block (LaTeX technical report style) */
.title-block {
  border-top: 1.6pt solid #0f172a;
  border-bottom: 0.7pt solid #0f172a;
  padding: 12pt 0 10pt 0;
  margin-bottom: 12pt;
  text-align: center;
}
.title-meta-top {
  display: flex;
  justify-content: space-between;
  font-family: "TeXLatin", "TeXGothic", sans-serif;
  font-size: 7.8pt;
  letter-spacing: 0.06em;
  color: #334155;
  border-bottom: 0.45pt solid #64748b;
  padding-bottom: 4pt;
  margin-bottom: 11pt;
}
.doc-title {
  font-family: "TeXGothic", "TeXMincho", sans-serif;
  font-size: 17.5pt;
  font-weight: 700;
  line-height: 1.35;
  color: #0f172a;
  margin: 0 0 6pt 0;
  letter-spacing: 0.02em;
}
.doc-subtitle {
  font-family: "TeXLatin", "TeXMincho", serif;
  font-size: 9.8pt;
  color: #334155;
  margin: 0 0 11pt 0;
  line-height: 1.45;
}
.doc-authors {
  font-size: 8.6pt;
  color: #1e293b;
  line-height: 1.5;
}
.doc-authors code {
  font-size: 8pt;
}

/* Abstract */
.abstract {
  margin: 10pt 9mm 12pt 9mm;
  padding: 8pt 11pt;
  border-top: 0.6pt solid #334155;
  border-bottom: 0.6pt solid #334155;
  background: #fafafa;
}
.abstract-title {
  text-align: center;
  font-family: "TeXGothic", sans-serif;
  font-size: 9.2pt;
  font-weight: 700;
  letter-spacing: 0.25em;
  margin: 0 0 5pt 0;
  color: #0f172a;
}
.abstract p {
  margin: 0;
  font-size: 8.7pt;
  line-height: 1.58;
  text-align: justify;
}
.keywords {
  margin-top: 5pt;
  font-size: 8.1pt;
  color: #334155;
}
.keywords b {
  font-family: "TeXGothic", sans-serif;
  color: #0f172a;
}

/* Table of Contents */
.toc {
  margin: 10pt 0 6pt 0;
  padding: 8pt 10pt;
  border: 0.5pt solid #cbd5e1;
  background: #ffffff;
}
.toc-title {
  font-family: "TeXGothic", sans-serif;
  font-size: 9.5pt;
  font-weight: 700;
  margin: 0 0 6pt 0;
  padding-bottom: 3pt;
  border-bottom: 0.5pt solid #94a3b8;
  color: #0f172a;
}
.toc-grid {
  column-count: 2;
  column-gap: 18pt;
  font-size: 8.2pt;
  line-height: 1.55;
}
.toc-sec {
  font-family: "TeXGothic", sans-serif;
  font-weight: 700;
  color: #0f172a;
  margin-top: 3pt;
  break-inside: avoid;
}
.toc-sub {
  padding-left: 11pt;
  color: #334155;
  break-inside: avoid;
}

/* Headings (Japanese TeX jsarticle style: Gothic Bold headings + Mincho body) */
h1 {
  font-family: "TeXGothic", sans-serif;
  font-size: 12.2pt;
  font-weight: 700;
  color: #0f172a;
  margin: 16pt 0 6pt 0;
  padding-bottom: 2.5pt;
  border-bottom: 0.8pt solid #1e293b;
  break-after: avoid;
  page-break-after: avoid;
}
h1 .secno {
  font-family: "TeXLatin", "TeXGothic", serif;
  margin-right: 6pt;
}
h2 {
  font-family: "TeXGothic", sans-serif;
  font-size: 10.2pt;
  font-weight: 700;
  color: #0f172a;
  margin: 11pt 0 4pt 0;
  break-after: avoid;
  page-break-after: avoid;
}
h2 .secno {
  font-family: "TeXLatin", "TeXGothic", serif;
  margin-right: 5pt;
}
h3 {
  font-family: "TeXGothic", sans-serif;
  font-size: 9.3pt;
  font-weight: 700;
  color: #1e293b;
  margin: 8pt 0 3pt 0;
  break-after: avoid;
  page-break-after: avoid;
}

p {
  margin: 0 0 5.5pt 0;
  text-align: justify;
  text-justify: inter-ideograph;
  orphans: 3;
  widows: 3;
}
p.indent {
  text-indent: 1em;
}

ul, ol {
  margin: 2pt 0 6pt 0;
  padding-left: 16pt;
}
li {
  margin-bottom: 2.5pt;
  text-align: justify;
}
li b, p b {
  font-family: "TeXMincho", serif;
  font-weight: 700;
}

code {
  font-family: "TeXMono", monospace;
  font-size: 8.1pt;
  background: #f3f4f6;
  padding: 0.5pt 2.5pt;
  border-radius: 1.5pt;
  color: #0f172a;
  overflow-wrap: anywhere;
}

pre {
  font-family: "TeXMono", monospace;
  font-size: 7.5pt;
  line-height: 1.45;
  background: #f8fafc;
  border: 0.5pt solid #cbd5e1;
  border-left: 2pt solid #1a365d;
  padding: 6pt 8pt;
  margin: 4pt 0 8pt 0;
  white-space: pre-wrap;
  overflow-wrap: break-word;
  break-inside: avoid;
  page-break-inside: avoid;
}

/* Equations */
.eq-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 6pt 0 7pt 0;
  padding: 4pt 8pt;
  background: #fafafa;
  border-top: 0.35pt solid #e2e8f0;
  border-bottom: 0.35pt solid #e2e8f0;
  break-inside: avoid;
  page-break-inside: avoid;
}
.eq-body {
  flex: 1;
  text-align: center;
  font-family: "TeXLatin", "TeXMincho", serif;
  font-size: 9.2pt;
  color: #0f172a;
}
.eq-body i {
  font-family: "TeXLatin", serif;
  font-style: italic;
}
.eq-body sub, .eq-body sup {
  font-size: 72%;
}
.eq-num {
  font-family: "TeXLatin", serif;
  font-size: 8.8pt;
  color: #334155;
  margin-left: 10pt;
}

/* Booktabs Tables */
.table-wrap {
  margin: 7pt 0 9pt 0;
  break-inside: avoid;
  page-break-inside: avoid;
}
.tbl-cap {
  font-size: 8.4pt;
  color: #1e293b;
  margin-bottom: 3pt;
  break-after: avoid;
  page-break-after: avoid;
}
.tbl-cap b {
  font-family: "TeXGothic", sans-serif;
  color: #0f172a;
  margin-right: 4pt;
}
table.booktabs {
  width: 100%;
  border-collapse: collapse;
  border-top: 1.2pt solid #0f172a;
  border-bottom: 1.2pt solid #0f172a;
  font-size: 8.0pt;
  line-height: 1.44;
  font-variant-numeric: tabular-nums;
}
table.booktabs thead th {
  font-family: "TeXGothic", sans-serif;
  font-weight: 700;
  text-align: left;
  padding: 4pt 5pt;
  border-bottom: 0.65pt solid #0f172a;
  background: #f8fafc;
  color: #0f172a;
  vertical-align: bottom;
}
table.booktabs tbody td {
  padding: 3.5pt 5pt;
  border-bottom: 0.35pt solid #e2e8f0;
  vertical-align: top;
}
table.booktabs tbody tr:last-child td {
  border-bottom: none;
}
table.booktabs .num {
  text-align: right;
  white-space: nowrap;
}
table.booktabs .mono {
  font-family: "TeXMono", monospace;
  font-size: 7.4pt;
}
table.booktabs tr.highlight td {
  background: #f1f5f9;
  font-weight: 700;
}
table.booktabs tr.total td {
  border-top: 0.65pt solid #334155;
  font-weight: 700;
  background: #f8fafc;
}
.tbl-note {
  font-size: 7.6pt;
  color: #475569;
  margin-top: 2.5pt;
  line-height: 1.42;
}

/* Figures & TikZ SVG typography */
figure {
  margin: 8pt 0 10pt 0;
  padding: 0;
  break-inside: avoid;
  page-break-inside: avoid;
}
.fig-frame {
  border: 0.5pt solid #cbd5e1;
  background: #ffffff;
  padding: 5pt 6pt;
}
figcaption {
  font-size: 8.2pt;
  color: #1e293b;
  margin-top: 4pt;
  line-height: 1.45;
  text-align: justify;
}
figcaption b {
  font-family: "TeXGothic", sans-serif;
  color: #0f172a;
  margin-right: 4pt;
}
svg.tikz .svg-b {
  font-family: "TeXGothic", sans-serif;
  font-size: 9.0px;
  font-weight: 700;
  fill: #0f172a;
}
svg.tikz .svg-b-navy {
  font-family: "TeXGothic", sans-serif;
  font-size: 9.0px;
  font-weight: 700;
  fill: #1a365d;
}
svg.tikz .svg-b-red {
  font-family: "TeXGothic", sans-serif;
  font-size: 9.0px;
  font-weight: 700;
  fill: #8b1e24;
}
svg.tikz .svg-s {
  font-family: "TeXMincho", "TeXGothic", serif;
  font-size: 8.0px;
  fill: #334155;
}
svg.tikz .svg-s-navy {
  font-family: "TeXMincho", "TeXGothic", serif;
  font-size: 8.0px;
  fill: #1a365d;
}
svg.tikz .svg-s-red {
  font-family: "TeXMincho", "TeXGothic", serif;
  font-size: 8.0px;
  fill: #8b1e24;
}
svg.tikz .svg-m {
  font-family: "TeXMono", monospace;
  font-size: 7.7px;
  fill: #1e293b;
}
svg.tikz .svg-m-navy {
  font-family: "TeXMono", monospace;
  font-size: 7.7px;
  fill: #1a365d;
}
svg.tikz .svg-m-red {
  font-family: "TeXMono", monospace;
  font-size: 7.7px;
  fill: #8b1e24;
}
svg.tikz .svg-m-xs {
  font-family: "TeXMono", monospace;
  font-size: 6.9px;
  fill: #8b1e24;
}
svg.tikz .svg-m-inv {
  font-family: "TeXMono", monospace;
  font-size: 7.8px;
  font-weight: 700;
  fill: #ffffff;
}

/* Callout / Remark box */
.remark {
  border-left: 2pt solid #334155;
  background: #f8fafc;
  padding: 5pt 8pt;
  margin: 6pt 0 7pt 0;
  font-size: 8.4pt;
  line-height: 1.5;
  color: #1e293b;
  break-inside: avoid;
  page-break-inside: avoid;
}
.remark b {
  font-family: "TeXGothic", sans-serif;
  color: #0f172a;
}

.page-break {
  page-break-before: always;
  break-before: page;
}
"""


def build_html() -> str:
    css = CSS_TEMPLATE.replace("__FONT_CSS__", _build_font_css())
    html = """<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<title>電話音声エージェント基盤 設計・構築および検証報告書</title>
<style>
__CSS__
</style>
</head>
<body>

<!-- ============================ TITLE PAGE / HEADER ============================ -->
<div class="title-block">
  <div class="title-meta-top">
    <span>TECHNICAL REPORT / 技術構築報告書</span>
    <span>文書番号: PVA-TR-2026-1129</span>
    <span>作成日: 2026年11月29日</span>
  </div>
  <div class="doc-title">電話音声エージェント基盤 設計・構築および検証報告書</div>
  <div class="doc-subtitle">Twilio Media Streams・AWS VPC 分離中継・LiveKit カスケード音声基盤および<br>Google Colab GPU 推論ゲートウェイの設計・実装と実測評価</div>
  <div class="doc-authors">
    対象リポジトリ: <code>github.com/t3-nishikawa/phone-voice-agent</code> (private, <code>main</code> ブランチ)<br>
    対象範囲: マイルストーン 1 (ローカル E2E) ／ マイルストーン 2 (実モデル選定・Colab) ／ Colab 自動化 (<code>colab/ops</code>) ／ マイルストーン 3 (AWS 本番構築・実電話検証) ／ ブラウザ通話 UI (<code>web/</code>)
  </div>
</div>

<div class="abstract">
  <div class="abstract-title">概 要</div>
  <p>
    本報告書は、公衆電話網 (PSTN) からの着信を Twilio Media Streams 経由で受信し、パブリックサブネット上の WebSocket 中継サーバー (<code>relay</code>) とプライベートサブネット上の LiveKit 音声基盤 (<code>bridge</code>・<code>livekit-server</code>・<code>agent</code>) を接続し、Google Colab (NVIDIA T4) 上で稼働する日本語カスケード型音声モデル群 (STT: <code>faster-whisper large-v3-turbo</code>、LLM: <code>gemma3:4b</code>、TTS: <code>Style-Bert-VITS2 JP-Extra</code>) とリアルタイム対話を行うシステム一式の設計・内部処理・自動運用基盤および検証結果を詳述するものである。独自ドメイン非所有の制約下で Twilio の正規 TLS 要件を満たすため、Amazon CloudFront の既定証明書を前段に配置し、Elastic IP を用いずに Terraform 変数 1 つでオリジン DNS 名を自動追従させる構成を確立した。また、プライベートサブネット内の <code>bridge</code> から NAT インスタンス・インターネット・CloudFront・IGW を経由して <code>relay</code> へ待機 WebSocket プールを常時維持する接続方式と、発話割り込み (barge-in) 時の電話側バッファ即時フラッシュ機構を実装した。AWS 東京リージョン本番環境での自動 E2E 試験は 5/5 通話すべて合格し、発話終了から初回応答音声到達までの中央値は 3.121 秒、待機接続の無切断維持は 16.5 分を確認した。さらに実電話番号 (<code>+81 50-1809-7600</code>) への着信試験において、Twilio 署名検証を有効化した状態で 52 秒間の日本語双方向通話に成功した。検証完了後、AWS の全 3 インスタンス、Colab VM およびローカル Docker 環境はすべて停止済みである。
  </p>
  <div class="keywords">
    <b>キーワード:</b> Twilio Media Streams, WebSocket 中継, LiveKit Agents, カスケード型音声対話, G.711 μ-law, Barge-in 制御, AWS VPC / CloudFront / Terraform, Google Colab 自動運用
  </div>
</div>

<div class="toc">
  <div class="toc-title">目 次</div>
  <div class="toc-grid">
    <div class="toc-sec">1. はじめに（目的・要件および設計判断）</div>
    <div class="toc-sub">1.1 要件定義と達成状況</div>
    <div class="toc-sub">1.2 主要な設計判断とトレードオフ</div>
    <div class="toc-sec">2. システム全体アーキテクチャとネットワーク構成</div>
    <div class="toc-sub">2.1 ネットワークトポロジと通信マトリクス</div>
    <div class="toc-sub">2.2 多層防御・認証および秘密情報分離</div>
    <div class="toc-sec">3. コンポーネント内部設計と処理詳細</div>
    <div class="toc-sub">3.1 WebSocket 中継サーバー (relay)</div>
    <div class="toc-sub">3.2 音声プロトコル変換ブリッジ (bridge)</div>
    <div class="toc-sub">3.3 カスケード型音声エージェント (agent) と LiveKit</div>
    <div class="toc-sub">3.4 モデルゲートウェイ (colab/gateway) と GPU 推論</div>
    <div class="toc-sub">3.5 ブラウザ通話フロントエンド (web)</div>
    <div class="toc-sec">4. 主要処理シーケンスとデータフロー</div>
    <div class="toc-sub">4.1 着信確立〜初回挨拶送出シーケンス</div>
    <div class="toc-sub">4.2 発話応答カスケード・割り込み制御・終話シーケンス</div>
    <div class="toc-sec">5. インフラ自動化・デプロイおよび Colab 運用基盤</div>
    <div class="toc-sub">5.1 Colab ヘッドレスライフサイクル管理 (colab/ops)</div>
    <div class="toc-sub">5.2 AWS Terraform 構成と冪等デプロイ (infra)</div>
    <div class="toc-sec">6. モデル選定実験およびエンドツーエンド検証結果</div>
    <div class="toc-sub">6.1 実モデル比較実験・VRAM およびライセンス評価</div>
    <div class="toc-sub">6.2 環境別 E2E 遅延分析・本番および実電話検証</div>
    <div class="toc-sec">7. 検証過程で判明した障害と根本対処</div>
    <div class="toc-sec">8. 運用コスト・現状および残存課題</div>
    <div class="toc-sec">付録 A. 主要ファイル構成と運用コマンドリファレンス</div>
  </div>
</div>

<!-- ============================ SECTION 1 ============================ -->
<div class="page-break"></div>
<h1><span class="secno">1.</span>はじめに（目的・要件および設計判断）</h1>

<h2><span class="secno">1.1</span>要件定義と達成状況</h2>
<p>
  本研究開発の目的は、公衆電話網から架電した発信者がリアルタイムに日本語音声エージェントと会話できる検証環境を、クラウドネットワーク分離・推論オフロード・自動起動停止の制約下で構築し、再現可能な自動検証および実通話によって動作を実証することである。当初提示された 9 項目の要件に対する実装上の対応と実証結果を表 1 に示す。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 1:</b> 当初要件と実装対応・検証結果の対照</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:28%;">要件項目</th>
        <th style="width:42%;">実装上の対応</th>
        <th style="width:30%;">検証方法および結果</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td>Twilio で着信を受け Media Streams で音声を流す</td>
        <td><code>POST /twiml</code> が <code>&lt;Connect&gt;&lt;Stream url="wss://.../twilio"/&gt;</code> を返却し、双方向 μ-law 8 kHz ストリームを確立する。</td>
        <td>実番号 (<code>+81 50-1809-7600</code>) への着信で <code>/twiml</code> 200、署名検証有効、52 秒の対話に成功。</td>
      </tr>
      <tr>
        <td>WebSocket 中継サーバーを構築する</td>
        <td>FastAPI 製の <code>relay</code> をパブリックサブネットに配置し、Twilio と <code>bridge</code> 双方からの WS を透過中継する。</td>
        <td>単体テスト 12 件、ローカル・本番 E2E、実通話ログで疎通を確認。</td>
      </tr>
      <tr>
        <td>音声基盤は LiveKit・カスケード構成を採用する</td>
        <td>単一ノード <code>livekit-server v1.13.11</code> 上で <code>livekit-agents 1.9</code> による VAD・EOU・STT→LLM→TTS を構成する。</td>
        <td>E2E 5 条件 (挨拶・応答・割り込み <code>clear</code>・終話 Room 削除) に全件合格。</td>
      </tr>
      <tr>
        <td>モデルはすべて Google Colab で稼働させる</td>
        <td>Colab T4 上に単一 FastAPI ゲートウェイ (<code>colab/gateway</code>) を立て、faster-whisper・Ollama・Style-Bert-VITS2 を集約する。</td>
        <td>契約テスト 7/7、Colab T4 E2E 5/5、実電話 2 回目の全応答を gateway 経由で処理。</td>
      </tr>
      <tr>
        <td>LiveKit 前段に音声変換ブリッジを配置する</td>
        <td><code>bridge</code> が G.711 μ-law 8 kHz ⇔ int16 PCM 変換、20 ms 送出ペーシング、割り込み <code>clear</code> を担う。</td>
        <td>単体テスト 29 件 (<code>audioop</code> と全標本ビット一致)、実通話で無破綻を確認。</td>
      </tr>
      <tr>
        <td>LiveKit とブリッジを音声基盤サーバー上にコンテナ化する</td>
        <td>プライベートサブネットの <code>pva-voice</code> (EC2 <code>t4g.medium</code>) 上で <code>docker compose</code> (<code>network_mode: host</code>) として稼働する。</td>
        <td>SSM Run Command 経由の自動ビルド・起動 (75 秒) および <code>HEALTHCHECK</code> 通過を確認。</td>
      </tr>
      <tr>
        <td>中継をパブリック、LiveKit 系をプライベートに分離する</td>
        <td>VPC <code>10.40.0.0/16</code> を Public (<code>10.40.0.0/24</code>) と Private (<code>10.40.1.0/24</code>) に分割し、<code>pva-voice</code> のインバウンドを全拒否とする。</td>
        <td><code>pva-relay</code> 直接アクセス応答なし (SG 遮断)、<code>pva-voice</code> インバウンドルール 0 件を確認。</td>
      </tr>
      <tr>
        <td>LiveKit 系から中継へ一度インターネット経由で IGW から接続する</td>
        <td><code>bridge</code> が <code>wss://&lt;CloudFront&gt;/bridge</code> へ外向き接続し、<code>NAT → Internet → CloudFront → IGW → relay</code> を経由する。</td>
        <td>本番 <code>/healthz</code> で <code>idle_bridges: 2</code> を確認。16.5 分間の待機で切断 0 回。</td>
      </tr>
    </tbody>
  </table>
</div>

<h2><span class="secno">1.2</span>主要な設計判断とトレードオフ</h2>
<p>
  当初要件のうち、インフラ基盤および通信方式については運用制約 (独自ドメイン非所有・検証時のみ稼働する低コスト運用・低遅延通話) に基づき複数の設計決定を行った。表 2 に主要論点ごとの決定事項と採用・棄却の根拠を示す。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 2:</b> 主要アーキテクチャ設計判断とトレードオフ</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:19%;">論点</th>
        <th style="width:27%;">採用方針</th>
        <th style="width:54%;">技術的根拠および棄却案との比較</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td>クラウド基盤と TLS 終端</td>
        <td>OCI 案から <b>AWS 東京 + Amazon CloudFront</b> へ変更</td>
        <td>Twilio Media Streams は正規 CA 署名の TLS 証明書 (<code>wss://</code>) を必須とする。独自ドメインを所有・取得できない前提では ALB + ACM は利用不可であり、既定ドメイン (<code>*.cloudfront.net</code>) に正規証明書が自動付与される CloudFront を採用した。</td>
      </tr>
      <tr>
        <td>プライベートサブネット出口</td>
        <td><b>NAT インスタンス (<code>fck-nat</code>, <code>t4g.nano</code>)</b></td>
        <td>AWS マネージド NAT Gateway は常時稼働で月額約 $45 を要する。単一 AZ の検証環境では <code>fck-nat</code> により常時稼働月額 $3.94、停止中 $0 まで圧縮し、要件の「インターネット経由」経路も同様に成立させた。</td>
      </tr>
      <tr>
        <td>relay ⇔ bridge 接続モデル</td>
        <td><b>待機プール方式</b> (<code>POOL_SIZE = 2</code>)</td>
        <td>制御チャネル + 通話ごとの折り返し接続案は、専用制御プロトコルが増えるうえ通話開始時に TLS ハンドシェイク 1 往復分の遅延が発生する。待機プール方式は常時 2 本の WSS を張り、<code>start</code> 到着時に即時割当・JSON 透過中継することで初回応答遅延と実装複雑度を同時に削減した。</td>
      </tr>
      <tr>
        <td>Colab 公開方式とキャッシュ</td>
        <td><b>ngrok 無料固定ドメイン</b>・モデルは起動時 <code>/content</code> へ取得</td>
        <td>固定ドメインにより Colab 再起動後も AWS 側 <code>MODELS_BASE_URL</code> の変更が不要となる。Google Drive マウントはブラウザ対話同意が必須でヘッドレス自動化できないため、<code>colab/ops</code> では毎回 6.2 GB を取得する方針とした。</td>
      </tr>
      <tr>
        <td>TTS ライブラリ選定</td>
        <td><b>Style-Bert-VITS2 JP-Extra</b> (AGPL-3.0)</td>
        <td>8 kHz μ-law 往復後のかな CER 0.0% と自然さで Kokoro-82M (かな CER 4.4%〜8.8%) を大きく上回った。社内検証利用のため AGPL-3.0 を許容し、第三者提供時は gateway ソース公開または Kokoro (Apache-2.0) への差し替えで対応可能とした。</td>
      </tr>
      <tr>
        <td>開発・検証プロセス</td>
        <td>モック E2E → ローカル GPU → Colab → AWS の段階的置換</td>
        <td>全段階で同一の OpenAI 互換 HTTP 契約と <code>tools/e2e.py</code> の 5 合否条件を維持し、<code>agent</code> のソースコードを一切変更せずに環境変数のみでモック・RTX 3060・Colab T4・AWS 本番を切り替えた。</td>
      </tr>
    </tbody>
  </table>
</div>

<!-- ============================ SECTION 2 ============================ -->
<h1><span class="secno">2.</span>システム全体アーキテクチャとネットワーク構成</h1>

<h2><span class="secno">2.1</span>ネットワークトポロジと通信マトリクス</h2>
<p>
  図 1 に本番環境のシステム全体アーキテクチャおよびネットワーク経路を示す。AWS 東京リージョン (<code>ap-northeast-1a</code>) の単一 VPC (<code>10.40.0.0/16</code>) をパブリックサブネット (<code>10.40.0.0/24</code>) とプライベートサブネット (<code>10.40.1.0/24</code>) に分割し、全 EC2 インスタンスを ARM64 (AWS Graviton T4g) で統一した。パブリックサブネットのルートテーブルは <code>0.0.0.0/0</code> を Internet Gateway (IGW) へ向け、プライベートサブネットのルートテーブルは <code>0.0.0.0/0</code> を <code>pva-nat</code> のプライマリ ENI (<code>source_dest_check = false</code>) へ向ける。
</p>
<p>
  注目すべき経路は <code>bridge</code> から <code>relay</code> への接続である。<code>bridge</code> はプライベート IP 宛てに直接接続せず、公開エンドポイント <code>wss://&lt;CloudFront&gt;/bridge</code> を指定する。これによりパケットは <code>pva-voice → pva-nat → IGW (インターネット) → CloudFront エッジ → IGW → pva-relay</code> と一度インターネットへ抜けて回帰し、ネットワーク分離要件を厳密に満たす。一方、<code>pva-voice</code> 内部の <code>bridge</code>・<code>livekit-server</code>・<code>agent</code> の 3 コンテナは <code>network_mode: host</code> で同一ループバック空間 (<code>127.0.0.1</code>) を共有し、WebRTC 音声およびシグナリングを外部ネットワークへ露出させない。
</p>

<figure>
  <div class="fig-frame">
    {fig_system_architecture()}
  </div>
  <figcaption><b>図 1:</b> システム全体アーキテクチャおよび AWS VPC・CloudFront・Colab T4 間のネットワークトポロジ。破線矢印はプライベートサブネット内 <code>bridge</code> から NAT・インターネット・CloudFront・IGW を経由してパブリックサブネットの <code>relay</code> へ回帰する外向き待機 WSS 経路を示す。</figcaption>
</figure>

<p>
  全コンポーネント間の通信プロトコル、ポート、認証方式およびペイロード仕様を表 3 に整理する。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 3:</b> コンポーネント間通信マトリクス</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:16%;">送信元 → 宛先</th>
        <th style="width:18%;">プロトコル / ポート</th>
        <th style="width:24%;">認証・アクセス制御</th>
        <th style="width:42%;">ペイロードおよび用途</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td>Twilio → CloudFront</td>
        <td class="mono">HTTPS/WSS :443</td>
        <td><code>X-Twilio-Signature</code> (HMAC-SHA1)</td>
        <td><code>POST /twiml</code> (Form URL-encoded → TwiML XML)、<code>WS /twilio</code> (Media Streams JSON: 20 ms μ-law 8 kHz base64)。</td>
      </tr>
      <tr>
        <td>CloudFront → <code>pva-relay</code></td>
        <td class="mono">HTTP/WS :80</td>
        <td>SG: CloudFront Prefix List + <code>X-Origin-Secret</code> (48 文字)</td>
        <td>キャッシュ無効 (<code>Managed-CachingDisabled</code>)、<code>Authorization</code>・<code>X-Twilio-Signature</code>・<code>Sec-WebSocket-*</code>・全クエリを透過転送。</td>
      </tr>
      <tr>
        <td><code>bridge</code> → CloudFront</td>
        <td class="mono">WSS :443 (外向き)</td>
        <td><code>Authorization: Bearer &lt;BRIDGE_TOKEN&gt;</code></td>
        <td><code>WS /bridge</code>。常時 <code>POOL_SIZE=2</code> 本の待機接続を維持 (<code>heartbeat=20s</code>)。割当後は Twilio JSON を加工せず双方向送受信。</td>
      </tr>
      <tr>
        <td><code>bridge</code> ⇔ <code>livekit</code></td>
        <td class="mono">WS :7880 / WebRTC :7881,:7882</td>
        <td>LiveKit JWT (TTL 6 時間, <code>LIVEKIT_API_KEY/SECRET</code>)</td>
        <td>Twirp API による Room 作成/削除・Agent Dispatch、WebRTC 8 kHz mono int16 音声トラック、Reliable Data (<code>phone.clear</code>)。</td>
      </tr>
      <tr>
        <td><code>agent</code> ⇔ <code>livekit</code></td>
        <td class="mono">WS :7880 / WebRTC :7881,:7882</td>
        <td>LiveKit ワーカー登録認証 (<code>LIVEKIT_KEYS</code>)</td>
        <td>明示ディスパッチ (<code>AGENT_NAME=phone-agent</code>) のジョブ受信、上り/下り音声ストリーム、<code>lk.agent.state</code> 属性・<code>lk.transcription</code> 配信。</td>
      </tr>
      <tr>
        <td><code>agent</code> → <code>colab/gateway</code></td>
        <td class="mono">HTTPS :443 (via NAT + ngrok)</td>
        <td><code>Authorization: Bearer &lt;MODELS_API_KEY&gt;</code> (32 文字以上)</td>
        <td>OpenAI 互換 API: <code>/v1/audio/transcriptions</code> (WAV→JSON)、<code>/v1/chat/completions</code> (SSE)、<code>/v1/audio/speech</code> (JSON→24 kHz WAV)。</td>
      </tr>
      <tr>
        <td><code>gateway</code> → Ollama</td>
        <td class="mono">HTTP 127.0.0.1:11434</td>
        <td>ループバック限定</td>
        <td><code>POST /v1/chat/completions</code> のストリーミング中継および起動時モデルプル・ウォームアップ。</td>
      </tr>
      <tr>
        <td><code>web</code> ブラウザ ⇔ <code>livekit</code> (ローカル)</td>
        <td class="mono">HTTP :8000 / WS :7880 / UDP :7882</td>
        <td>短寿命 LiveKit JWT (TTL 10 分, <code>POST /api/token</code>)</td>
        <td>マイク音声のみの公開権限 (<code>can_publish_sources=["microphone"]</code>, <code>can_publish_data=False</code>) と <code>RoomAgentDispatch</code> 内包。</td>
      </tr>
    </tbody>
  </table>
</div>

<h2><span class="secno">2.2</span>多層防御・認証および秘密情報分離</h2>
<p>
  インターネットに公開される入口は CloudFront と ngrok の 2 点のみであり、それぞれ多層防御と最小権限の原則で保護している。第一に <code>pva-relay</code> のセキュリティグループは AWS マネージドプレフィックスリスト <code>com.amazonaws.global.cloudfront.origin-facing</code> からの TCP 80 番のみを許可し、直接アクセスをネットワーク層で遮断する。さらに CloudFront がカスタムヘッダー <code>X-Origin-Secret</code> (Terraform <code>random_password</code> 48 文字) を付与し、<code>relay</code> の ASGI ミドルウェアが定数時間比較で検証することで、他者の CloudFront ディストリビューション経由の不正侵入を防止する。
</p>
<p>
  第二に、SSM Parameter Store の階層を役割別に <code>/phone-voice-agent/shared/</code> (<code>BRIDGE_TOKEN</code>)、<code>/phone-voice-agent/relay/</code> (<code>ORIGIN_SECRET</code>, <code>RELAY_PUBLIC_URL</code>, <code>TWILIO_AUTH_TOKEN</code>)、<code>/phone-voice-agent/voice/</code> (<code>RELAY_BRIDGE_URL</code>, <code>LIVEKIT_API_KEY</code>, <code>LIVEKIT_API_SECRET</code>, <code>MODELS_API_KEY</code>, <code>MODELS_BASE_URL</code>) の 3 系統へ分離した。EC2 の IAM ロールは自役割と <code>shared</code> のパスしか読み取れないため、インターネットに面する <code>pva-relay</code> は <code>MODELS_API_KEY</code> や LiveKit 認証情報を取得できない。加えて、SSO 運用ロール <code>pva-operator</code> は権限境界ポリシー <code>pva-boundary</code> (<code>infra/iam/pva-boundary.json</code>) を付与した <code>pva-*</code> ロールしか作成できない設計とし、権限昇格を構造的に封じている。全秘密情報の唯一の原典はローカルの <code>~/.config/phone-voice-agent/secrets.env</code> (権限 <code>0600</code>、Git 管理外) であり、Terraform 変数へは一切渡さない (<code>ORIGIN_SECRET</code> のみ CloudFront 定義の一部としてプライベートリポジトリの state に含まれる)。
</p>

<!-- ============================ SECTION 3 ============================ -->
<h1><span class="secno">3.</span>コンポーネント内部設計と処理詳細</h1>

<h2><span class="secno">3.1</span>WebSocket 中継サーバー (<code>relay/</code>)</h2>
<p>
  <code>relay</code> (<code>relay/app/main.py</code>, <code>pool.py</code>, <code>twilio_signature.py</code>) は Twilio とプライベートサブネット内 <code>bridge</code> の双方から WebSocket 接続を受け付け、Twilio Media Streams の JSON ペイロードを音声解釈や再シリアライズなしに双方向透過中継するステートレス志向の FastAPI サービスである。内部構造を図 2 に示す。
</p>

<figure>
  <div class="fig-frame">
    {fig_relay_internals()}
  </div>
  <figcaption><b>図 2:</b> <code>relay</code> の内部構造および <code>BridgePool</code> によるペアリング・双方向透過中継データフロー。ASGI ミドルウェア層でオリジン検証を行ったのち、Twilio 側ハンドラと Bridge 側ハンドラが単一所有権の FIFO プールを介して 1 対 1 に束縛される。</figcaption>
</figure>

<h3>オリジン検証および Twilio 署名検証</h3>
<p>
  <code>OriginSecretMiddleware</code> は ASGI レベルで <code>scope["type"]</code> が <code>"http"</code> または <code>"websocket"</code> の全通信を捕捉する (監視用の <code>/healthz</code> のみ例外)。<code>x-origin-secret</code> ヘッダーを <code>hmac.compare_digest</code> で照合し、不一致時は HTTP 403 または WebSocket クローズコード 1008 で即座に拒否する。Twilio からの <code>POST /twiml</code> および <code>WS /twilio</code> については、<code>TWILIO_AUTH_TOKEN</code> が設定されている場合に <code>twilio_signature.py</code> が式 (1) に従う署名検証を実施する。
</p>

<div class="eq-row">
  <div class="eq-body">
    <i>S</i><sub>expected</sub> = Base64( HMAC-SHA1( <i>K</i><sub>auth</sub>, &nbsp; <i>U</i><sub>pub</sub> &#x2225; &#x2225;<sub>(<i>k</i>,<i>v</i>) &isin; sort(<i>P</i>)</sub> (<i>k</i> &#x2225; <i>v</i>) ) )
  </div>
  <div class="eq-num">(1)</div>
</div>

<p>
  ここで <i>K</i><sub>auth</sub> は <code>TWILIO_AUTH_TOKEN</code>、<i>P</i> は <code>POST /twiml</code> のフォームパラメータ一覧 (WebSocket 接続時は空集合)、<i>U</i><sub>pub</sub> は <code>_public_url()</code> が <code>RELAY_PUBLIC_URL</code> とリクエストのパス・クエリから再構成した外部公開 URL (<code>https://</code> または <code>wss://</code>) である。CloudFront 背後ではオリジン着信時のスキームが HTTP へ変換されるため、<code>RELAY_PUBLIC_URL</code> による正規 URL 再構成が署名一致の必須条件となる。
</p>

<h3>待機プール <code>BridgePool</code> と単一読み手・相互束縛モデル</h3>
<p>
  <code>BridgePool</code> (<code>relay/app/pool.py</code>) は待機中ブリッジの FIFO キュー <code>_idle: deque[IdleBridge]</code> と、待機不足時に到着した通話の待機キュー <code>_waiters: deque[Future[IdleBridge]]</code> を単独で所有する。各 <code>IdleBridge</code> は WebSocket オブジェクト <code>ws</code> と、ペアとなる Twilio 側 WebSocket を受け取る <code>peer: asyncio.Future[WebSocket]</code> を保持する。
</p>
<ul>
  <li><b>Bridge 側ハンドラ (<code>WS /bridge</code>):</b> <code>Authorization: Bearer &lt;BRIDGE_TOKEN&gt;</code> を定数時間比較で検証後に接続を受理し、<code>IdleBridge(ws)</code> を <code>pool.add()</code> へ登録する。待機者 (<code>_waiters</code>) が存在すれば即座に <code>waiter.set_result(bridge)</code> で引き渡し、不在であれば <code>_idle</code> 末尾へ積む。以後 <code>ws.iter_text()</code> を単一読み手として監視し、割当完了前 (<code>not bridge.peer.done()</code>) にメッセージが届いた場合はプロトコル違反として警告し切断する。割当後は受信テキストを <code>bridge.peer.result().send_text(text)</code> へ無加工転送する。</li>
  <li><b>Twilio 側ハンドラ (<code>WS /twilio</code>):</b> 接続受理後、<code>event == "start"</code> が到着するまで最大 <code>MAX_MESSAGES_BEFORE_START = 8</code> 件のメッセージをローカル配列 <code>pending</code> に蓄積する。これにより、<code>start</code> 前に切断された異常接続で待機ブリッジを消費しない。<code>start</code> 到達時に <code>pool.acquire(RELAY_ACQUIRE_TIMEOUT_S=5.0)</code> を呼び出し、確保できなければ通話を終了する。確保成功時は <code>bridge.peer.set_result(ws)</code> で対向を束縛し、蓄積済みの <code>pending</code> (<code>connected</code>, <code>start</code>) を順序どおり <code>bridge.ws</code> へ掃き出したのち、以降の全フレームを透過転送する。</li>
  <li><b>終了保証:</b> 双方ハンドラの <code>finally</code> 節で <code>pool.discard(bridge)</code> と対向ソケットのクローズ (<code>_close_quietly</code>) を実行するため、どちらの端点が先に切断しても 1 接続 = 1 通話のライフサイクルが確実に完結する。</li>
</ul>

<h2><span class="secno">3.2</span>音声プロトコル変換ブリッジ (<code>voice-infra/bridge/</code>)</h2>
<p>
  <code>bridge</code> はプライベートサブネット内から <code>relay</code> へ外向き待機接続を張り、Twilio Media Streams (8 kHz μ-law JSON) と LiveKit WebRTC (16-bit リニア PCM 音声トラック + Reliable Data) の相互変換・状態管理・実時間送出ペーシングを担う。図 3 に <code>bridge</code> 内部の上り／下りオーディオ処理パイプラインと <code>CallSession</code> 状態機械を示す。
</p>

<figure>
  <div class="fig-frame">
    {fig_bridge_pipeline()}
  </div>
  <figcaption><b>図 3:</b> <code>bridge</code> 内部の音声処理パイプライン (上り／下りデータフロー) および <code>CallSession</code> 状態遷移。下り経路では <code>Outbound.run</code> が仮想再生ヘッド <code>_playhead</code> により先行送出を最大 60 ms に制限し、<code>phone.clear</code> 受信時は世代カウンタ <code>_generation</code> の更新により旧フレーム送出を排他的に抑止する。</figcaption>
</figure>

<h3>待機接続管理と境界パース (<code>pool.py</code>, <code>events.py</code>)</h3>
<p>
  <code>run_pool()</code> は <code>POOL_SIZE</code> (既定 2) 個の <code>_keep_one_idle()</code> コルーチンを並列稼働させ、共有の <code>aiohttp.ClientSession</code> で <code>RELAY_BRIDGE_URL</code> へ <code>heartbeat=20</code> 秒指定の WebSocket 接続を確立する。接続失敗時は 0.5 秒から上限 <code>MAX_BACKOFF_S = 10.0</code> 秒までの指数バックオフで再試行する。接続確立後、最初のテキストフレーム (<code>relay</code> からの <code>connected</code> または <code>start</code>) を受信した瞬間に通話処理 <code>_serve_call(ws, first.data, ...)</code> を独立タスクとして切り離し、ループ先頭へ戻って即座に補充用の新規待機接続を張る。受信 JSON は <code>events.parse_event()</code> がシステム境界で検証し、不変データクラスのタグ付き共用体 <code>Connected | Start | Media | Mark | Dtmf | Stop</code> へ変換する。<code>Start</code> イベントでは <code>{"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1}</code> の厳密一致を要求し、<code>Media</code> では <code>base64.b64decode(..., validate=True)</code> で不正ペイロードを弾く。
</p>

<h3>G.711 μ-law LUT コーデック (<code>ulaw.py</code>)</h3>
<p>
  Python 3.13 での標準ライブラリ <code>audioop</code> 削除に備え、<code>ulaw.py</code> は NumPy による純関数実装として ITU-T G.711 μ-law の復号・符号化ルックアップテーブル (LUT) をモジュール読込時に一度だけ構築する。復号テーブル <code>_DECODE</code> (256 要素 <code>int16</code>) および符号化テーブル <code>_ENCODE</code> (65,536 要素 <code>uint8</code>、入力 <code>int16</code> を <code>uint16</code> ビット列として直接索引) は、バイアス <i>B</i> = <code>0x84</code> (132)、クリップ上限 <i>C</i> = 8159、8 区間の折れ線量子化テーブルを用いて式 (2) の写像を <i>O</i>(1) 配列参照で実行し、全 65,536 標本値について CPython 3.12 <code>audioop.lin2ulaw</code> / <code>ulaw2lin</code> とビット完全一致することを単体テストで検証済みである。
</p>

<div class="eq-row">
  <div class="eq-body">
    <i>x</i><sub>dec</sub>(<i>u</i>) = (&minus;1)<sup><i>s</i></sup> &middot; ( ((<i>m</i> &ll; 3) + <i>B</i>) &ll; <i>e</i> &minus; <i>B</i> ), &nbsp;&nbsp;
    <i>u&#x0303;</i> = &#x007E;<i>u</i>, &nbsp; <i>s</i> = (<i>u&#x0303;</i> &amp; <code>0x80</code>) &gt; 0, &nbsp; <i>e</i> = (<i>u&#x0303;</i> &amp; <code>0x70</code>) &gg; 4, &nbsp; <i>m</i> = <i>u&#x0303;</i> &amp; <code>0x0F</code>
  </div>
  <div class="eq-num">(2)</div>
</div>

<h3>通話状態機械と LiveKit レッグ確立順序 (<code>call.py</code>, <code>livekit_leg.py</code>)</h3>
<p>
  <code>CallSession</code> は <code>AWAITING_START → JOINING → ACTIVE → ENDED</code> の 4 状態を持つ。<code>Start</code> 受信時に <code>JOINING</code> へ遷移し、<code>Outbound</code> ペーサータスクと <code>_join_agent()</code> タスクを起動する。<code>JOINING</code> 状態中に到着した上り <code>Media</code> フレームはエージェント未参加のため破棄し、<code>dropped_frames</code> に計数する。
</p>
<p>
  <code>livekit_leg.join()</code> は、エージェントの初回挨拶が発信者購読前に流れ始めて欠落する競合を防ぐため、以下の厳格な順序で LiveKit API を操作する: (1) <code>create_room(name="call-&lt;CallSid&gt;", empty_timeout=30)</code> で通話専用ルームを作成、(2) <code>caller-&lt;CallSid&gt;</code> 用の 6 時間有効 JWT を発行し <code>room.connect()</code>、(3) <code>rtc.AudioSource(8000, 1)</code> を <code>SOURCE_MICROPHONE</code> トラックとして公開完了、(4) <b>トラック公開完了後に</b> <code>agent_dispatch.create_dispatch(agent_name="phone-agent", room=name, metadata=...)</code> を呼び出す。<code>LiveKitLeg</code> は <code>PARTICIPANT_KIND_AGENT</code> の音声トラック購読時に <code>rtc.AudioStream(track, sample_rate=8000, num_channels=1)</code> を開いてリサンプリング済み 8 kHz int16 フレームを <code>CallSession.agent_audio()</code> へ供給し、<code>data_received</code> でエージェント発の <code>topic == "phone.clear"</code> を検知すると <code>CallSession.clear()</code> を呼び出す。<code>Stop</code> 受信・WS 切断・エージェント退出のいずれかで <code>_ended</code> イベントが発火し、全タスクのキャンセル、ルーム切断、<code>delete_room</code> による即座のルーム破棄を実行する。
</p>

<h3>実時間送出ペーシングと世代カウンタによる割り込み制御 (<code>outbound.py</code>)</h3>
<p>
  LiveKit の <code>AudioStream</code> が供給するフレーム長は不定であるため、<code>Rechunker</code> が端数を <code>_rest</code> 配列に繰り越しながら厳密な <code>FRAME_SAMPLES = 160</code> サンプル (8 kHz で 20 ms) 単位へ再分割し、<code>ulaw_encode</code> 後に <code>_frames: deque[bytes]</code> へ投入する。Twilio は受信した音声フレームを即座に再生し余剰分を電話側へバッファリングするため、合成音声をバースト送出すると割り込み (barge-in) 時に電話側バッファ内の旧音声が消去されず遅れて鳴り続ける問題が生じる。そこで <code>Outbound.run()</code> は仮想再生ヘッド <i>t</i><sub>playhead</sub> と先行許容上限 <i>L</i> = <code>OUTBOUND_LEAD_MS</code> (既定 60 ms = 3 フレーム分) を用い、各フレーム送出前の待機時間 <i>t</i><sub>delay</sub> を式 (3) で制御する。
</p>

<div class="eq-row">
  <div class="eq-body">
    <i>t</i><sub>head</sub> = max(<i>t</i><sub>playhead</sub>, <i>t</i><sub>now</sub>), &nbsp;&nbsp;
    <i>t</i><sub>delay</sub> = max(0, &nbsp; <i>t</i><sub>head</sub> &minus; <i>L</i> &minus; <i>t</i><sub>now</sub>), &nbsp;&nbsp;
    <i>t</i><sub>playhead</sub> &larr; <i>t</i><sub>head</sub> + 0.020 s
  </div>
  <div class="eq-num">(3)</div>
</div>

<p>
  割り込み発生時に <code>Outbound.clear()</code> が呼ばれると、<code>_frames.clear()</code>・<code>_rechunker.reset()</code>・<code>_playhead = None</code>・単調増加カウンタ <code>_generation += 1</code>・<code>_clear_pending = True</code> を原子的に更新してイベントループを起こす。<code>run()</code> 側で <code>asyncio.sleep(delay)</code> から復帰した際に <code>generation != self._generation</code> を検出すると旧世代フレームの送出を破棄し、最優先で <code>{"event":"clear","streamSid":"..."}</code> を送出する。なおエージェント無音時も <code>AudioStream</code> は無音フレームを供給し続けるため、<code>bridge</code> は実測で中央値 20.0 ms (最大 20.5 ms) の一定間隔でフレームを送出し続ける。
</p>

<h2><span class="secno">3.3</span>カスケード型音声エージェント (<code>voice-infra/agent/</code>) と LiveKit</h2>
<p>
  <code>livekit-server v1.13.11</code> は単一ノード (Redis 非使用、<code>voice-infra/livekit.yaml</code>) で稼働し、ポート 7880 (WS/Twirp)・7881 (ICE TCP)・7882 (ICE UDP)、<code>use_external_ip: false</code>、<code>empty_timeout: 30s</code>、<code>departure_timeout: 10s</code> を設定している。<code>agent</code> は <code>livekit-agents 1.9</code> の <code>AgentServer(num_idle_processes=1)</code> として起動し、<code>setup_fnc = prewarm</code> によりワーカー待機プロセスの起動時に <code>silero.VAD.load()</code> を事前ロードする。推論モデルファイルは Docker ビルド時に <code>livekit.agents download-files</code> でイメージ内 (<code>HF_HOME=/srv/hf</code>) へ焼き込み、実行時は <code>HF_HUB_OFFLINE=1</code> で外部ネットワークアクセスを遮断する。また <code>livekit-agents</code> が LiveKit サーバーへの登録完了まで <code>http://127.0.0.1:8081/</code> で HTTP 503 を返す仕様を利用し、<code>Dockerfile</code> に 2 秒間隔の <code>HEALTHCHECK</code> を定義して <code>docker compose up --wait</code> が登録完了前に通話検証へ進む競合を防いでいる。
</p>
<p>
  <code>entrypoint(ctx)</code> がディスパッチを受けると、<code>build_session()</code> が OpenAI 互換プラグイン群 (<code>openai.STT(language="ja")</code>・<code>openai.LLM</code>・<code>openai.TTS(response_format="wav")</code>)、事前ロード済み <code>silero.VAD</code>、および <code>TurnHandlingOptions</code> (<code>interruption={"mode": "vad"}</code>、<code>turn_detection=MultilingualModel()</code>) を組み立てる (<code>aec_warmup_duration=None</code>)。接続開始後、固定の日本語挨拶を <code>session.say(GREETING)</code> で再生する。
</p>
<div class="remark">
  <b>割り込み (Barge-in) 判定の設計変更根拠 (<code>signal_barge_in</code>):</b> 当初設計では <code>bridge</code> 側で参加者の <code>lk.agent.state</code> が <code>speaking</code> から離れた際に <code>clear</code> を送る計画であった。しかし <code>livekit-agents 1.9</code> は発話が自然に終了した際も <code>speaking → listening</code> へ遷移するため、毎回の発話末尾が <code>clear</code> で途切れる不具合が発生した。割り込みか自然終了かを正確に判別できるのは双方の状態を知る <code>agent</code> のみであるため、<code>agent/session.py</code> の <code>signal_barge_in()</code> において <code>ev.old_state == "speaking" and session.user_state == "speaking"</code> の条件が成立した瞬間のみ <code>room.local_participant.publish_data(b"clear", reliable=True, topic="phone.clear")</code> を発行する方式へ改めた。
</div>

<h2><span class="secno">3.4</span>モデルゲートウェイ (<code>colab/gateway/</code>) と GPU 推論</h2>
<p>
  <code>colab/gateway</code> は Google Colab (NVIDIA T4, 16 GB VRAM) およびローカル検証用 GPU コンテナ (RTX 3060, 12 GB VRAM) の双方で同一コード (<code>start.py</code>, <code>gateway/app.py</code>, <code>gateway/engines.py</code>) が動作する単一プロセス OpenAI 互換ゲートウェイである。<code>agent</code> とゲートウェイ間のカスケード連携および内部構成を図 4 に示す。
</p>

<figure>
  <div class="fig-frame">
    {fig_agent_gateway()}
  </div>
  <figcaption><b>図 4:</b> <code>agent</code> のカスケード音声処理パイプラインと <code>colab/gateway</code> 内部の GPU 推論アーキテクチャ。STT と TTS はインプロセスでモデル別 <code>asyncio.Lock</code> とワーカースレッドにより直列化し、LLM は同一マシン内の Ollama へ SSE ストリーミング中継する。</figcaption>
</figure>

<ul>
  <li><b>HTTP 契約と並列制御 (<code>gateway/app.py</code>):</b> <code>/healthz</code> を除く全エンドポイントで <code>Authorization: Bearer &lt;MODELS_API_KEY&gt;</code> を定数時間照合し、応答へ <code>x-request-id</code> を付与する。モデル契約は <code>SpeechToText</code> と <code>TextToSpeech</code> の 2 つの <code>Protocol</code> 型で抽象化しており、未知モデル名は 404 (<code>model_not_found</code>)、不正音声スタイルや非対応フォーマットは 400 を返す。STT と TTS の同期推論は <code>on_gpu(lock, fn, *args)</code> によりモデル別 <code>asyncio.Lock</code> で排他しつつ <code>asyncio.to_thread()</code> へ逃がし、FastAPI イベントループと並行 SSE 中継を阻害しない。</li>
  <li><b>LLM ストリーミング中継とインメモリ計測ログ:</b> <code>POST /v1/chat/completions</code> は受信 JSON をローカルの Ollama (<code>http://127.0.0.1:11434</code>) へ <code>httpx.AsyncClient</code> でそのままストリーム転送し、SSE の各行を即座に返却しつつ <code>content_delta()</code> で初回トークン到達時間 (<code>first_token_s</code>) を記録する。全リクエストは直近 500 件の循環バッファ <code>RequestLog</code> にメモリ上でのみ保持し (<code>GET /requests</code> で NDJSON 返却)、発話内容や応答テキストをディスクへ一切永続化しない。</li>
  <li><b>推論エンジンと起動ウォームアップ (<code>engines.py</code>, <code>start.py</code>):</b>
    (a) <b>STT:</b> <code>faster-whisper</code> (CTranslate2, <code>float16</code>, <code>beam_size=5</code>) に <code>dropbox-dash/faster-whisper-large-v3-turbo</code> をロード。<code>agent</code> 側で VAD 分割済みの単一発話が渡るため <code>vad_filter=False</code>・<code>condition_on_previous_text=False</code>・<code>without_timestamps=True</code> とする。
    (b) <b>LLM:</b> SHA-256 検証済みの Ollama <code>0.40.17</code> を <code>OLLAMA_KEEP_ALIVE=-1</code>・<code>OLLAMA_NUM_PARALLEL=1</code>・<code>OLLAMA_CONTEXT_LENGTH=4096</code> (T4 と 3060 間での VRAM 自動文脈長変動を防止) で起動し、<code>gemma3:4b</code> (Q4_K_M) を常駐させる。さらに <code>warm_up_llm()</code> が徐々に長くなる 4 往復の日本語会話を推論して各プロンプト長に対する CUDA カーネルの JIT コンパイルを起動前に完了させ、<code>CUDA_CACHE_PATH</code> (約 65 MB) をキャッシュディレクトリへ保存する。これにより初回通話での 12.95 秒停滞を解消し、キャッシュあり環境ではウォームアップ 1 回目が 13.06 秒から 0.33 秒へ、全体起動時間が 46 秒から 16.8 秒へ短縮された (RTX 3060 実測)。
    (c) <b>TTS:</b> <code>Style-Bert-VITS2 JP-Extra</code> (<code>litagin/sbv2_koharune_ami</code>, 話者 <code>koharune-ami</code>, スタイル <code>Neutral</code>) と日本語 BERT (<code>ku-nlp/deberta-v2-large-japanese-char-wwm</code>) をロードする。<code>transformers 5</code> が DeBERTa を fp16 で読み込む不整合に対して明示的に <code>.float()</code> で fp32 変換を行い、合成出力を <code>soxr.resample</code> で <code>TTS_SAMPLE_RATE = 24000</code> Hz へ変換して 16-bit mono WAV で返却する。全 Hugging Face リポジトリは <code>REVISIONS</code> 辞書でコミット SHA を固定し、<code>safetensors</code>・CTranslate2・GGUF のみ取得して pickle 形式 (<code>pytorch_model.bin</code>) を排除している。</li>
</ul>

<h2><span class="secno">3.5</span>ブラウザ通話フロントエンド (<code>web/</code>)</h2>
<p>
  電話回線を介さずにエージェントと直接対話・動作確認するため、Material Design 3 準拠のブラウザ通話フロントエンド (<code>web/</code>) を実装した。バックエンドの <code>web/app/main.py</code> (FastAPI) は静的ファイル配信と <code>POST /api/token</code> を提供し、通話ごとに一意なルーム名 <code>web-&lt;12hex&gt;</code>、参加者 ID <code>browser-&lt;12hex&gt;</code>、有効期限 10 分、公開ソースをマイクのみに制限した権限 (<code>can_publish_sources=["microphone"]</code>, <code>can_publish_data=False</code>)、および <code>RoomAgentDispatch(agent_name="phone-agent")</code> を埋め込んだ JWT を発行する。API シークレットはブラウザへ一切渡らない。全レスポンスには <code>require-trusted-types-for 'script'</code> を含む厳格な CSP、<code>Permissions-Policy: camera=(), geolocation=(), microphone=(self)</code>、<code>X-Frame-Options: DENY</code>、および API 経路の <code>Cache-Control: no-store</code> を付与する。
</p>
<p>
  フロントエンドは純粋関数型の状態機械 <code>web/static/call.js</code> (<code>reduce(state, event) → state</code>) と副作用・描画シェル <code>web/static/app.js</code> に分離した。状態は <code>idle → connecting(room | agent) → in-call(initializing | idle | listening | thinking | speaking) → ended | error</code> の 5 フェーズを取り、エージェント参加タイムアウト <code>AGENT_JOIN_TIMEOUT_MS = 15,000 ms</code> やマイク拒否・ネットワーク切断を日本語エラー画面へ写像する。会話書き起こしは <code>lk.transcription</code> テキストストリームを <code>lk.segment_id</code> 単位で upsert 描画し、音声再生時は <code>createAudioAnalyser</code> でエージェント音量に連動したオーブ表示を行う (<code>prefers-reduced-motion</code> 対応)。
</p>
<div class="remark">
  <b>本番 LiveKit へのブラウザ直接接続が不成立となった技術的原因:</b> ローカル Docker 環境では <code>livekit</code> に <code>NODE_IP=127.0.0.1</code> と <code>LIVEKIT_RTC_ADVERTISE_INTERNAL_IP=true</code> を設定してホストブラウザと WebRTC 接続している。本番 AWS の <code>pva-voice</code> に対しても SSM ポート転送で 7880 (シグナリング) と 7881 (ICE over TCP) をローカルへ転送する検証を実施したが、Chromium は <code>127.0.0.1:7881</code> の TCP 候補へ 1 本も接続を試みず UDP 候補のみを探索して失敗した (本番サーバー上の TCP 接続着信 0 件)。SSM は UDP を転送できないため、本番 LiveKit へブラウザを収容するにはパブリックサブネットへの TURN サーバー追加が必要である。
</div>

<!-- ============================ SECTION 4 ============================ -->
<h1><span class="secno">4.</span>主要処理シーケンスとデータフロー</h1>

<h2><span class="secno">4.1</span>着信確立〜初回挨拶送出シーケンス</h2>
<p>
  PSTN からの着信発生から、<code>relay</code> での待機ブリッジ割当、LiveKit ルーム作成とエージェント明示ディスパッチを経て、発信者へ初回挨拶音声が到達するまでの一連のシーケンスを図 5 に示す。
</p>

<figure>
  <div class="fig-frame">
    {fig_seq_call_setup()}
  </div>
  <figcaption><b>図 5:</b> 着信確立から初回挨拶音声送出までのシーケンス図。事前確立済みの待機 WebSocket を即座に割り当てることで通話開始時の TLS ハンドシェイクを回避し、<code>bridge</code> が音声トラックを公開完了した後に <code>create_dispatch</code> を実行することで挨拶冒頭の欠落を防止する。</figcaption>
</figure>

<p>
  本シーケンスにおけるデータおよび制御の重要点は 3 点ある。第一に、ステップ 2〜3 で <code>relay</code> が <code>event: "start"</code> 到着まで <code>connected</code> を含む先頭フレームを <code>pending</code> 配列へ緩衝し、<code>BridgePool.acquire()</code> 完了直後に一括送出することで、<code>bridge</code> 側は通常の Twilio 接続と同一のイベント列を受け取る。第二に、ステップ 3' において <code>bridge</code> は先頭フレーム受信と同時に通話タスクを分離し待機接続を 1 本補充するため、同時発呼への耐性を保つ。第三に、ステップ 5〜6 で <code>bridge</code> が <code>caller-&lt;CallSid&gt;</code> としてルーム接続と <code>AudioSource(8000, 1)</code> 公開を終えてからエージェントをディスパッチすることにより、ステップ 8〜10 の挨拶 TTS が未購読状態で破棄されるレースコンディションを排除している。
</p>

<h2><span class="secno">4.2</span>発話応答カスケード・割り込み制御・終話シーケンス</h2>
<p>
  通話確立後の通常ターンにおける音声データ形式の変換連鎖、エージェント発話中への割り込み (barge-in) 発生時の <code>clear</code> 伝播、および終話時のクリーンアップ処理を図 6 に示す。
</p>

<figure>
  <div class="fig-frame">
    {fig_seq_turn_bargein()}
  </div>
  <figcaption><b>図 6:</b> 発話応答カスケード (フェーズ A)、割り込み制御 (フェーズ B)、および終話クリーンアップ (フェーズ C) のシーケンス図。音声フォーマットは上りで μ-law 8 kHz → int16 8 kHz → WAV、下りで 24 kHz WAV → 8 kHz int16 → 160 サンプル再分割 → μ-law 8 kHz へと段階変換される。</figcaption>
</figure>

<p>
  通常ターン (フェーズ A) において、発信者音声は Twilio から 20 ms ごとに 160 バイトの μ-law (Base64 化 JSON) で届き、<code>relay</code> を透過したのち <code>bridge</code> が 8 kHz 16-bit PCM へ復号して LiveKit へ投入する。<code>agent</code> 内の Silero VAD が発話終了後の無音 (既定 0.55 秒) を検出すると、区間音声を WAV として <code>gateway</code> の <code>/v1/audio/transcriptions</code> へ送信し、書き起こし文字列を得る。次に <code>MultilingualModel</code> が日本語文脈から発話完了 (EOU) を判定し、確定した会話履歴を <code>/v1/chat/completions</code> (SSE) へ渡す。<code>agent</code> はストリーム返却されるトークンを句点・疑問符で文単位に区切って順次 <code>/v1/audio/speech</code> へ送り、得られた 24 kHz WAV を LiveKit 経由で配信する。<code>bridge</code> は <code>AudioStream</code> で 8 kHz int16 へダウンサンプリング受領し、<code>Rechunker</code> と <code>Outbound</code> ペーサーで 20 ms 間隔の μ-law フレームとして返送する。
</p>
<p>
  割り込み (フェーズ B) では、エージェント再生中に発信者が発話を開始して <code>min_interruption_duration</code> (0.5 秒) を超えると、<code>agent</code> の状態が <code>speaking</code> から遷移すると同時に <code>user_state == "speaking"</code> が真となる。<code>signal_barge_in()</code> が Reliable Data パケット <code>phone.clear</code> を送信し、<code>bridge</code> の <code>Outbound.clear()</code> が未送出フレーム破棄と <code>_generation</code> インクリメントを行って即座に Twilio <code>clear</code> を送出する。終話 (フェーズ C) では Twilio <code>stop</code> または WebSocket 切断を契機に <code>LiveKitLeg.close()</code> が <code>delete_room</code> を実行し、<code>relay</code> が対向ソケットを閉じることで全リソースが解放される。
</p>

<!-- ============================ SECTION 5 ============================ -->
<h1><span class="secno">5.</span>インフラ自動化・デプロイおよび Colab 運用基盤</h1>

<h2><span class="secno">5.1</span>Colab ヘッドレスライフサイクル管理 (<code>colab/ops/</code>)</h2>
<p>
  Google Colab の T4 GPU ランタイムをブラウザ操作なしで安全に起動・維持・停止するため、公式 CLI (<code>google-colab-cli 0.8.0</code>) を用いた自動運用ツール <code>colab/ops/ops.py</code>、純粋状態導出モジュール <code>lifecycle.py</code>、および VM 側常駐スクリプト <code>remote_serve.py</code> を実装した。コマンドは <code>up</code>・<code>down</code>・<code>status</code>・<code>e2e</code>・<code>check-log</code> の 5 種であり、<code>up</code> と <code>down</code> は何度再実行しても同一状態へ収束する冪等設計である。
</p>
<p>
  ランタイム状態の真実源はローカルの一時ファイルではなく、(1) <code>colab sessions</code> の一覧有無 (<code>listed</code>)、(2) 公開 URL <code>/healthz</code> の応答結果 (<code>healthy</code>)、および (3) ローカルの <code>fcntl.flock</code> 排他ロックを保持する <code>holder</code> プロセスのフェーズ (<code>holder</code>) の 3 信号から純粋関数 <code>derive_state()</code> で一意に決定する (表 4)。特に <code>holder</code> 異常終了後に VM だけが取り残された状態を <code>stranded</code> として分離し、<code>up</code> が自動的に <code>colab stop</code> で回収してから新規作成するよう設計した。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 4:</b> <code>lifecycle.derive_state(listed, healthy, holder)</code> 状態導出真理値表</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:18%;"><code>holder</code> フェーズ</th>
        <th style="width:14%;"><code>listed</code> (VM)</th>
        <th style="width:16%;"><code>healthy</code> (/healthz)</th>
        <th style="width:16%;">導出状態</th>
        <th style="width:36%;">意味および <code>ops.py up</code> の振る舞い</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td class="mono">None</td>
        <td class="mono">False</td>
        <td class="mono">—</td>
        <td class="mono">absent</td>
        <td>VM 不在。新規 <code>holder</code> デーモンを起動する。</td>
      </tr>
      <tr>
        <td class="mono">None</td>
        <td class="mono">True</td>
        <td class="mono">True</td>
        <td class="mono">serving</td>
        <td>外部または継続稼働中の正常 VM。URL を出力して即時終了 (0.86 秒)。</td>
      </tr>
      <tr>
        <td class="mono">None</td>
        <td class="mono">True</td>
        <td class="mono">False</td>
        <td class="mono">stranded</td>
        <td>孤立 VM (holder 墜落後など)。<code>colab stop</code> 後に再作成する。</td>
      </tr>
      <tr>
        <td class="mono">CREATING</td>
        <td class="mono">False / True</td>
        <td class="mono">—</td>
        <td class="mono">creating / provisioning</td>
        <td><code>colab new</code>・コード/秘密アップロード中。完了を待機する。</td>
      </tr>
      <tr>
        <td class="mono">HOLDING</td>
        <td class="mono">True</td>
        <td class="mono">False / True</td>
        <td class="mono">provisioning / serving</td>
        <td><code>remote_serve.py</code> による依存導入・モデル読込中、または配信中。</td>
      </tr>
      <tr>
        <td class="mono">HOLDING / STOPPING</td>
        <td class="mono">False / —</td>
        <td class="mono">—</td>
        <td class="mono">stopping</td>
        <td>VM 消滅済みまたは停止処理中。終了を待機する。</td>
      </tr>
    </tbody>
  </table>
</div>

<figure>
  <div class="fig-frame">
    {fig_colab_lifecycle()}
  </div>
  <figcaption><b>図 7:</b> Colab ランタイムの 6 状態遷移モデルとローカル <code>holder</code>／VM 側 <code>remote_serve.py</code>・独立 <code>REAPER</code> による二重 TTL 自律終了アーキテクチャ。</figcaption>
</figure>

<p>
  Colab の課金暴走および秘密漏洩を防ぐため、以下の 4 つの安全機構を組み込んだ (図 7):
</p>
<ol>
  <li><b>二重 TTL 自律回収:</b> <code>remote_serve.py</code> は <code>up</code> 実行時刻から TTL (既定 120 分) で <code>hold()</code> を抜け、<code>ngrok.disconnect()</code>・プロセスグループ強制終了の後に <code>google.colab.runtime.unassign()</code> を呼ぶ。さらにカーネル固着に備え、開始時に <code>start_new_session=True</code> で分離起動した独立プロセス <code>REAPER</code> が <code>deadline + 15s</code> に <code>http://$TBE_RUNTIME_ADDR/unassign</code> へ直接 POST する。実際にローカル側プロセスを <code>SIGKILL</code> しても期限の 25 秒後に VM が消滅することを実証した。</li>
  <li><b>旧 VM の ngrok 残留応答の識別:</b> <code>colab stop</code> 後も旧 VM が 1〜2 分間 ngrok ドメインに応答し続ける現象が発生したため、<code>remote_serve.py</code> が ngrok の <code>response_header_add</code> で全応答へ <code>X-Colab-Endpoint: &lt;endpoint&gt;</code> を付与し、<code>ops.py</code> は現在のセッションの <code>endpoint</code> と一致する <code>/healthz</code> 応答のみを健康と判定する。</li>
  <li><b>親プロセス連動終了と秘密非残留:</b> <code>colab exec</code> 子プロセスへ Linux <code>prctl(PR_SET_PDEATHSIG, SIGKILL)</code> を設定し孤児化を防ぐ。秘密値はコマンド引数や実行コードへ埋め込まず、権限 <code>0600</code> の一時ファイルを <code>colab upload</code> して <code>remote_serve.py</code> が読み込み直後に <code>unlink()</code> する。出力も自動マスクし、毎回 <code>ops.py check-log</code> で <code>colab log</code> と <code>holder.log</code> に秘密値が 0 件であることを自動検査する。</li>
  <li><b>一気通貫 E2E ランナー:</b> <code>ops.py e2e</code> は <code>up → compose up --wait → tools/e2e.py --calls 5 → check-log → compose down → down</code> を一括実行し、例外や <code>Ctrl-C</code> 発生時も <code>finally</code> 節でシグナルを無視して確実に <code>down</code> まで完了させたうえ、消費 CU とフェーズ別所要時間を報告する。</li>
</ol>

<h2><span class="secno">5.2</span>AWS Terraform 構成と冪等デプロイ (<code>infra/</code>)</h2>
<p>
  AWS 環境は版固定した公式コンテナ (<code>hashicorp/terraform:1.17.2</code>, AWS provider <code>6.73.0</code>, random <code>3.9.1</code>) により <code>infra/terraform/</code> で全 42 リソース (VPC・ネットワーク 18、IAM 8、EC2 6、CloudFront 2、S3 4、SSM 3、<code>random_password</code> 1) を宣言的に管理する。Terraform state (<code>infra/terraform/terraform.tfstate</code>) はローカルバックエンドとしてプライベート Git リポジトリで管理し、<code>infra/ops/stack.sh</code> が <code>apply</code> 前後の <code>git pull --rebase --autostash</code> と自動 commit/push を行う。
</p>
<ul>
  <li><b>Elastic IP 非使用でのオリジン自動追従:</b> 変数 <code>var.power</code> (<code>"on"</code> / <code>"off"</code>) が 3 台の <code>aws_ec2_instance_state</code> を制御する。パブリック IP はインスタンスの <code>associate_public_ip_address</code> ではなくサブネットの <code>map_public_ip_on_launch = true</code> で付与する (AWS provider 6.73.0 は停止中インスタンスの同属性を <code>false</code> と読み ForceNew 再作成を引き起こすため)。起動時 (<code>power = "on"</code>) は <code>aws_ec2_instance_state</code> に依存する <code>data.aws_instance.relay[0].public_dns</code> が apply 時に最新 DNS 名を読み取り、1 回の apply で CloudFront オリジンを書き換える。停止時 (<code>power = "off"</code>) はオリジンを自アカウントの非公開 S3 バケット (<code>pva-artifacts-&lt;acct&gt;.s3.ap-northeast-1.amazonaws.com</code>) へ切り替えて 403 を返させ、解放後の旧 IP を取得した第三者へ <code>X-Origin-Secret</code> が送出されるリスクを遮断する。</li>
  <li><b>初回ブートと SSM 冪等デプロイ:</b> <code>bootstrap.sh</code> (user_data) は NAT 起動待ちリトライ付きで版固定の Docker (<code>25.0.18</code>)・Compose (<code>v5.7.1</code>)・buildx (<code>v0.38.2</code>、Compose v5 の要件 <code>&ge; 0.17.0</code> を満たすため必須) を SHA-256 検証付きで導入する。<code>stack.sh up</code> は <code>HEAD</code> のリリース対象のみ (state ファイル除外) を <code>git archive</code> で固めて S3 (7 日ライフサイクル失効・AES256 暗号化) へアップロードし、両インスタンスの SSM Online を待って <code>AWS-RunShellScript</code> で <code>remote-deploy.sh</code> を並列実行する。<code>remote-deploy.sh</code> は <code>.env.example</code> と SSM パラメーターを合成して権限 <code>0600</code> の <code>.env</code> を生成し、未置換の仮値 (<code>change-me</code> 等) が残っていれば起動前に異常終了する。最後に <code>stack.sh</code> が <code>https://&lt;CloudFront&gt;/healthz</code> で <code>idle_bridges &ge; 1</code> を確認し、<code>bridge → NAT → CloudFront → relay</code> の全経路開通を証明する。</li>
</ul>

<!-- ============================ SECTION 6 ============================ -->
<h1><span class="secno">6.</span>モデル選定実験およびエンドツーエンド検証結果</h1>

<h2><span class="secno">6.1</span>実モデル比較実験・VRAM およびライセンス評価</h2>
<p>
  マイルストーン 2 において、ローカル RTX 3060 (12 GB VRAM, fp16, ウォームアップ済み) 上で STT・LLM・TTS の候補モデルを同一条件で実測比較し、12 GB 以内 (T4 16 GB にも余裕を持って収まる範囲) で日本語電話対話に最適な組み合わせを選定した。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 5:</b> STT モデル比較実験 (RTX 3060, LibriVox「グッド・バイ」第 1 章 39 発話・196 秒, 8 kHz μ-law 通過後)</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:30%;">モデル</th>
        <th class="num" style="width:8%;">beam</th>
        <th class="num" style="width:10%;">CER</th>
        <th class="num" style="width:12%;">かな CER</th>
        <th class="num" style="width:18%;">処理時間 中央値 (p90)</th>
        <th style="width:22%;">E2E 発話書起し (正解: 紋服の初老の大男は、文士。)</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td class="mono">kotoba-whisper-v2.0-faster</td>
        <td class="num">1</td>
        <td class="num">20.3%</td>
        <td class="num">6.6%</td>
        <td class="num">0.318 s (0.377 s)</td>
        <td>文福の首郎の大男は分子</td>
      </tr>
      <tr>
        <td class="mono">kotoba-whisper-v2.0-faster</td>
        <td class="num">5</td>
        <td class="num">20.7%</td>
        <td class="num">6.1%</td>
        <td class="num">0.314 s (0.418 s)</td>
        <td>文福の首郎の大男は分子</td>
      </tr>
      <tr>
        <td class="mono">faster-whisper-large-v3-turbo</td>
        <td class="num">1</td>
        <td class="num">17.0%</td>
        <td class="num">5.8%</td>
        <td class="num">0.317 s (0.386 s)</td>
        <td>文福の書楼の大男は文子</td>
      </tr>
      <tr class="highlight">
        <td class="mono">faster-whisper-large-v3-turbo (採用)</td>
        <td class="num">5</td>
        <td class="num">16.1%</td>
        <td class="num">5.4%</td>
        <td class="num">0.316 s (0.387 s)</td>
        <td>門復の書楼の大男は文子。</td>
      </tr>
    </tbody>
  </table>
  <div class="tbl-note">注: 両者とも 32 層エンコーダーで 30 秒パディング符号化を行うため、処理時間差は測定揺らぎ (0.28〜0.32 s) 未満であり、全条件で精度に優れる <code>large-v3-turbo (beam=5)</code> を採用した。</div>
</div>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 6:</b> LLM モデル比較実験 (RTX 3060, Ollama 0.40.17 Q4_K_M, 文脈長 4096, 各 24 応答)</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:24%;">モデル</th>
        <th class="num" style="width:10%;">VRAM</th>
        <th class="num" style="width:16%;">TTFT 中央値 (範囲)</th>
        <th class="num" style="width:11%;">第 1 文まで</th>
        <th class="num" style="width:10%;">文字数</th>
        <th style="width:29%;">観察された挙動・課題</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td class="mono">qwen2.5:7b</td>
        <td class="num">4.8 GB</td>
        <td class="num">0.033 s (0.027–0.054)</td>
        <td class="num">0.202 s</td>
        <td class="num">53 字</td>
        <td>24 応答中 3 件で中国語や英単語が混入 (TTS が誤読)。</td>
      </tr>
      <tr class="highlight">
        <td class="mono">gemma3:4b (採用)</td>
        <td class="num">2.9 GB</td>
        <td class="num">0.049 s (0.046–0.052)</td>
        <td class="num">0.101 s</td>
        <td class="num">27.5 字</td>
        <td>敬語が自然で簡潔、他言語混入なし。2 件で穴埋め表記残存、事実創作傾向あり。</td>
      </tr>
      <tr>
        <td class="mono">qwen3:4b-instruct-2507 (参考)</td>
        <td class="num">3.2 GB</td>
        <td class="num">0.025 s (0.022–0.038)</td>
        <td class="num">0.075 s</td>
        <td class="num">77 字</td>
        <td>毎回定型句で始まり電話応答として冗長。改行を含む。</td>
      </tr>
    </tbody>
  </table>
</div>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 7:</b> TTS モデル比較実験 (RTX 3060, 各 24 回合成, 8 kHz μ-law 経由後に <code>large-v3-turbo</code> で再書起し評価)</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:36%;">エンジン / 音声モデル</th>
        <th class="num" style="width:20%;">合成時間 中央値 (範囲)</th>
        <th class="num" style="width:9%;">RTF</th>
        <th class="num" style="width:11%;">かな CER</th>
        <th style="width:24%;">電話回線通過後の崩れ例</th>
      </tr>
    </thead>
    <tbody>
      <tr class="highlight">
        <td>Style-Bert-VITS2 JP-Extra / <code>koharune-ami</code> (採用)</td>
        <td class="num">0.097 s (0.080–0.144)</td>
        <td class="num">0.038</td>
        <td class="num">0.0%</td>
        <td>なし (全語正確)</td>
      </tr>
      <tr>
        <td>Style-Bert-VITS2 JP-Extra / <code>jvnv-F1-jp</code></td>
        <td class="num">0.093 s (0.076–0.275)</td>
        <td class="num">0.047</td>
        <td class="num">3.8%</td>
        <td>「お電話と」「こういう要件を」</td>
      </tr>
      <tr>
        <td>Kokoro-82M / <code>jf_alpha</code> (代替候補)</td>
        <td class="num">0.070 s (0.047–0.175)</td>
        <td class="num">0.020</td>
        <td class="num">4.4%</td>
        <td>営業→「英王」、午後5時→「大王子」</td>
      </tr>
      <tr>
        <td>Kokoro-82M / <code>jf_tebukuro</code></td>
        <td class="num">0.072 s (0.045–0.126)</td>
        <td class="num">0.018</td>
        <td class="num">8.8%</td>
        <td>営業→「AO」、午前→「お前」</td>
      </tr>
    </tbody>
  </table>
  <div class="tbl-note">注: 3 モデル同居時の RTX 3060 VRAM ピークは 8,868 MiB (Windows デスクトップ約 1.0 GB を含む; 推論 3 モデル実使用量は約 7.8 GB) であり、12 GB および T4 16 GB 制約内に収まった。なお全 TTS 音声の先頭には約 0.26 秒の無音区間が存在する。</div>
</div>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 8:</b> 採用コンポーネントのライセンスと利用条件</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:36%;">ソフトウェア / 重み</th>
        <th style="width:18%;">ライセンス</th>
        <th style="width:46%;">本システム (自社サーバー稼働・重み非配布) での留意点</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><code>faster-whisper</code>, CTranslate2, Whisper <code>large-v3-turbo</code>, Ollama, <code>pyopenjtalk-plus</code></td>
        <td>MIT</td>
        <td>特段の制約なし。</td>
      </tr>
      <tr>
        <td><code>gemma3:4b</code></td>
        <td>Gemma Terms of Use</td>
        <td>商用利用可。Gemma 禁止用途ポリシーを遵守する。</td>
      </tr>
      <tr>
        <td><code>Style-Bert-VITS2</code> (ライブラリ)</td>
        <td>AGPL-3.0</td>
        <td><code>gateway</code> が import する。社内利用では問題ないが、第三者へネットワーク提供する場合は <code>gateway</code> ソースを公開可能とするか Kokoro (Apache-2.0) へ置換する。</td>
      </tr>
      <tr>
        <td><code>ku-nlp/deberta-v2-large-japanese-char-wwm</code></td>
        <td>CC BY-SA 4.0</td>
        <td>推論利用のみなら制約なし (改変再配布時のみ継承義務)。</td>
      </tr>
      <tr>
        <td><code>litagin/sbv2_koharune_ami</code> (小春音アミ)</td>
        <td>あみたろの声素材工房規約</td>
        <td>商用可。年齢制限・政治・宗教・誹謗中傷等を禁止。生成音声の公開時はサービス説明ページ等へクレジット表記が必要。</td>
      </tr>
    </tbody>
  </table>
</div>

<h2><span class="secno">6.2</span>環境別 E2E 遅延分析・本番および実電話検証</h2>
<p>
  <code>tools/e2e.py</code> は偽 Twilio クライアント (<code>FakeTwilioCall</code>) から実通話と同一の 20 ms 間隔 μ-law フレーム (LibriVox 太宰治「グッド・バイ」2.96 秒区間) を送出し、以下の 5 条件を自動判定する。<code>bridge</code> は無音中もフレームを送り続けるため、復号後の実効値 <code>RMS &gt; 300</code> を満たすフレームのみを有声フレームと定義した:
  (1) <code>POST /twiml</code> の XML 形式、
  (2) <code>start</code> から 5 秒以内に 1 秒以上の挨拶有声フレーム到達、
  (3) 発話終了から 10 秒以内に応答到達かつ <code>/requests</code> ログに <code>STT → LLM → TTS</code> 順序・LLM 入力への書起し引用・期待語「大男」を含むこと、
  (4) 固定長の挨拶再生中への割り込みで <code>clear</code> 到達かつ割り込み応答の自然終了時に <code>clear</code> 0 回であること、
  (5) <code>stop</code> 後に LiveKit Room が削除され <code>relay</code> の <code>idle_bridges</code> が 2 へ復帰すること。
</p>
<p>
  発話終了から初回応答有声フレーム到達までの総遅延 <i>T</i><sub>reply</sub> は、<code>gateway</code> 内部の単調時計計測値と E2E クライアント側計測値により式 (4) の 7 区間へ分解される。環境別の実測結果を表 9 および図 8 に示す。
</p>

<div class="eq-row">
  <div class="eq-body">
    <i>T</i><sub>reply</sub> = <i>T</i><sub>VAD</sub> + <i>T</i><sub>STT</sub> + <i>T</i><sub>EOU</sub> + <i>T</i><sub>TTFT</sub> + <i>T</i><sub>sent</sub> + <i>T</i><sub>TTS</sub> + <i>T</i><sub>out</sub>
  </div>
  <div class="eq-num">(4)</div>
</div>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 9:</b> 環境別 E2E 自動検証結果 (発話終了→初回応答音声遅延および割り込み <code>clear</code> 遅延、中央値)</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:24%;">検証環境・段階</th>
        <th class="num" style="width:9%;">合格</th>
        <th class="num" style="width:17%;">総応答遅延 (範囲)</th>
        <th class="num" style="width:11%;">STT (内)</th>
        <th class="num" style="width:11%;">TTFT (内)</th>
        <th class="num" style="width:11%;">TTS (内)</th>
        <th class="num" style="width:17%;">割込→<code>clear</code></th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td>M1: ローカル (モックモデル)</td>
        <td class="num">5/5</td>
        <td class="num">0.848 s (0.829–0.870)</td>
        <td class="num">—</td>
        <td class="num">—</td>
        <td class="num">—</td>
        <td class="num">0.830 s (0.822–0.856)</td>
      </tr>
      <tr>
        <td>M2: ローカル GPU (RTX 3060)</td>
        <td class="num">10/10</td>
        <td class="num">1.941 s (1.895–2.074)</td>
        <td class="num">0.670 s</td>
        <td class="num">0.052 s</td>
        <td class="num">0.124 s</td>
        <td class="num">0.815 s (0.806–0.851)</td>
      </tr>
      <tr>
        <td>M2: ローカル + Colab T4 (手動)</td>
        <td class="num">5/5</td>
        <td class="num">3.224 s (3.026–3.581)</td>
        <td class="num">0.704 s</td>
        <td class="num">0.100 s</td>
        <td class="num">0.195 s</td>
        <td class="num">0.818 s</td>
      </tr>
      <tr>
        <td><code>colab/ops</code> + Colab T4 (自動)</td>
        <td class="num">5/5</td>
        <td class="num">2.961 s (2.941–3.115)</td>
        <td class="num">0.673 s</td>
        <td class="num">0.055 s</td>
        <td class="num">0.191 s</td>
        <td class="num">—</td>
      </tr>
      <tr class="highlight">
        <td>M3: AWS 本番 + Colab T4 (CloudFront)</td>
        <td class="num">5/5</td>
        <td class="num">3.121 s (3.009–3.203)</td>
        <td class="num">0.697 s</td>
        <td class="num">0.058 s</td>
        <td class="num">0.177 s</td>
        <td class="num">0.831 s</td>
      </tr>
    </tbody>
  </table>
  <div class="tbl-note">注: M2 (3060) における STT 0.670 s には、発話待機中の GPU 省電力状態 (P8, 210–300 MHz) から P2 (約 1.9 GHz) への復帰時間約 0.25 s が含まれる (連続実行時は 0.39–0.41 s)。AWS 本番と <code>colab/ops</code> ローカル実行との総遅延差 約 0.16 s は、ローカルクライアント→CloudFront→AWS 東京の往復遅延分と推定される。</div>
</div>

<figure>
  <div class="fig-frame">
    {fig_latency_breakdown()}
  </div>
  <figcaption><b>図 8:</b> 発話終了から初回応答音声フレーム到達までの 7 区間遅延内訳 (各項目の 5〜10 通話中央値)。AWS 本番における区間別中央値の和 (3.051 s) と総遅延中央値 (3.121 s) の微小差は各区間個別中央値の非加法性に起因する。なお <code>gateway</code> 内部区間 (STT, TTFT, TTS) は Colab 単調時計で計測されており時計ずれを含まないが、区間間の値は両端時刻差のため ngrok 往復遅延 (実測 0.21 s/往復 × 3 往復 ≈ 0.63 s) を含む。</figcaption>
</figure>

<h3>AWS 本番固有検証・実電話検証およびブラウザ版検証</h3>
<ul>
  <li><b>AWS 本番ネットワークおよび運用検証:</b> 待機 WebSocket の寿命試験では、最終通話から 16.5 分経過後も <code>bridge</code> ログ出力は 0 行 (切断・再接続なし)、<code>/healthz</code> の <code>idle_bridges</code> は 2 を維持し、<code>heartbeat=20s</code> が CloudFront の 10 分アイドル切断を確実に回避することを確認した。<code>pva-relay</code> への直接アクセスは応答なし (SG 遮断)、<code>power=off</code> 時の <code>/healthz</code> は CloudFront 反映後に S3 由来 403 を返却した。SSM 経由のデプロイ所要時間は <code>pva-voice</code> 75 秒 (arm64 <code>agent</code> ビルド込み)、<code>pva-relay</code> 18 秒であった。</li>
  <li><b>実電話番号 (<code>+81 50-1809-7600</code>) による着信実証:</b> Twilio 着信 Webhook を <code>https://&lt;CloudFront&gt;/twiml</code> (HTTP POST) へ設定し、<code>TWILIO_AUTH_TOKEN</code> を SSM へ投入して署名検証を有効化した (署名なし <code>/twiml</code> は 403、実着信は 200)。
    <ul>
      <li><b>1 回目通話 (14:07:01 JST, 20 秒):</b> <code>/twiml</code> 200 → WS → <code>bridge</code> → LiveKit → <code>agent</code> の全経路は正常開通したが、13:46 に作業環境側の後片付け処理により Colab <code>holder</code> が停止していたため (推定)、TTS 呼び出しが <code>ERR_NGROK_3200</code> で失敗し無音となった。</li>
      <li><b>2 回目通話 (14:30:37 JST, 52 秒):</b> Colab 起動方式を修正後に再発信し、エージェントの初回挨拶と質問への日本語応答に成功した。実通話ログ (会話本文は非記録) によれば、利用者発話 3 回に対して LLM 応答 3 回、TTS 合成 5 回 (挨拶含む)、TTS 初回音声中央値 0.272 秒、<code>agent</code> エラー 0 件であった。</li>
    </ul>
  </li>
  <li><b>ブラウザ通話フロントエンド (<code>web/</code>) および自動テスト体系:</b> Playwright ヘッドレス Chromium に実音声 WAV を仮想マイク注入するブラウザ E2E において、モックおよび Colab 実モデルの双方で通話確立・<code>listening → thinking → speaking</code> 状態遷移・書き起こし表示・ミュート・終話時ルーム削除に合格した。マイク拒否・エージェント停止 (15 秒タイムアウト)・LiveKit 停止の 3 系統エラー画面を実機確認し、Lighthouse 13.6 デスクトップ監査で性能・アクセシビリティ・ベストプラクティス・SEO 全項目 100 点を達成した。リポジトリ全体では単体テスト 71 件超 (<code>relay</code> 12、<code>bridge</code> 29、<code>agent</code> 8+契約 7、<code>tools</code> 2、<code>colab/gateway</code> 15、<code>web</code> Python 5 + JS 状態機械 11、<code>colab/ops</code> 状態・ロック・応答判定テスト) を整備している。</li>
</ul>

<!-- ============================ SECTION 7 ============================ -->
<h1><span class="secno">7.</span>検証過程で判明した障害と根本対処</h1>
<p>
  ローカル構築から実電話検証に至る過程で計 9 件の技術的障害・環境制約が発生した。表 10 に各事象の根本原因と講じた恒久対策をまとめる。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 10:</b> 検証過程で判明した全 9 件の障害・制約と根本原因・恒久対策</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th class="num" style="width:4%;">#</th>
        <th style="width:24%;">発生事象</th>
        <th style="width:32%;">根本原因</th>
        <th style="width:40%;">恒久対策と検証結果</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td class="num">1</td>
        <td>通常発話終了時にも <code>clear</code> が送出され末尾が途切れる (M1)</td>
        <td><code>lk.agent.state</code> は自然終了時も <code>speaking → listening</code> へ遷移するため、状態離脱のみでは割り込みと区別できない。</td>
        <td><code>agent/session.py</code> の <code>signal_barge_in()</code> で <code>old_state=="speaking" ∧ user_state=="speaking"</code> 時のみ <code>phone.clear</code> を発行。自然終了時 <code>clear</code> 0 回を確認。</td>
      </tr>
      <tr>
        <td class="num">2</td>
        <td>起動直後 1 通話目の LLM が 12.95 秒停滞し条件 4 で失敗 (M2)</td>
        <td>重み読込のみで推論せず、初回要求時にプロンプト長ごとの CUDA カーネル JIT コンパイルが走っていた。</td>
        <td><code>start.py</code> に漸増 4 往復会話のウォームアップと <code>CUDA_CACHE_PATH</code> 永続化を追加。初回通話 TTFT 0.052 s、キャッシュ時起動 46 s → 16.8 s へ短縮。</td>
      </tr>
      <tr>
        <td class="num">3</td>
        <td>起動直後 1 通話目にエージェントが参加しない (M2)</td>
        <td><code>compose up --wait</code> が <code>agent</code> の LiveKit ワーカー登録完了を待たず、登録 2 秒前に発信していた。</td>
        <td><code>voice-infra/agent/Dockerfile</code> に登録完了まで 503 を返す <code>:8081/</code> への <code>HEALTHCHECK</code> を追加。起動直後から 5/5 合格。</td>
      </tr>
      <tr>
        <td class="num">4</td>
        <td><code>down</code> 直後の <code>up</code> が旧 VM を稼働中と誤認する (<code>colab/ops</code>)</td>
        <td>停止指令後も旧 Colab VM が 1〜2 分間 ngrok 固定ドメインに応答し続けた。</td>
        <td>ngrok 側で <code>X-Colab-Endpoint</code> ヘッダーを付与し、<code>ops.py</code> が現行セッションの endpoint 一致応答のみを有効化。</td>
      </tr>
      <tr>
        <td class="num">5</td>
        <td>初回 <code>terraform apply</code> が <code>iam:CreateRole</code> の AccessDenied で停止 (M3)</td>
        <td>SSO ロール <code>pva-operator</code> は権限境界 <code>pva-boundary</code> 付きロールのみ作成許可されていた。</td>
        <td>Terraform のロール定義へ境界 ARN を付与し、管理者により <code>infra/iam/pva-boundary.json</code> を作成して解決。</td>
      </tr>
      <tr>
        <td class="num">6</td>
        <td>AWS SSO ログインが WSL 側 CLI へ反映されない (M3)</td>
        <td>Windows 側のブラウザログインは WSL 内 <code>~/.aws</code> を更新しない。</td>
        <td>WSL ターミナル上でデバイスコード方式の <code>aws sso login --profile pva</code> を実行。</td>
      </tr>
      <tr>
        <td class="num">7</td>
        <td>Terraform state の Git push が競合 (M3)</td>
        <td>並行作業によるリモート <code>main</code> への先行 push と衝突した。</td>
        <td><code>git pull --rebase --autostash</code> 後に再 push。<code>stack.sh</code> にも自動リベース機構を実装済み。</td>
      </tr>
      <tr>
        <td class="num">8</td>
        <td>実電話 1 回目が無音 (<code>ERR_NGROK_3200</code>)</td>
        <td>作業環境 (Claude Code) のターン終了時クリーンアップでバックグラウンド <code>holder</code> が停止された (推定)。</td>
        <td><code>holder</code> 終了までタスクを生かす起動方法へ変更し、2 回目通話で正常応答を実証 (通常ターミナルでは非発生)。</td>
      </tr>
      <tr>
        <td class="num">9</td>
        <td>ブラウザから本番 LiveKit へ WebRTC 接続不可 (<code>web/</code>)</td>
        <td>SSM ポート転送は TCP のみ対応だが、Chromium は <code>127.0.0.1:7881</code> TCP 候補を使わず UDP のみ試行した。</td>
        <td>ブラウザ版はローカル <code>compose.local.yml + compose.models.yml</code> 構成で Colab 実モデルと接続する運用とした。</td>
      </tr>
    </tbody>
  </table>
</div>

<!-- ============================ SECTION 8 ============================ -->
<h1><span class="secno">8.</span>運用コスト・現状および残存課題</h1>

<h2><span class="secno">8.1</span>費用構造 (AWS 東京リージョンおよび Google Colab)</h2>
<p>
  AWS 東京リージョンにおける月額見積 (AWS Price List API 2026-11 取得単価、1 か月 = 730 時間換算) および今回の検証における実績消費を表 11 に示す。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 11:</b> AWS 月額費用構造 (常時稼働 vs 停止中) および検証実測消費</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:42%;">リソース / 項目</th>
        <th class="num" style="width:18%;">単価</th>
        <th class="num" style="width:20%;">24h 365 日稼働</th>
        <th class="num" style="width:20%;">停止中 (<code>power=off</code>)</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td>EC2 <code>t4g.medium</code> (<code>pva-voice</code>: LiveKit / bridge / agent)</td>
        <td class="num">$0.0432 / 時</td>
        <td class="num">$31.54 / 月</td>
        <td class="num">$0.00</td>
      </tr>
      <tr>
        <td>EC2 <code>t4g.micro</code> (<code>pva-relay</code>: WebSocket 中継)</td>
        <td class="num">$0.0108 / 時</td>
        <td class="num">$7.88 / 月</td>
        <td class="num">$0.00</td>
      </tr>
      <tr>
        <td>EC2 <code>t4g.nano</code> (<code>pva-nat</code>: <code>fck-nat</code>)</td>
        <td class="num">$0.0054 / 時</td>
        <td class="num">$3.94 / 月</td>
        <td class="num">$0.00</td>
      </tr>
      <tr>
        <td>パブリック IPv4 × 2 個 (<code>pva-relay</code>, <code>pva-nat</code>)</td>
        <td class="num">$0.0050 / 時・個</td>
        <td class="num">$7.30 / 月</td>
        <td class="num">$0.00 (停止時解放)</td>
      </tr>
      <tr>
        <td>EBS gp3 計 34 GB (voice 20, relay 10, NAT 4)</td>
        <td class="num">$0.096 / GB・月</td>
        <td class="num">$3.26 / 月</td>
        <td class="num">$3.26 / 月</td>
      </tr>
      <tr>
        <td>CloudFront / S3 / SSM Parameter Store / Session Manager</td>
        <td class="num">無料枠内</td>
        <td class="num">&lt; $0.01</td>
        <td class="num">&lt; $0.01</td>
      </tr>
      <tr class="total">
        <td>AWS 合計 (稼働時 1 時間あたり約 $0.069)</td>
        <td class="num">—</td>
        <td class="num">約 $53.9 / 月</td>
        <td class="num">約 $3.3 / 月</td>
      </tr>
      <tr>
        <td>今回検証での AWS 実稼働見積 (延べ約 2 時間)</td>
        <td class="num">推定</td>
        <td class="num" colspan="2">約 $0.15</td>
      </tr>
      <tr>
        <td>Google Colab T4 消費実績 (自動化開発〜本番実電話検証)</td>
        <td class="num">約 1 CU / 時 (推定)</td>
        <td class="num" colspan="2">1.52 CU 消費 (残高 595.78 → 594.26 CU; E2E 1 回約 0.17 CU)</td>
      </tr>
    </tbody>
  </table>
  <div class="tbl-note">注: T4g は既定の無制限クレジットモードのため、vCPU ベースライン (<code>t4g.medium</code> は 20%) を継続超過した場合は $0.04 / vCPU 時が加算される。NAT からのインターネット転送は無料枠 100 GB/月 超過時のみ $0.114/GB が発生する (通話 1 時間の音声転送量は約 0.1〜0.2 GB 見積)。</div>
</div>

<h2><span class="secno">8.2</span>現在の停止状態および残存課題</h2>
<p>
  検証完了時点で、AWS の 3 台 (<code>pva-nat</code>・<code>pva-relay</code>・<code>pva-voice</code>) はすべて <code>stopped</code>、Google Colab セッションは空 (残高 594.26 CU)、ローカルの Docker 構成も停止済みであり、コード・Terraform state・本報告書はすべて GitHub <code>main</code> ブランチへ反映されている。今後の運用および機能拡張に向けた残存課題は以下の 5 点である。
</p>
<ol>
  <li><b>Twilio 着信 Webhook の停止中挙動:</b> 番号 <code>+81 50-1809-7600</code> の着信先は CloudFront (<code>/twiml</code>) のまま残置しているため、AWS 停止中の着信は S3 の 403 応答により Twilio がエラー切断する。待機中に案内へ戻す場合は Twilio 既定デモ (<code>https://demo.twilio.com/welcome/voice/</code>) へ手動切替する運用を要する。</li>
  <li><b>ブラウザから本番 LiveKit への収容:</b> プライベートサブネット上の本番 LiveKit へブラウザを直接接続するには、パブリックサブネットへ TURN サーバー (UDP/TLS リレー) を追加配置する必要がある。</li>
  <li><b>1 時間超の Colab 連続稼働:</b> Colab VM のアクセストークン有効期限は 1 時間であり、1 時間を超える <code>colab exec</code> 継続時の挙動 (<code>ops.py</code> は <code>/healthz</code> 監視へフォールバックする設計) は未実測である。また常時稼働商用運用へ移行する際は Colab から専用 GPU インスタンスへの置換を推奨する。</li>
  <li><b>本番 LiveKit 設定の軽微な残存:</b> 停止直前にブラウザ接続試験で投入した <code>127.0.0.1</code> ICE 候補広告設定が本番 EC2 上に残っている。電話通話へは影響せず、次回の <code>stack.sh up</code> で自動消去される。</li>
  <li><b>応答遅延のさらなる短縮余地:</b> 本番中央値 3.121 秒の主要因は Silero VAD 無音待ち (約 0.65〜1.0 s)、ngrok 3 往復 (約 0.63 s)、STT 推論 (約 0.70 s)、TTS 先頭無音 (約 0.26 s) である。推論基盤を AWS 東京と近接配置すれば ngrok 往復分を大幅削減でき、先頭無音トリミングや VAD 閾値調整と併せて 1 秒台前半への短縮が見込める。また Whisper 無音ハルシネーションや <code>gemma3:4b</code> の事実創作に対するプロンプト・入力側ガードは今後の品質改善項目とする。</li>
</ol>

<!-- ============================ APPENDIX A ============================ -->
<div class="page-break"></div>
<h1><span class="secno">付録 A.</span>主要ファイル構成と運用コマンドリファレンス</h1>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 12:</b> リポジトリ主要ディレクトリおよびファイル構成</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:32%;">パス</th>
        <th style="width:68%;">責務および主要モジュール</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td class="mono">relay/</td>
        <td>WebSocket 中継サーバー (FastAPI)。<code>app/main.py</code> (ASGI オリジン検証・<code>/twiml</code>・<code>/twilio</code>・<code>/bridge</code>)、<code>app/pool.py</code> (<code>BridgePool</code>)、<code>app/twilio_signature.py</code>。</td>
      </tr>
      <tr>
        <td class="mono">voice-infra/bridge/</td>
        <td>音声変換ブリッジ。<code>pool.py</code> (待機接続)、<code>events.py</code> (タグ付き共用体)、<code>ulaw.py</code> (LUT コーデック)、<code>call.py</code> (<code>CallSession</code>)、<code>outbound.py</code> (20 ms ペーサー)、<code>livekit_leg.py</code>。</td>
      </tr>
      <tr>
        <td class="mono">voice-infra/agent/</td>
        <td>LiveKit Agents 1.9 日本語カスケードワーカー。<code>main.py</code> (<code>prewarm</code>, <code>AgentServer</code>)、<code>session.py</code> (<code>build_session</code>, <code>signal_barge_in</code>)、<code>Dockerfile</code> (<code>:8081/</code> HEALTHCHECK)。</td>
      </tr>
      <tr>
        <td class="mono">voice-infra/livekit.yaml, compose.yml</td>
        <td>単一ノード LiveKit 設定 (7880/7881/7882, <code>use_external_ip: false</code>) および本番 EC2 用ホストネットワーク Compose 定義。</td>
      </tr>
      <tr>
        <td class="mono">colab/gateway/, colab/ops/</td>
        <td>OpenAI 互換モデルゲートウェイ (<code>gateway/app.py</code>, <code>engines.py</code>, <code>start.py</code>, <code>install_ollama.sh</code>) およびヘッドレス自動運用ツール (<code>ops.py</code>, <code>lifecycle.py</code>, <code>remote_serve.py</code>)。</td>
      </tr>
      <tr>
        <td class="mono">infra/terraform/, infra/ops/, infra/iam/</td>
        <td>AWS 42 リソース Terraform 定義 (<code>network.tf</code>, <code>compute.tf</code>, <code>edge.tf</code>, <code>artifacts.tf</code>, <code>bootstrap.sh</code>)、冪等運用スクリプト (<code>stack.sh</code>, <code>remote-deploy.sh</code>, <code>terraform.sh</code>)、IAM 権限境界 (<code>pva-boundary.json</code>)。</td>
      </tr>
      <tr>
        <td class="mono">web/</td>
        <td>Material Design 3 ブラウザ通話 UI。<code>app/main.py</code> (<code>POST /api/token</code>, CSP/Trusted Types)、<code>static/call.js</code> (純粋状態機械)、<code>static/app.js</code>、<code>e2e.py</code> (Playwright)。</td>
      </tr>
      <tr>
        <td class="mono">tools/</td>
        <td>偽 Twilio クライアント (<code>fake_twilio/client.py</code>)、E2E 自動判定 (<code>e2e.py</code>)、モックモデル (<code>mock_models/server.py</code>)、発話標本取得・VAD 検証スクリプト。</td>
      </tr>
      <tr>
        <td class="mono">docs/milestone-1〜3.md, docs/reports/</td>
        <td>各マイルストーンの設計・実験・検証記録、および本報告書の生成スクリプト (<code>make_final_report.py</code>, <code>diagrams.py</code>)。</td>
      </tr>
    </tbody>
  </table>
</div>

<h2>A.1 Colab ゲートウェイの起動・停止・自動 E2E</h2>
<pre>export PYTHON_KEYRING_BACKEND=keyrings.alt.file.PlaintextKeyring
cd colab/ops
uv run python ops.py up          # T4 確保・依存導入・モデル読込・ngrok 公開 → MODELS_BASE_URL 表示
uv run python ops.py status      # 6 状態 (absent/creating/provisioning/serving/stopping/stranded) 表示
uv run python ops.py down        # VM 停止 (absent 時は何もしない)
uv run python ops.py e2e         # up → ローカル compose + tools/e2e.py (5 通話) → check-log → down</pre>

<h2>A.2 AWS 本番スタックの起動・停止・秘密投入</h2>
<pre>aws sso login --profile pva
infra/ops/stack.sh secrets       # ~/.config/phone-voice-agent/secrets.env → SSM Parameter Store
infra/ops/stack.sh plan on       # 差分確認 (書き込みなし)
infra/ops/stack.sh up            # 3 台起動 → CloudFront 追従待機 → SSM 配備 → /healthz 検証 → state push
infra/ops/stack.sh down          # 3 台停止 → CloudFront オリジンを S3 (403) へ切替 → state push</pre>

<h2>A.3 本番環境向け E2E 試験およびブラウザ版起動</h2>
<pre># 本番 E2E (SSM ポート転送で LiveKit API 7880 をローカル 17880 へ接続)
set -a; . ~/.config/phone-voice-agent/secrets.env; set +a
aws ssm start-session --target &lt;voice-instance-id&gt; \\
  --document-name AWS-StartPortForwardingSession \\
  --parameters '{"portNumber":["7880"],"localPortNumber":["17880"]}' &amp;
cd tools &amp;&amp; uv run python e2e.py --relay-url https://&lt;CloudFront&gt; \\
  --livekit-url http://127.0.0.1:17880 \\
  --models-url https://&lt;NGROK_DOMAIN&gt; --expect-words 大男 --calls 5

# ブラウザ版 (ローカル LiveKit + agent + 本番同一の Colab gateway)
export MODELS_BASE_URL=https://&lt;NGROK_DOMAIN&gt;/v1
unset LIVEKIT_API_KEY LIVEKIT_API_SECRET
docker compose -f compose.local.yml -f compose.models.yml up -d --build --wait
# ブラウザで http://localhost:8000 を開く</pre>

<h2>A.4 本報告書の再生成手順</h2>
<pre>web/.venv/bin/python docs/reports/make_final_report.py docs/reports/final-report-2026-11-29.pdf</pre>

</body>
</html>
"""
    replacements = {
        "__CSS__": css,
        "{fig_system_architecture()}": fig_system_architecture(),
        "{fig_relay_internals()}": fig_relay_internals(),
        "{fig_bridge_pipeline()}": fig_bridge_pipeline(),
        "{fig_agent_gateway()}": fig_agent_gateway(),
        "{fig_seq_call_setup()}": fig_seq_call_setup(),
        "{fig_seq_turn_bargein()}": fig_seq_turn_bargein(),
        "{fig_colab_lifecycle()}": fig_colab_lifecycle(),
        "{fig_latency_breakdown()}": fig_latency_breakdown(),
    }
    for token, value in replacements.items():
        html = html.replace(token, value)
    return html


def render_pdf(html: str, out_pdf: Path, html_out: Path | None = None) -> None:
    from playwright.sync_api import sync_playwright

    if html_out is not None:
        html_out.parent.mkdir(parents=True, exist_ok=True)
        html_out.write_text(html, encoding="utf-8")
        target_html = html_out
        cleanup = False
    else:
        tmp = tempfile.NamedTemporaryFile("w", suffix=".html", encoding="utf-8", delete=False)
        tmp.write(html)
        tmp.close()
        target_html = Path(tmp.name)
        cleanup = True

    try:
        out_pdf.parent.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()
            page.goto(target_html.resolve().as_uri(), wait_until="networkidle")
            page.evaluate("() => document.fonts.ready")
            page.pdf(
                path=str(out_pdf),
                format="A4",
                prefer_css_page_size=True,
                print_background=True,
            )
            browser.close()
    finally:
        if cleanup:
            target_html.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Output PDF path")
    parser.add_argument("--html", type=Path, default=None, help="Optional path to save intermediate HTML")
    args = parser.parse_args()

    html = build_html()
    render_pdf(html, args.output, args.html)
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
