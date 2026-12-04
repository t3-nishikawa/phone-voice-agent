"""Formal TeX-styled technical build report generator for phone-voice-agent.

Reflects the final production architecture (AWS CloudFront + relay only; all-in-one
Colab T4 VM running bridge, livekit-server, agent, gateway and Ollama over 127.0.0.1;
zero external SaaS) together with local pre-verification experiments, a dedicated
evaluation criteria & metrics chapter, and final performance measurements.

Usage:
    tools/browser_e2e/.venv/bin/python docs/reports/make_final_report.py docs/reports/final-report-2026-11-29.pdf
"""

from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

from diagrams import (
    fig_agent_gateway,
    fig_bridge_pipeline,
    fig_browser_pipeline,
    fig_colab_lifecycle,
    fig_ecs_vpc_origin,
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
    content: "電話音声エージェント基盤 設計・構築および性能評価報告書";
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
    content: "PVA-TR-2026-1129-R5";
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
  margin-top: 17mm;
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
  font-size: 9.1pt;
  line-height: 1.60;
  font-feature-settings: "palt" 0;
  -webkit-print-color-adjust: exact;
  print-color-adjust: exact;
}

.title-block {
  border-top: 1.6pt solid #0f172a;
  border-bottom: 0.7pt solid #0f172a;
  padding: 11pt 0 9pt 0;
  margin-bottom: 10pt;
  text-align: center;
}
.title-meta-top {
  display: flex;
  justify-content: space-between;
  font-family: "TeXLatin", "TeXGothic", sans-serif;
  font-size: 7.8pt;
  letter-spacing: 0.05em;
  color: #334155;
  border-bottom: 0.45pt solid #64748b;
  padding-bottom: 4pt;
  margin-bottom: 10pt;
}
.doc-title {
  font-family: "TeXGothic", "TeXMincho", sans-serif;
  font-size: 17pt;
  font-weight: 700;
  line-height: 1.35;
  color: #0f172a;
  margin: 0 0 5pt 0;
  letter-spacing: 0.02em;
}
.doc-subtitle {
  font-family: "TeXLatin", "TeXMincho", serif;
  font-size: 9.5pt;
  color: #334155;
  margin: 0 0 9pt 0;
  line-height: 1.45;
}
.doc-authors {
  font-size: 8.4pt;
  color: #1e293b;
  line-height: 1.5;
}
.doc-authors code { font-size: 7.9pt; }

.abstract {
  margin: 9pt 8mm 10pt 8mm;
  padding: 7.5pt 10pt;
  border-top: 0.6pt solid #334155;
  border-bottom: 0.6pt solid #334155;
  background: #fafafa;
}
.abstract-title {
  text-align: center;
  font-family: "TeXGothic", sans-serif;
  font-size: 9pt;
  font-weight: 700;
  letter-spacing: 0.25em;
  margin: 0 0 4pt 0;
  color: #0f172a;
}
.abstract p {
  margin: 0;
  font-size: 8.5pt;
  line-height: 1.56;
  text-align: left;
}
.keywords {
  margin-top: 4.5pt;
  font-size: 7.9pt;
  color: #334155;
}
.keywords b {
  font-family: "TeXGothic", sans-serif;
  color: #0f172a;
}

.toc {
  margin: 9pt 0 4pt 0;
  padding: 7.5pt 10pt;
  border: 0.5pt solid #cbd5e1;
  background: #ffffff;
}
.toc-title {
  font-family: "TeXGothic", sans-serif;
  font-size: 9.2pt;
  font-weight: 700;
  margin: 0 0 5pt 0;
  padding-bottom: 3pt;
  border-bottom: 0.5pt solid #94a3b8;
  color: #0f172a;
}
.toc-grid {
  column-count: 2;
  column-gap: 16pt;
  font-size: 8.0pt;
  line-height: 1.50;
}
.toc-sec {
  font-family: "TeXGothic", sans-serif;
  font-weight: 700;
  color: #0f172a;
  margin-top: 2.5pt;
  break-inside: avoid;
}
.toc-sub {
  padding-left: 10pt;
  color: #334155;
  break-inside: avoid;
}

h1 {
  font-family: "TeXGothic", sans-serif;
  font-size: 12pt;
  font-weight: 700;
  color: #0f172a;
  margin: 14pt 0 5.5pt 0;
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
  font-size: 10pt;
  font-weight: 700;
  color: #0f172a;
  margin: 10pt 0 3.5pt 0;
  break-after: avoid;
  page-break-after: avoid;
}
h2 .secno {
  font-family: "TeXLatin", "TeXGothic", serif;
  margin-right: 5pt;
}
h3 {
  font-family: "TeXGothic", sans-serif;
  font-size: 9.1pt;
  font-weight: 700;
  color: #1e293b;
  margin: 7.5pt 0 2.5pt 0;
  break-after: avoid;
  page-break-after: avoid;
}

p {
  margin: 0 0 5pt 0;
  text-align: left;
  orphans: 3;
  widows: 3;
}

ul, ol {
  margin: 2pt 0 5.5pt 0;
  padding-left: 15pt;
}
li {
  margin-bottom: 2.2pt;
  text-align: left;
}
li b, p b {
  font-family: "TeXMincho", serif;
  font-weight: 700;
}

code {
  font-family: "TeXMono", monospace;
  font-size: 8.0pt;
  background: #f3f4f6;
  padding: 0.5pt 2.5pt;
  border-radius: 1.5pt;
  color: #0f172a;
  overflow-wrap: anywhere;
}

pre {
  font-family: "TeXMono", monospace;
  font-size: 7.4pt;
  line-height: 1.44;
  background: #f8fafc;
  border: 0.5pt solid #cbd5e1;
  border-left: 2pt solid #1a365d;
  padding: 5.5pt 8pt;
  margin: 3.5pt 0 7pt 0;
  white-space: pre-wrap;
  overflow-wrap: break-word;
  break-inside: avoid;
  page-break-inside: avoid;
}

.eq-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 5.5pt 0 6.5pt 0;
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
  font-size: 9.0pt;
  color: #0f172a;
}
.eq-body i {
  font-family: "TeXLatin", serif;
  font-style: italic;
}
.eq-body sub, .eq-body sup { font-size: 72%; }
.eq-num {
  font-family: "TeXLatin", serif;
  font-size: 8.6pt;
  color: #334155;
  margin-left: 10pt;
}

.table-wrap {
  margin: 6.5pt 0 8.5pt 0;
  break-inside: avoid;
  page-break-inside: avoid;
}
.tbl-cap {
  font-size: 8.3pt;
  color: #1e293b;
  margin-bottom: 2.8pt;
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
  font-size: 7.9pt;
  line-height: 1.42;
  font-variant-numeric: tabular-nums;
}
table.booktabs thead th {
  font-family: "TeXGothic", sans-serif;
  font-weight: 700;
  text-align: left;
  padding: 3.8pt 4.5pt;
  border-bottom: 0.65pt solid #0f172a;
  background: #f8fafc;
  color: #0f172a;
  vertical-align: bottom;
}
table.booktabs tbody td {
  padding: 3.3pt 4.5pt;
  border-bottom: 0.35pt solid #e2e8f0;
  vertical-align: top;
}
table.booktabs tbody tr:last-child td { border-bottom: none; }
table.booktabs .num {
  text-align: right;
  white-space: nowrap;
}
table.booktabs .ctr {
  text-align: center;
  white-space: nowrap;
}
table.booktabs .mono {
  font-family: "TeXMono", monospace;
  font-size: 7.3pt;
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
.badge-pass {
  font-family: "TeXGothic", sans-serif;
  font-size: 7.4pt;
  font-weight: 700;
  color: #14532d;
}
.badge-note {
  font-family: "TeXGothic", sans-serif;
  font-size: 7.4pt;
  font-weight: 700;
  color: #7c2d12;
}
.err-hi {
  color: #8b1e24;
  background: #fef2f2;
  padding: 0 1.5pt;
  border-radius: 1.5pt;
  font-weight: 600;
}
.ok-hi {
  color: #14532d;
  font-weight: 600;
}
.table-wrap-flow {
  margin: 6pt 0 8.5pt 0;
}
table.booktabs.dense td,
table.booktabs.dense th {
  font-size: 7.45pt;
  line-height: 1.38;
  padding: 3.2pt 4pt;
}
.tbl-note {
  font-size: 7.5pt;
  color: #475569;
  margin-top: 2.5pt;
  line-height: 1.40;
}

figure {
  margin: 7pt 0 9pt 0;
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
  font-size: 8.1pt;
  color: #1e293b;
  margin-top: 3.5pt;
  line-height: 1.44;
  text-align: left;
}
figcaption b {
  font-family: "TeXGothic", sans-serif;
  color: #0f172a;
  margin-right: 4pt;
}

svg.tikz .svg-b { font-family: "TeXGothic", sans-serif; font-size: 9.0px; font-weight: 700; fill: #0f172a; }
svg.tikz .svg-b-navy { font-family: "TeXGothic", sans-serif; font-size: 9.0px; font-weight: 700; fill: #1a365d; }
svg.tikz .svg-b-red { font-family: "TeXGothic", sans-serif; font-size: 9.0px; font-weight: 700; fill: #8b1e24; }
svg.tikz .svg-s { font-family: "TeXMincho", "TeXGothic", serif; font-size: 8.0px; fill: #334155; }
svg.tikz .svg-s-navy { font-family: "TeXMincho", "TeXGothic", serif; font-size: 8.0px; fill: #1a365d; }
svg.tikz .svg-s-red { font-family: "TeXMincho", "TeXGothic", serif; font-size: 8.0px; fill: #8b1e24; }
svg.tikz .svg-m { font-family: "TeXMono", monospace; font-size: 7.7px; fill: #1e293b; }
svg.tikz .svg-m-navy { font-family: "TeXMono", monospace; font-size: 7.7px; fill: #1a365d; }
svg.tikz .svg-m-red { font-family: "TeXMono", monospace; font-size: 7.7px; fill: #8b1e24; }
svg.tikz .svg-m-xs { font-family: "TeXMono", monospace; font-size: 6.9px; fill: #8b1e24; }
svg.tikz .svg-m-inv { font-family: "TeXMono", monospace; font-size: 7.8px; font-weight: 700; fill: #ffffff; }

.remark {
  border-left: 2pt solid #334155;
  background: #f8fafc;
  padding: 5pt 8pt;
  margin: 5.5pt 0 6.5pt 0;
  font-size: 8.3pt;
  line-height: 1.48;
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
<title>電話音声エージェント基盤 設計・構築および性能評価報告書</title>
<style>
__CSS__
</style>
</head>
<body>

<!-- ============================ TITLE PAGE ============================ -->
<div class="title-block">
  <div class="title-meta-top">
    <span>TECHNICAL REPORT / 技術構築・性能評価報告書</span>
    <span>文書番号: PVA-TR-2026-1129-R5</span>
    <span>作成日: 2026年11月29日 (12月4日 追補)</span>
  </div>
  <div class="doc-title">電話音声エージェント基盤 設計・構築および性能評価報告書</div>
  <div class="doc-subtitle">AWS 単一 WebSocket 中継 (CloudFront + relay) と Google Colab T4 完結型 LiveKit カスケード音声基盤の<br>アーキテクチャ設計・評価指標体系および最終検証結果</div>
  <div class="doc-authors">
    対象リポジトリ: <code>github.com/t3-nishikawa/phone-voice-agent</code> (private, <code>main</code> ブランチ)<br>
    対象範囲: ローカル事前検証 ／ 最終本番構成 (EC2 + Colab 完結 + ブラウザ通話) ／ 追加検証 (ECS Fargate + VPC Origin)
  </div>
</div>

<div class="abstract">
  <div class="abstract-title">概 要</div>
  <p>
    本報告書は、公衆電話網 (PSTN) からの着信およびブラウザ通話の双方を Twilio Media Streams プロトコルで受け付け、日本語カスケード型音声エージェント (STT: <code>faster-whisper large-v3-turbo</code>、LLM: <code>gemma3:4b</code>、TTS: <code>Style-Bert-VITS2 JP-Extra</code>) とリアルタイム対話するシステムの最終構成・内部処理・評価基準および実測性能を詳述するものである。外部 SaaS (ngrok や外部フォント CDN を含む) を一切使用しない制約のもと、AWS 東京リージョンには Amazon CloudFront と単一の WebSocket 中継サーバー (<code>pva-relay</code>, <code>t4g.micro</code>, Terraform 24 リソース) のみを配置し、<code>livekit-server</code>・<code>bridge</code>・<code>agent</code>・<code>gateway</code>・Ollama の全音声基盤を Google Colab T4 VM 1 台のループバック空間 (<code>127.0.0.1</code>) に集約した。Colab 側の <code>bridge</code> が起動時予行通話 (<code>warmup.py</code>) を経て AWS <code>relay</code> へ外向き <code>wss://</code> 待機プール (2 本) を張ることでインバウンド非開放環境を貫通し、モデル推論 3 往復を VM 内の 0 ms ループバックへ閉じ込めた。ブラウザ通話機能も <code>relay</code> の <code>/browser/</code> へ統合し、AudioWorklet によりブラウザを電話と同等の 8 kHz μ-law 端末として収容した。最終本番構成の電話経路自動 E2E は 5/5 通話すべて合格 (発話終了→初回応答中央値 2.659 秒、割り込み <code>clear</code> 1.012 秒、消費 0.14 CU)、本番ブラウザ E2E も全 7+1 項目および不正キー拒否試験に合格した。AWS 月額費用は 24 時間稼働で $12.49、停止中 $0.96 である。検証完了後、Colab VM および AWS <code>pva-relay</code> はすべて停止済みであり、最新状態は <code>origin/main</code> へ反映済みである。
  </p>
  <div class="keywords">
    <b>キーワード:</b> Twilio Media Streams, WebSocket 中継, LiveKit Agents, Google Colab オールインワン構成, 外部 SaaS 非依存, AudioWorklet, Barge-in 制御, 音声対話評価指標
  </div>
</div>

<div class="toc">
  <div class="toc-title">目 次</div>
  <div class="toc-grid">
    <div class="toc-sec">1. はじめに（目的・要件および最終設計判断）</div>
    <div class="toc-sub">1.1 要件と最終構成における達成状況</div>
    <div class="toc-sub">1.2 音声方式比較 (カスケード vs. リアルタイム)</div>
    <div class="toc-sub">1.3 最終アーキテクチャの設計判断とトレードオフ</div>
    <div class="toc-sec">2. 最終システムアーキテクチャとネットワーク構成</div>
    <div class="toc-sub">2.1 ネットワークトポロジと通信マトリクス</div>
    <div class="toc-sub">2.2 多層防御・秘密情報最小化および認証境界</div>
    <div class="toc-sec">3. コンポーネント内部設計と処理詳細</div>
    <div class="toc-sub">3.1 WebSocket 中継およびブラウザ通話配信 (relay)</div>
    <div class="toc-sub">3.2 ブラウザ通話クライアント (AudioWorklet / call.js)</div>
    <div class="toc-sub">3.3 音声プロトコル変換ブリッジと予行通話 (bridge)</div>
    <div class="toc-sub">3.4 LiveKit・agent および GPU 推論基盤</div>
    <div class="toc-sec">4. 主要処理シーケンスとデータフロー</div>
    <div class="toc-sub">4.1 着信確立〜初回挨拶送出シーケンス</div>
    <div class="toc-sub">4.2 発話応答カスケード・割り込み制御・終話シーケンス</div>
    <div class="toc-sec">5. 運用自動化基盤 (Colab 完結・AWS Terraform)</div>
    <div class="toc-sub">5.1 Colab ヘッドレス 5 段階起動と二重 TTL 回収</div>
    <div class="toc-sub">5.2 AWS 単一中継 Terraform と冪等デプロイ</div>
    <div class="toc-sec">6. 評価基準および性能指標体系</div>
    <div class="toc-sub">6.1 応答遅延・リアルタイム性・音声明瞭性指標</div>
    <div class="toc-sub">6.2 自動 E2E 合否基準・信頼性およびリソース指標</div>
    <div class="toc-sec">7. 事前検証および最終本番構成の性能・評価結果</div>
    <div class="toc-sub">7.1 事前ローカル検証 (モック基準・モデル選定実験)</div>
    <div class="toc-sub">7.2 モデル別テスト入力・期待結果および実測出力比較</div>
    <div class="toc-sub">7.3 最終本番構成の遅延・性能・ブラウザ・実通話結果</div>
    <div class="toc-sub">7.4 指標別総合評価スコアカード</div>
    <div class="toc-sec">8. 検証過程で判明した技術課題と根本対処</div>
    <div class="toc-sec">9. 運用コスト・現状および残存課題</div>
    <div class="toc-sec">10. 追加検証：AWS 中継の ECS + VPC Origin 評価</div>
    <div class="toc-sub">10.1 検証構成・IAM 要件およびコスト比較</div>
    <div class="toc-sub">10.2 実測性能比較 (Internal NLB vs. Internal ALB)</div>
    <div class="toc-sub">10.3 当初 EC2 構成とのコスト外メリデメ総合評価</div>
    <div class="toc-sec">付録 A. ファイル構成および運用コマンドリファレンス</div>
  </div>
</div>

<!-- ============================ SECTION 1 ============================ -->
<div class="page-break"></div>
<h1><span class="secno">1.</span>はじめに（目的・要件および最終設計判断）</h1>

<h2><span class="secno">1.1</span>要件と最終構成における達成状況</h2>
<p>
  本プロジェクトの目的は、公衆電話網 (PSTN) および Web ブラウザから日本語の音声エージェントとリアルタイムに対話できるシステムを、外部 SaaS (ngrok・外部 CDN 等) への非依存、独自ドメイン非所有、および検証時のみ稼働させる低コスト運用の制約下で構築し、定量的な評価指標に基づいて性能を実証することである。最終構成における全要件の達成状況を表 1 に示す。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 1:</b> システム要件と最終構成の実装対応・検証状況</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:27%;">要件項目</th>
        <th style="width:43%;">最終構成での実装対応</th>
        <th style="width:30%;">検証方法および結果</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td>Twilio で着信を受け Media Streams で音声を流す</td>
        <td><code>POST /twiml</code> が <code>&lt;Connect&gt;&lt;Stream url="wss://.../twilio"/&gt;</code> を返却し、双方向 8 kHz μ-law (20 ms/frame) を中継する。</td>
        <td>署名付き偽 Twilio E2E 5/5 合格、実電話 (<code>+81 50-1809-7600</code>) 50 秒接続・正常終了。</td>
      </tr>
      <tr>
        <td>AWS には WebSocket 中継のみを配置する</td>
        <td>AWS 東京リージョンに CloudFront と単一 EC2 <code>pva-relay</code> (<code>t4g.micro</code>, Terraform 24 リソース) のみを配置する。</td>
        <td>EC2 1 台のみ稼働を確認。月額 $12.49 (停止時 $0.96)。</td>
      </tr>
      <tr>
        <td>外部 SaaS (ngrok 等) を一切使わず Colab と接続する</td>
        <td>Colab T4 上の <code>bridge</code> が AWS <code>wss://&lt;CloudFront&gt;/bridge</code> へ外向き待機 WSS (2 本) を張る。ブラウザ UI も外部フォント等を全廃。</td>
        <td>ngrok・外部 CDN の依存ゼロを確認。Colab 起動後 <code>idle_bridges == 2</code> で疎通。</td>
      </tr>
      <tr>
        <td>LiveKit・bridge・agent・全モデルを Colab に集約する</td>
        <td>Colab T4 VM 1 台上で <code>gateway</code>・Ollama・<code>livekit-server</code> 単一バイナリ・<code>agent</code>・<code>bridge</code> を <code>127.0.0.1</code> 完結で稼働する。</td>
        <td>RAM 6.5/13 GB・VRAM 7.5/15 GB に収容。STT/LLM/TTS 3 往復がループバック化。</td>
      </tr>
      <tr>
        <td>LiveKit 前段に音声変換ブリッジを置く</td>
        <td><code>bridge</code> が G.711 μ-law ⇔ int16 PCM 変換、20 ms ペーシング、起動時予行通話、割り込み <code>clear</code> を担う。</td>
        <td>単体テスト 31 件 (<code>audioop</code> 全標本ビット一致)、初回通話遅延解消を実証。</td>
      </tr>
      <tr>
        <td>ブラウザからも本番エージェントと通話可能にする</td>
        <td><code>relay</code> が <code>/browser/</code> を配信し、AudioWorklet が 8 kHz μ-law JSON を <code>/browser/ws</code> へ送出。電話と同一の <code>BridgePool</code> へ接続。</td>
        <td>本番 CloudFront 経由ブラウザ E2E 全 7+1 条件 + 不正キー拒否に合格。</td>
      </tr>
    </tbody>
  </table>
</div>

<h2><span class="secno">1.2</span>音声エージェント方式の比較（カスケード型 vs. リアルタイム型）</h2>
<p>
  電話音声エージェントの推論アーキテクチャには、音声認識 (STT)・言語モデル (LLM)・音声合成 (TTS) を直列に結合する<b>カスケード型 (Pipeline / Cascaded)</b> と、音声波形や音声トークンを単一のマルチモーダルモデルへ直接入出力する<b>リアルタイム型 (Speech-to-Speech / End-to-End 音声モデル、例: OpenAI Realtime API・Gemini Live API 等)</b> の 2 方式が存在する。両方式の主要な技術特性を表 2 に比較する。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 2:</b> カスケード型とリアルタイム型音声エージェント構成の技術比較</div>
  <table class="booktabs dense">
    <thead>
      <tr>
        <th style="width:18%;">比較観点</th>
        <th style="width:41%;">カスケード型 (STT → LLM → TTS, 本採用)</th>
        <th style="width:41%;">リアルタイム型 (Speech-to-Speech 直接対話)</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><b>パイプライン構造</b></td>
        <td>VAD → STT (テキスト化) → ターン終了判定 (EOU) → LLM (テキスト生成) → TTS (音声合成) を独立段階として接続。</td>
        <td>単一マルチモーダルモデルが音声トークンを直接解釈・生成し、中間テキスト化を省いて応答音声をストリーミング出力。</td>
      </tr>
      <tr>
        <td><b>応答遅延・韻律表現</b></td>
        <td>VAD 無音待ち + STT + LLM 第 1 文 + TTS の直列和となるため 1.5–3.0 s 帯 (本構成 Colab T4 で中央値 2.659 s)。感情・抑揚の直接継承は限定的。</td>
        <td>中間変換を省くため 0.3–0.8 s 級の超低遅延で応答でき、話者の声色・感情ニュアンス・自然な相槌の保持に優れる。</td>
      </tr>
      <tr>
        <td><b>外部 SaaS 非依存・<br>単一 T4 収容性</b></td>
        <td>オープンウェイトの日本語特化モデル 3 種を計 VRAM 約 7.5 GB に収容し、Colab T4 1 台・外部通信ゼロで完全セルフホスト可能。</td>
        <td>実用的な日本語敬語品質を持つ代表実装は商用クラウド SaaS API が中心。オープンウェイト日本語 Speech-to-Speech モデルは電話 8 kHz 帯域や T4 15 GB 制約下での安定性が成熟途上。</td>
      </tr>
      <tr>
        <td><b>可観測性・デバッグ・<br>自動テスト容易性</b></td>
        <td>中間テキストと各段ログ (<code>/requests</code>) が露出するため、STT かな CER・LLM 応答品質・TTS 明瞭性・7 区間遅延を独立計測し自動 E2E で合否判定できる。</td>
        <td>音声入出力が単一ブラックボックスとなり、誤応答が「聞き誤り」「推論誤り」「発音崩れ」のどこに起因するか切り分けにくく、自動回帰テストの設計負荷が高い。</td>
      </tr>
      <tr>
        <td><b>個別最適化・<br>差し替え柔軟性</b></td>
        <td>OpenAI 互換契約越しに各段を独立選定・交換可能 (実際に STT を <code>kotoba</code>→<code>large-v3-turbo</code>、TTS を <code>Kokoro</code>→<code>SBV2</code> へ入替。ライセンス都合での TTS 置換も容易)。</td>
        <td>一体不可分のため「電話狭帯域の日本語認識だけ強化する」「特定の話者声質へ差し替える」「ライセンス制約のある音声合成部だけ交換する」といった部分最適化ができない。</td>
      </tr>
      <tr>
        <td><b>業務統制・安全性・<br>コスト予測性</b></td>
        <td>固定挨拶 (<code>session.say</code>) の厳密再生、テキスト層での禁止語・穴埋めフィルタや RAG/業務 API 連携、固定計算枠 (T4 1 台) での定額運用が容易。</td>
        <td>商用 API は音声時間従量課金のため長時間通話で費用が増えやすく、発話文言の厳密統制やテキスト監査ログの確保に追加設計を要する。</td>
      </tr>
    </tbody>
  </table>
</div>

<h3>本プロジェクトにおいてカスケード型が適していると考えられる理由</h3>
<p>
  リアルタイム型は 1 秒未満の超低遅延や感情表現に明確な強みを持つ一方、本プロジェクトの制約条件および電話応対の運用要件に照らすと、以下の 5 点からカスケード型が最も適していると判断した。
</p>
<ol>
  <li><b>外部 SaaS 禁止と単一 T4 GPU 完結要件の充足:</b> 商用リアルタイム音声 API は外部 SaaS 非依存要件に反する。カスケード型であればオープンウェイトの日本語特化 3 モデルを合計 VRAM 約 7.5 GB / RAM 約 6.5 GB (Colab T4 容量の約半分) に収容し、外部 API 呼び出しゼロで稼働させられる。</li>
  <li><b>電話狭帯域 (8 kHz μ-law) における日本語明瞭性の個別最適化:</b> 第 7.2 節の比較実験で実証された通り、電話帯域では STT の同音異義誤認識 (「年貢→寝具」「かねがね敬遠→金金経営」等) や TTS の濁音・日時崩壊 (「営業→英王/AO」「午前→お前」等) が実用性を大きく左右する。カスケード型では各段を独立ベンチマークで選定し、最適組み合わせ (<code>large-v3-turbo</code> + <code>gemma3:4b</code> + <code>koharune-ami</code>) を構成できる。</li>
  <li><b>段階別の可観測性と再現可能な自動検証:</b> 中間テキストと <code>/requests</code> 計測により、応答遅延を 7 区間へ分解してボトルネックを数値特定でき、期待語検出・呼び出し順序検証・誤割り込み 0 回といった客観的な自動 E2E を継続運用できる。</li>
  <li><b>業務応対の統制容易性と将来の拡張・ライセンス対応:</b> 固定挨拶の確実な再生に加え、将来的に LLM の事実創作や <code>[URL記載]</code> 穴埋めを抑えるテキストガードレール・社内 RAG・予約 API 連携を差し込む際、テキスト層が明示的に存在するカスケード型は制御しやすい。また第三者提供時の AGPL-3.0 制約に対しても、TTS アダプタのみ Apache-2.0 の Kokoro へ無改修で差し替えられる。</li>
  <li><b>電話問い合わせ用途における許容遅延との現実的均衡:</b> 雑談や感情対話では 0.5 秒級の応答が重要だが、電話問い合わせ応対では 2〜3 秒未満 (本最終構成の中央値 2.659 秒) かつ割り込み即停止 (1.012 秒) が成立すれば実務的な対話テンポを保てるため、遅延差よりもセルフホスト性・日本語明瞭性・運用統制の利点が上回る。</li>
</ol>

<h2><span class="secno">1.3</span>最終アーキテクチャの設計判断とトレードオフ</h2>
<p>
  カスケード型音声基盤を前提として、最終構成に至るまでに行った主要なインフラ・実装上の設計判断とその技術的根拠を表 3 にまとめる。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 3:</b> 最終アーキテクチャの設計判断とトレードオフ</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:20%;">設計論点</th>
        <th style="width:27%;">最終採用方針</th>
        <th style="width:53%;">技術的根拠および代替案との比較</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td>Colab ⇔ AWS 接続と推論配置</td>
        <td><b>LiveKit + bridge + agent + モデルを Colab 1 台に集約</b>、AWS は <code>relay</code> のみ</td>
        <td>外部 SaaS (ngrok) 禁止下では Colab から AWS への外向き WSS が必須となる。自前 HTTP-over-WSS トンネル案でも STT/LLM/TTS の 3 往復が Colab–AWS 間を横断する。全音声基盤を Colab へ寄せれば既存 <code>bridge</code> の外向き WSS 待機プールを無改修で流用でき、モデル 3 往復も VM 内 <code>127.0.0.1</code> (0 ms) に閉じ、AWS 月額も約 $12.5 まで削減できる。</td>
      </tr>
      <tr>
        <td>TLS 終端と独自ドメイン制約</td>
        <td><b>Amazon CloudFront 既定証明書</b> (<code>*.cloudfront.net</code>)</td>
        <td>Twilio Media Streams は正規 CA 署名 TLS を必須とするが、独自ドメインを所有しないため ALB + ACM は使えない。CloudFront 既定ドメインで正規 HTTPS/WSS を満たし、<code>X-Origin-Secret</code> と Prefix List でオリジンを保護した。</td>
      </tr>
      <tr>
        <td>relay ⇔ bridge 接続モデル</td>
        <td><b>待機プール方式</b> (<code>POOL_SIZE = 2</code>)</td>
        <td>制御チャネル + 通話ごとの折り返し接続案と比べ、専用制御プロトコルが不要かつ通話開始時の TLS ハンドシェイク 1 往復を削減できる。</td>
      </tr>
      <tr>
        <td>本番ブラウザ通話の収容方式</td>
        <td><b>ブラウザを「もう 1 台の電話」として <code>relay</code> へ収容</b></td>
        <td>LiveKit が Colab 内に閉じているためブラウザから直接 WebRTC 接続できない。ブラウザ側で AudioWorklet により 8 kHz μ-law Media Streams を生成して <code>/browser/ws</code> へ送る方式とすることで、TURN サーバーや追加の公開ポートなしに本番エージェントと通話可能にした (代償として音質は 8 kHz・書き起こし UI 非表示)。</td>
      </tr>
      <tr>
        <td>Colab 上の実行形態</td>
        <td><b>プロセス直起動</b> (<code>livekit-server</code> 静的バイナリ + <code>uv</code> 環境)</td>
        <td>Colab VM 内では Docker が稼働しないため、公式 Linux amd64 バイナリ (SHA-256 検証済) と <code>uv sync --frozen</code> で Dockerfiles と同一環境を再現した。ローカル開発環境 (<code>compose.local.yml</code>) はコンテナのまま維持している。</td>
      </tr>
      <tr>
        <td>TTS ライブラリ選定</td>
        <td><b>Style-Bert-VITS2 JP-Extra</b> (AGPL-3.0)</td>
        <td>電話回線往復後のかな CER 0.0% で Kokoro-82M (4.4–8.8%) を圧倒した。社内検証利用のため AGPL-3.0 を許容し、第三者提供時は <code>gateway</code> ソース公開または Kokoro (Apache-2.0) 置換で対応可能とした。</td>
      </tr>
    </tbody>
  </table>
</div>

<!-- ============================ SECTION 2 ============================ -->
<h1><span class="secno">2.</span>最終システムアーキテクチャとネットワーク構成</h1>

<h2><span class="secno">2.1</span>ネットワークトポロジと通信マトリクス</h2>
<p>
  最終本番構成の全体アーキテクチャを図 1 に示す。AWS 東京リージョン (<code>ap-northeast-1a</code>) の VPC (<code>10.40.0.0/16</code>) にはパブリックサブネット (<code>10.40.0.0/24</code>) と単一の ARM64 EC2 インスタンス <code>pva-relay</code> (<code>t4g.micro</code>) のみを配置し、NAT インスタンス・プライベートサブネット・音声基盤 EC2 は完全に廃した。一方、Google Colab T4 VM 1 台の内部で <code>gateway</code> (STT/TTS)・Ollama (LLM)・<code>livekit-server</code>・<code>agent</code>・<code>bridge</code> の全プロセスを起動し、相互通信をすべて <code>127.0.0.1</code> に閉じ込めている。VM の外へ出る唯一の永続通信は <code>bridge</code> が <code>wss://d1pm0nebqi671x.cloudfront.net/bridge</code> へ向けて張る 2 本の外向き待機 WebSocket である。
</p>

<figure>
  <div class="fig-frame">
    {fig_system_architecture()}
  </div>
  <figcaption><b>図 1:</b> 最終システム全体アーキテクチャおよびネットワークトポロジ。AWS 側は CloudFront + <code>pva-relay</code> (<code>t4g.micro</code>) のみに極小化し、Colab T4 VM 1 台内の <code>bridge</code> が外向き WSS 待機プールで AWS へ接続する。外部 SaaS (ngrok・外部フォント CDN 等) は一切使用しない。</figcaption>
</figure>

<p>
  全コンポーネント間の通信プロトコル・ポート・認証方式およびペイロード仕様を表 4 に整理する。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 4:</b> 最終構成のコンポーネント間通信マトリクス</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:18%;">送信元 → 宛先</th>
        <th style="width:17%;">プロトコル / ポート</th>
        <th style="width:24%;">認証・アクセス制御</th>
        <th style="width:41%;">ペイロードおよび用途</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td>Twilio → CloudFront</td>
        <td class="mono">HTTPS/WSS :443</td>
        <td><code>X-Twilio-Signature</code> (HMAC-SHA1)</td>
        <td><code>POST /twiml</code> (Form → TwiML XML)、<code>WS /twilio</code> (Media Streams JSON: 8 kHz μ-law 20 ms)。</td>
      </tr>
      <tr>
        <td>ブラウザ → CloudFront</td>
        <td class="mono">HTTPS/WSS :443</td>
        <td>先頭 WS メッセージ <code>auth</code> (<code>BROWSER_KEY</code>)</td>
        <td><code>GET /browser/</code> (静的 HTML/JS/CSS、外部読込 0)、<code>WS /browser/ws</code> (8 kHz μ-law <code>media</code>/<code>stop</code> のみ)。</td>
      </tr>
      <tr>
        <td>CloudFront → <code>pva-relay</code></td>
        <td class="mono">HTTP/WS :80</td>
        <td>SG: CloudFront Prefix List + <code>X-Origin-Secret</code> (48 文字)</td>
        <td><code>Managed-CachingDisabled</code>、<code>Authorization</code>・<code>X-Twilio-Signature</code>・<code>Sec-WebSocket-*</code>・全クエリを転送。</td>
      </tr>
      <tr>
        <td><code>bridge</code> (Colab) → CloudFront</td>
        <td class="mono">WSS :443 (外向き)</td>
        <td><code>Authorization: Bearer &lt;BRIDGE_TOKEN&gt;</code></td>
        <td><code>WS /bridge</code>。常時 <code>POOL_SIZE=2</code> 本の待機接続を維持 (<code>heartbeat=20s</code>)。割当後は JSON 透過中継。</td>
      </tr>
      <tr>
        <td><code>bridge</code> ⇔ <code>livekit</code> (Colab 内)</td>
        <td class="mono">127.0.0.1 :7880 / :7881,:7882</td>
        <td>VM 内生成 LiveKit JWT (TTL 6 時間)</td>
        <td>Room 作成/削除・Agent Dispatch、WebRTC 8 kHz mono int16 音声トラック、Reliable Data (<code>phone.clear</code>)。</td>
      </tr>
      <tr>
        <td><code>agent</code> ⇔ <code>livekit</code> (Colab 内)</td>
        <td class="mono">127.0.0.1 :7880 / :7881,:7882</td>
        <td>VM 内生成 <code>LIVEKIT_KEYS</code></td>
        <td>明示ディスパッチ (<code>phone-agent</code>) ジョブ受信、上り/下り音声ストリーム、状態遷移監視。</td>
      </tr>
      <tr>
        <td><code>agent</code> → <code>gateway</code> → Ollama</td>
        <td class="mono">HTTP 127.0.0.1 :8000 → :11434</td>
        <td>VM 内生成 <code>Bearer &lt;MODELS_API_KEY&gt;</code></td>
        <td>OpenAI 互換 API (STT WAV→JSON、LLM SSE ストリーム、TTS JSON→24 kHz WAV)。往復遅延 0 ms。</td>
      </tr>
    </tbody>
  </table>
</div>

<h2><span class="secno">2.2</span>多層防御・秘密情報最小化および認証境界</h2>
<p>
  外部公開面は CloudFront の 1 点のみに集約されている。<code>pva-relay</code> のセキュリティグループは AWS マネージドプレフィックスリスト <code>com.amazonaws.global.cloudfront.origin-facing</code> からの TCP 80 番のみを許可し、<code>OriginSecretMiddleware</code> が 48 文字の <code>X-Origin-Secret</code> ヘッダーを定数時間検証することで直接アクセスおよび他者 CloudFront 経由の侵入を遮断する。運用操作は SSM Session Manager のみとし、SSH ポートは一切開放しない。
</p>
<p>
  秘密情報の配置も最終構成で大幅に最小化された。LiveKit 鍵 (<code>LIVEKIT_API_KEY</code> / <code>LIVEKIT_API_SECRET</code>) と <code>MODELS_API_KEY</code> は Colab VM 内部でしか使われないため、<code>remote_serve.py</code> が起動のたびに <code>secrets.token_urlsafe(32)</code> (43 文字) で動的生成し、VM の外へ一切持ち出さない。したがって AWS 側 SSM Parameter Store は <code>/phone-voice-agent/relay/</code> の単一パスに統合され (<code>ORIGIN_SECRET</code>, <code>RELAY_PUBLIC_URL</code>, <code>BRIDGE_TOKEN</code>, <code>BROWSER_KEY</code>, <code>TWILIO_AUTH_TOKEN</code>)、Colab VM へアップロードする秘密も通常稼働時は <code>BRIDGE_TOKEN</code> の 1 個のみ (E2E 実行時のみ署名用の <code>TWILIO_AUTH_TOKEN</code> を追加) となった。IAM ロール作成は引き続き権限境界 <code>pva-boundary</code> (<code>infra/iam/pva-boundary.json</code>) で制限している。
</p>

<!-- ============================ SECTION 3 ============================ -->
<h1><span class="secno">3.</span>コンポーネント内部設計と処理詳細</h1>

<h2><span class="secno">3.1</span>WebSocket 中継およびブラウザ通話配信 (<code>relay/</code>)</h2>
<p>
  <code>relay</code> (<code>relay/app/main.py</code>, <code>pool.py</code>, <code>twilio_signature.py</code>) は、Twilio の電話通話 (<code>/twiml</code>, <code>/twilio</code>) とブラウザ通話 (<code>/browser/</code>, <code>/browser/ws</code>) の双方を受け付け、共通の <code>relay_call()</code> および <code>BridgePool</code> によって Colab 上の待機 <code>bridge</code> へ 1 対 1 で透過中継する。内部構造を図 2 に示す。
</p>

<figure>
  <div class="fig-frame">
    {fig_relay_internals()}
  </div>
  <figcaption><b>図 2:</b> <code>relay</code> 内部構造。電話 (<code>/twilio</code>) とブラウザ (<code>/browser/ws</code>) はそれぞれ固有の認証・境界検証を経たのち、共通の <code>relay_call()</code> と単一所有権 FIFO <code>BridgePool</code> へ合流して <code>bridge</code> と対向束縛される。</figcaption>
</figure>

<h3>オリジン検証・Twilio 署名検証およびブラウザ認証境界</h3>
<ul>
  <li><b>ASGI オリジン検証:</b> <code>OriginSecretMiddleware</code> は <code>/healthz</code> を除く全 HTTP/WS リクエストの <code>x-origin-secret</code> を <code>hmac.compare_digest</code> で検証し、不一致時は HTTP 403 または WS クローズコード 1008 で拒否する。</li>
  <li><b>Twilio 署名検証:</b> <code>POST /twiml</code> と <code>WS /twilio</code> に対し、<code>RELAY_PUBLIC_URL</code> から再構成した外部 URL <i>U</i><sub>pub</sub> を用いて式 (1) の HMAC-SHA1 署名を検証する。</li>
  <li><b>ブラウザ通話のゼロ外部依存配信と認証境界:</b> <code>_Page(StaticFiles)</code> が <code>/browser/</code> 配下に通話 UI を配信し、<code>default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; require-trusted-types-for 'script'</code> の厳格 CSP と <code>Permissions-Policy: camera=(), geolocation=(), microphone=(self)</code> を付与する (外部フォント・外部スクリプト読込は 0 件)。<code>WS /browser/ws</code> は <code>BROWSER_KEY</code> 未設定なら即 1008 拒否し、接続受理後 <code>BROWSER_AUTH_TIMEOUT_S = 5.0</code> 秒以内に先頭メッセージ <code>{"event":"auth","key":"..."}</code> を定数時間検証する (URL やヘッダーにキーを載せないためアクセスログへ残らない)。認証成功時のみ <code>_browser_start()</code> が <code>callSid = "browser-&lt;uuid&gt;"</code>・<code>streamSid = "MZ&lt;uuid&gt;"</code> の <code>start</code> イベントをサーバー側で生成して <code>bridge</code> とブラウザ双方へ渡し、以降ブラウザからは <code>MAX_BROWSER_MESSAGE_CHARS = 1024</code> 文字以内の <code>media</code> および <code>stop</code> イベントのみを通過させる。認証失敗は WS <code>1008</code> (待機 <code>bridge</code> を消費しない)、待機枯渇は WS <code>1013</code> で閉じる。</li>
</ul>

<div class="eq-row">
  <div class="eq-body">
    <i>S</i><sub>expected</sub> = Base64( HMAC-SHA1( <i>K</i><sub>auth</sub>, &nbsp; <i>U</i><sub>pub</sub> &#x2225; &#x2225;<sub>(<i>k</i>,<i>v</i>) &isin; sort(<i>P</i>)</sub> (<i>k</i> &#x2225; <i>v</i>) ) )
  </div>
  <div class="eq-num">(1)</div>
</div>

<h3>単一所有権 FIFO プール (<code>BridgePool</code>) と相互束縛</h3>
<p>
  <code>BridgePool</code> (<code>relay/app/pool.py</code>) は待機接続 <code>_idle: deque[IdleBridge]</code> と待機者 <code>_waiters: deque[Future[IdleBridge]]</code> を単独所有する。Twilio ハンドラは <code>event == "start"</code> 到達まで最大 <code>MAX_MESSAGES_BEFORE_START = 8</code> 件を <code>pending</code> に緩衝してから <code>relay_call()</code> へ渡す。<code>relay_call()</code> は <code>pool.acquire(5.0)</code> で <code>IdleBridge</code> を 1 本取り出し、<code>bridge.peer.set_result(caller)</code> で双方向束縛を確立したのち、<code>opening</code> (<code>connected</code>, <code>start</code>) に続けて後続フレームを無加工で転送する。双方ハンドラの <code>finally</code> 節で <code>pool.discard()</code> と対向クローズを行うため、1 接続 = 1 通話の対称終了が保証される。
</p>

<h2><span class="secno">3.2</span>ブラウザ通話クライアント (<code>relay/app/static/</code>)</h2>
<p>
  ブラウザ側クライアントは外部ライブラリや LiveKit SDK を一切用いず、純粋な Web Audio API (AudioWorklet)・WebSocket・純粋関数状態機械で構成した。内部の音声処理パイプラインおよび状態遷移を図 3 に示す。
</p>

<figure>
  <div class="fig-frame">
    {fig_browser_pipeline()}
  </div>
  <figcaption><b>図 3:</b> ブラウザ通話クライアント (<code>audio.js</code>, <code>phone-worklet.js</code>, <code>call.js</code>, <code>app.js</code>) の AudioWorklet 音声パイプラインおよび純粋状態機械。上下双方向に 2 段の 3,400 Hz ローパスフィルタを挿入し、電話回線と同等の 8 kHz μ-law 20 ms ケイデンスを実現する。</figcaption>
</figure>

<ul>
  <li><b>上り音声スレッド (<code>Mic</code> AudioWorklet):</b> <code>getUserMedia</code> でエコーキャンセル (AEC)・ノイズ抑制 (NS)・自動利得制御 (AGC) を有効化してマイク音声を取得し、2 段直列の <code>BiquadFilterNode</code> (ローパス 3,400 Hz) で折り返し雑音 (aliasing) を抑えたのち <code>Mic</code> Worklet へ渡す。<code>Resampler</code> (線形補間) がデバイスのサンプルレート (通常 48 kHz) から 8,000 Hz へダウンサンプリングし、<code>audio.js</code> の <code>ulawEncode()</code> (CPython <code>audioop</code> および <code>bridge</code> とビット完全一致) で 160 バイト (20 ms) 単位に詰めて <code>postMessage</code> 転送する。ミュート時は音声トラックを無効化して無音フレームを送り続け、電話回線と同様にストリームを維持する。</li>
  <li><b>下り音声スレッド (<code>Speaker</code> AudioWorklet) とジッタバッファ:</b> 受信した <code>media</code> の μ-law バイト列を <code>JitterBuffer</code> (プリバッファ <code>PREBUFFER_SAMPLES = 800</code> [100 ms]、上限 <code>MAX_BUFFER_SAMPLES = 8000</code> [1.0 s]、超過時は最古サンプルを破棄) へ蓄積し、線形補間アップサンプリングと 2 段 3,400 Hz ローパスフィルタを経て再生する。割り込み時の <code>clear</code> イベント受信時は <code>buffer.clear()</code> で未再生キューを即座に空にする。同時に 50 ms ごとに RMS を算出してメインスレッドへ通知し、<code>RMS &gt; 0.01</code> かつ 1,000 ms のホールド時間で「エージェントが話しています」表示とオーブ音量連動を駆動する。</li>
  <li><b>純粋状態機械 (<code>call.js</code>):</b> <code>reduce(state, event)</code> が <code>idle → connecting(mic|relay) → in-call(muted, agentAudible, since) → ended(user|agent) | error(mic-denied | mic-unavailable | wrong-key | no-bridge | network)</code> を純粋に管理し、WS クローズコード <code>1008 → wrong-key</code>、<code>1013 → no-bridge</code> へ写像する。認証成功時のみ接続キーをタブ内 <code>sessionStorage</code> に記憶し、認証失敗時は即時削除してキー入力欄へフォーカスと <code>aria-invalid="true"</code> を設定する。レスポンシブ設計は 320 px 幅の狭小画面にも収まるよう検証済みである。</li>
</ul>

<h2><span class="secno">3.3</span>音声プロトコル変換ブリッジと予行通話 (<code>voice-infra/bridge/</code>)</h2>
<p>
  <code>bridge</code> は Colab VM 内で起動し、<code>relay</code> との外向き WSS 待機接続と <code>127.0.0.1:7880</code> の LiveKit WebRTC セッションを橋渡しする。内部処理パイプラインを図 4 に示す。
</p>

<figure>
  <div class="fig-frame">
    {fig_bridge_pipeline()}
  </div>
  <figcaption><b>図 4:</b> <code>bridge</code> の起動時予行通話 (<code>warmup.py</code>)、上り／下り音声処理パイプライン、および <code>CallSession</code> 4 状態遷移。<code>Outbound.run</code> が仮想再生ヘッドで先行送出を最大 60 ms に制限し、割り込み時は世代カウンタ <code>_generation</code> で旧フレームを排他棄却する。</figcaption>
</figure>

<ul>
  <li><b>起動時予行通話 (<code>bridge/warmup.py</code>):</b> 新規起動した <code>bridge</code> プロセスは初回参加時に WebRTC 初期化コストを払い、<code>agent</code> 側でも初回応答時の遅延 import が重なるため、初回通話のみ挨拶到達が約 2 秒遅延し <code>JOINING</code> 中に 57 フレーム (1.14 秒) の音声が破棄される事象が発生した。そこで <code>__main__.py</code> が待機プール開始前に <code>warm_up()</code> を 1 回だけ実行し、<code>warmup-&lt;uuid&gt;</code> ルームへ接続してエージェントの挨拶音声ピーク (<code>max(|x|) &gt; 1000</code>) を確認してから切断する仕組みを導入した。これにより本番 1 通話目から 2 通話目以降と同等の応答速度となる。</li>
  <li><b>待機プールと境界パース (<code>pool.py</code>, <code>events.py</code>):</b> <code>POOL_SIZE = 2</code> 本の <code>_keep_one_idle()</code> タスクが <code>heartbeat=20</code> 秒・指数バックオフ (0.5→10.0 秒) で <code>wss://&lt;CloudFront&gt;/bridge</code> を維持する。先頭テキスト受信時に通話タスク <code>_serve_call()</code> を切り離して即座に新規待機接続を補充する。受信 JSON は境界でタグ付き共用体 <code>Connected | Start | Media | Mark | Dtmf | Stop</code> へパースし、<code>Start</code> のフォーマット (<code>audio/x-mulaw</code>, 8000 Hz, 1 ch) と <code>Media</code> の Base64 妥当性を厳格検証する。</li>
  <li><b>G.711 μ-law LUT コーデック (<code>ulaw.py</code>):</b> Python 3.13 での <code>audioop</code> 削除に備え、256 要素復号 LUT <code>_DECODE</code> と 65,536 要素符号化 LUT <code>_ENCODE</code> (バイアス <i>B</i> = <code>0x84</code>、クリップ <i>C</i> = 8159、8 区間折れ線) を NumPy 純関数で実装した (式 2)。全 65,536 標本値について CPython 3.12 <code>audioop</code> とのビット完全一致を単体テストで保証している。</li>
  <li><b>状態機械・LiveKit 接続順序およびペーシング (<code>call.py</code>, <code>livekit_leg.py</code>, <code>outbound.py</code>):</b> <code>CallSession</code> は <code>AWAITING_START → JOINING → ACTIVE → ENDED</code> を遷移し、<code>JOINING</code> 中の上り音声は破棄計数する。<code>livekit_leg.join()</code> は Room <code>call-&lt;CallSid&gt;</code> 作成 → <code>caller-&lt;CallSid&gt;</code> 接続 → <code>AudioSource(8000, 1)</code> 公開完了の<b>後に</b> <code>agent_dispatch.create_dispatch()</code> を実行し、挨拶の未購読欠落を防ぐ。下り音声は <code>Rechunker</code> で厳密 160 サンプル (20 ms) へ再分割し、<code>Outbound.run()</code> が仮想再生ヘッド <i>t</i><sub>playhead</sub> と先行上限 <i>L</i> = 60 ms による式 (3) で均等ペーシング送出する。<code>phone.clear</code> 受信時は <code>Outbound.clear()</code> がキュー破棄と世代カウンタ <code>_generation += 1</code> を原子的に行い、旧世代フレームの送出を抑止して即座に <code>clear</code> を送出する。</li>
</ul>

<div class="eq-row">
  <div class="eq-body">
    <i>x</i><sub>dec</sub>(<i>u</i>) = (&minus;1)<sup><i>s</i></sup> &middot; ( ((<i>m</i> &ll; 3) + <i>B</i>) &ll; <i>e</i> &minus; <i>B</i> ), &nbsp;&nbsp;
    <i>u&#x0303;</i> = &#x007E;<i>u</i>, &nbsp; <i>s</i> = (<i>u&#x0303;</i> &amp; <code>0x80</code>) &gt; 0, &nbsp; <i>e</i> = (<i>u&#x0303;</i> &amp; <code>0x70</code>) &gg; 4, &nbsp; <i>m</i> = <i>u&#x0303;</i> &amp; <code>0x0F</code>
  </div>
  <div class="eq-num">(2)</div>
</div>

<div class="eq-row">
  <div class="eq-body">
    <i>t</i><sub>head</sub> = max(<i>t</i><sub>playhead</sub>, <i>t</i><sub>now</sub>), &nbsp;&nbsp;
    <i>t</i><sub>delay</sub> = max(0, &nbsp; <i>t</i><sub>head</sub> &minus; <i>L</i> &minus; <i>t</i><sub>now</sub>), &nbsp;&nbsp;
    <i>t</i><sub>playhead</sub> &larr; <i>t</i><sub>head</sub> + 0.020 s
  </div>
  <div class="eq-num">(3)</div>
</div>

<h2><span class="secno">3.4</span>LiveKit・カスケードエージェントおよび GPU 推論基盤</h2>
<p>
  Colab T4 VM 内で <code>livekit-server v1.13.11</code>・<code>agent</code> (<code>livekit-agents 1.9</code>)・<code>colab/gateway</code> (FastAPI) および Ollama <code>0.40.17</code> はすべて <code>127.0.0.1</code> で直結される。内部パイプラインを図 5 に示す。
</p>

<figure>
  <div class="fig-frame">
    {fig_agent_gateway()}
  </div>
  <figcaption><b>図 5:</b> Colab T4 VM 内部における <code>agent</code> カスケードパイプラインと <code>colab/gateway</code> GPU 推論アーキテクチャ。STT・LLM (SSE)・TTS の全 3 往復が <code>127.0.0.1</code> ループバックで完結するため外部ネットワーク往復遅延が 0 ms となる。</figcaption>
</figure>

<ul>
  <li><b>LiveKit サーバーと <code>agent</code> (<code>voice-infra/agent/</code>):</b> <code>livekit-server</code> は単一ノード (<code>port: 7880</code>, <code>tcp_port: 7881</code>, <code>udp_port: 7882</code>, <code>use_external_ip: false</code>, <code>empty_timeout: 30</code>, <code>departure_timeout: 10</code>) で稼働する。<code>agent</code> は <code>AgentServer(num_idle_processes=1)</code> の <code>prewarm</code> で Silero VAD を事前ロードし、<code>HF_HUB_OFFLINE=1</code> で外部通信を遮断する。セッション開始時に <code>openai.STT(language="ja")</code>・<code>openai.LLM</code>・<code>openai.TTS(response_format="wav")</code>・<code>silero.VAD</code>・<code>TurnHandlingOptions</code> (<code>interruption={"mode": "vad"}</code>, <code>turn_detection=MultilingualModel()</code>) を構築し固定挨拶を再生する。割り込み判定 <code>signal_barge_in()</code> は <code>agent_state_changed</code> イベントで <code>ev.old_state == "speaking" and session.user_state == "speaking"</code> の瞬間のみ <code>topic="phone.clear"</code> の Reliable Data を発行し、自然な発話終了と明確に分離する。</li>
  <li><b>モデルゲートウェイと GPU 推論 (<code>colab/gateway/</code>):</b> <code>gateway/app.py</code> は <code>SpeechToText</code> / <code>TextToSpeech</code> プロトコルで推論器を差し込み、モデル別 <code>asyncio.Lock</code> と <code>asyncio.to_thread()</code> で GPU 呼び出しを直列化しつつイベントループをブロックしない。LLM はローカル Ollama (<code>127.0.0.1:11434</code>, <code>OLLAMA_KEEP_ALIVE=-1</code>, <code>OLLAMA_NUM_PARALLEL=1</code>, <code>OLLAMA_CONTEXT_LENGTH=4096</code>) へ SSE を 1 行ずつ中継し、初回トークン時刻 (<code>first_token_s</code>) を直近 500 件のインメモリ循環ログ <code>RequestLog</code> へ記録する (ディスク非永続化)。起動スクリプト <code>start.py</code> は Hugging Face リビジョン固定 (<code>safetensors</code>/CTranslate2/GGUF 限定、<code>pytorch_model.bin</code> 除外) で <code>faster-whisper large-v3-turbo</code> (fp16, <code>beam_size=5</code>, <code>vad_filter=False</code>) と <code>Style-Bert-VITS2 JP-Extra koharune-ami</code> (DeBERTa を明示的に fp32 変換、<code>soxr.resample</code> で 24 kHz 統一) を読み込み、漸増 4 往復会話の LLM ウォームアップと <code>CUDA_CACHE_PATH</code> 保存で CUDA JIT 停滞を事前に解消する。</li>
</ul>

<!-- ============================ SECTION 4 ============================ -->
<h1><span class="secno">4.</span>主要処理シーケンスとデータフロー</h1>

<h2><span class="secno">4.1</span>着信確立〜初回挨拶送出シーケンス</h2>
<p>
  Twilio 電話着信およびブラウザ通話の双方について、接続確立から <code>relay</code> の待機プール割当、Colab VM 内での LiveKit ルーム生成・明示ディスパッチを経て初回挨拶音声が発信者へ届くまでのシーケンスを図 6 に示す。
</p>

<figure>
  <div class="fig-frame">
    {fig_seq_call_setup()}
  </div>
  <figcaption><b>図 6:</b> 着信確立〜初回挨拶送出シーケンス図。事前状態として <code>bridge</code> は予行通話 (<code>warmup</code>) を済ませた待機 WSS を 2 本維持しており、電話・ブラウザのいずれも同一の待機割当・トラック公開後ディスパッチ経路で処理される。</figcaption>
</figure>

<p>
  電話経路では Twilio が <code>POST /twiml</code> で Stream URL を取得して <code>WS /twilio</code> へ <code>connected</code>・<code>start</code> を送出し、ブラウザ経路では <code>WS /browser/ws</code> の先頭 <code>auth</code> 検証後に <code>relay</code> が <code>start</code> を代理生成してブラウザと <code>bridge</code> 双方へ渡す。ステップ 3' で <code>bridge</code> は通話分離と同時に補充用待機 WSS を再接続するため、連続・同時着信でも待機プールが減耗しない。またステップ 5〜6 で <code>AudioSource(8000, 1)</code> 公開完了後に <code>create_dispatch</code> を実行することで、挨拶冒頭の欠落を防いでいる。
</p>

<h2><span class="secno">4.2</span>発話応答カスケード・割り込み制御・終話シーケンス</h2>
<p>
  通話確立後の通常ターンにおける音声フォーマット変換連鎖、割り込み (barge-in) 発生時の <code>clear</code> 伝播、および終話クリーンアップのシーケンスを図 7 に示す。
</p>

<figure>
  <div class="fig-frame">
    {fig_seq_turn_bargein()}
  </div>
  <figcaption><b>図 7:</b> 発話応答カスケード (フェーズ A)、割り込み制御 (フェーズ B)、および終話クリーンアップ (フェーズ C) のシーケンス図。最終構成では STT・LLM・TTS の 3 往復が Colab 内 <code>127.0.0.1</code> で完結し、割り込み時の <code>clear</code> は電話側キューとブラウザ <code>JitterBuffer</code> の双方を即時消去する。</figcaption>
</figure>

<p>
  フェーズ A では、発信者の 8 kHz μ-law (160 B / 20 ms) が <code>relay</code> を透過して Colab の <code>bridge</code> へ届き、LUT 復号された 8 kHz int16 PCM が LiveKit 経由で <code>agent</code> へ渡る。Silero VAD の無音 0.55 秒検出を契機に、<code>agent</code> は <code>127.0.0.1:8000</code> の <code>gateway</code> へ STT → Multilingual EOU 判定 → LLM SSE ストリーミング → 文単位 TTS (24 kHz WAV) を実行する。返却音声は LiveKit <code>AudioStream</code> で 8 kHz int16 へダウンサンプリングされ、<code>Rechunker</code> と <code>Outbound</code> 20 ms ペーシングを経て μ-law 返送される。フェーズ B では再生中の利用者発話 (<code>min_interruption_duration</code> 0.5 秒) で <code>signal_barge_in</code> が <code>phone.clear</code> を発行し、<code>Outbound.clear()</code> の世代更新と Twilio/ブラウザへの <code>clear</code> 送出により残響なく応答を打ち切る。フェーズ C の <code>stop</code> 受信時は <code>delete_room</code> と対向 WS クローズにより全リソースが解放され、<code>idle_bridges</code> が 2 に戻る。
</p>

<!-- ============================ SECTION 5 ============================ -->
<h1><span class="secno">5.</span>運用自動化基盤 (Colab 完結・AWS Terraform)</h1>

<h2><span class="secno">5.1</span>Colab ヘッドレス 5 段階起動と二重 TTL 回収 (<code>colab/ops/</code>)</h2>
<p>
  <code>colab/ops/ops.py</code> は公式 CLI (<code>google-colab-cli 0.8.0</code>) を用いてブラウザ操作なしで T4 VM の確保から全音声基盤の起動・E2E・停止までを冪等に実行する。状態は <code>colab sessions</code> の一覧有無 (<code>listed</code>)、AWS <code>relay</code> の <code>/healthz</code> における <code>idle_bridges &gt; 0</code> (<code>healthy</code>)、および <code>fcntl.flock</code> 排他ロックを持つローカル <code>holder</code> のフェーズから純粋関数 <code>derive_state()</code> で 6 状態 (<code>absent</code>, <code>creating</code>, <code>provisioning</code>, <code>serving</code>, <code>stopping</code>, <code>stranded</code>) に一意決定する (表 5、図 8)。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 5:</b> <code>lifecycle.derive_state(listed, healthy, holder)</code> 状態導出真理値表 (最終構成)</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:18%;"><code>holder</code> フェーズ</th>
        <th style="width:13%;"><code>listed</code></th>
        <th style="width:17%;"><code>healthy</code> (idle&gt;0)</th>
        <th style="width:16%;">導出状態</th>
        <th style="width:36%;">意味および <code>ops.py up</code> の動作</th>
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
        <td>稼働中 VM が <code>relay</code> へ待機接続済み。<code>PUBLIC_URL</code> を出力し終了。</td>
      </tr>
      <tr>
        <td class="mono">None</td>
        <td class="mono">True</td>
        <td class="mono">False</td>
        <td class="mono">stranded</td>
        <td>孤立 VM (holder 墜落後等)。<code>colab stop</code> 後に再作成する。</td>
      </tr>
      <tr>
        <td class="mono">CREATING</td>
        <td class="mono">False / True</td>
        <td class="mono">—</td>
        <td class="mono">creating / provisioning</td>
        <td><code>colab new</code>・<code>git archive</code>・秘密アップロード実行中。</td>
      </tr>
      <tr>
        <td class="mono">HOLDING</td>
        <td class="mono">True</td>
        <td class="mono">False / True</td>
        <td class="mono">provisioning / serving</td>
        <td><code>remote_serve.py</code> 5 段階起動中、または待機接続確立・配信中。</td>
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
  <figcaption><b>図 8:</b> Colab ランタイムの 6 状態遷移、<code>remote_serve.py</code> の 5 段階起動シーケンス (合計約 411 秒)、および二重 TTL 自律回収・秘密保護アーキテクチャ。</figcaption>
</figure>

<p>
  <code>remote_serve.py</code> は <code>git archive HEAD</code> (<code>colab/gateway</code>, <code>voice-infra/agent</code>, <code>voice-infra/bridge</code>, <code>voice-infra/livekit.yaml</code>, <code>tools</code>) を展開し、(1) Ollama・<code>uv</code>・<code>livekit-server v1.13.11</code> (SHA-256 検証) および各 <code>uv sync</code> と turn-detector 重み導入 (170 秒)、(2) <code>gateway</code> 起動・ウォームアップ (220 秒)、(3) <code>livekit-server</code> (2 秒)、(4) <code>agent</code> LiveKit 登録待機 (12 秒)、(5) <code>bridge</code> 予行通話 + 待機プール確立 (7 秒) を順次実行する。課金暴走防止のため、既定 TTL 120 分到達時の <code>teardown()</code> (<code>bridge</code> 先行強制終了 → <code>runtime.unassign()</code>) に加え、独立プロセス <code>REAPER</code> が <code>deadline + 15s</code> に <code>TBE_RUNTIME_ADDR/unassign</code> を直接叩く二重回収を備える。また <code>ops.py down</code> は停止後の旧 VM が 1〜2 分間 bridge 接続を保持し続ける現象に対処するため、<code>colab sessions</code> 消滅に加えて <code>relay /healthz</code> の <code>idle_bridges == 0</code> 確認まで待機する。秘密漏洩検査 <code>check-log</code> はアップロード秘密だけでなく、VM 生成鍵の SHA-256 フィンガープリントとログ内全 43 文字トークン候補を照合して漏洩 0 件を自動検証する。
</p>

<h2><span class="secno">5.2</span>AWS 単一中継 Terraform と冪等デプロイ (<code>infra/</code>)</h2>
<p>
  AWS インフラは版固定コンテナ (<code>hashicorp/terraform:1.17.2</code>, AWS provider <code>6.73.0</code>, random <code>3.9.1</code>) により全 24 リソース (VPC・公開サブネット・IGW・ルート・SG 10、IAM 4、EC2・起動状態 2、CloudFront 2、S3 4、SSM 2、<code>random_password</code> 1) を管理する。Terraform state は Git リポジトリで管理し、<code>infra/ops/stack.sh</code> が <code>apply</code> 前後に自動でリベースおよび commit/push を行う。
</p>
<ul>
  <li><b>Elastic IP 非使用でのオリジン自動追従:</b> <code>aws_ec2_instance_state.relay</code> の電源状態は変数 <code>var.power</code> (<code>"on"</code> / <code>"off"</code>) で制御する。パブリック IP は ForceNew 再作成を避けるためサブネットの <code>map_public_ip_on_launch = true</code> で付与し、<code>power = "on"</code> 時は <code>data.aws_instance.relay[0].public_dns</code> が apply 時に最新 DNS 名を読み取って CloudFront オリジンを 1 回の apply で更新する。<code>power = "off"</code> 時は自アカウントの非公開 S3 バケットへオリジンを切り替えて 403 を返させ、解放済み IP の再利用先へ <code>X-Origin-Secret</code> が送出されることを防ぐ。</li>
  <li><b>SSM 冪等デプロイと古い秘密の自動掃除:</b> <code>stack.sh secrets</code> は <code>BRIDGE_TOKEN</code>・<code>BROWSER_KEY</code> (未設定時自動生成) と <code>TWILIO_AUTH_TOKEN</code> を <code>/phone-voice-agent/relay/</code> へ投入し、同パス外に残った不要な旧パラメーターを自動削除する。<code>stack.sh up</code> は <code>HEAD</code> のリリース対象 (<code>relay</code>, <code>infra/ops</code>, <code>infra/relay</code>, <code>bootstrap.sh</code>) を S3 (7 日自動失効) へ配置し、SSM <code>AWS-RunShellScript</code> で <code>remote-deploy.sh</code> を実行して <code>.env</code> (権限 <code>0600</code>、仮値残存時は停止) 展開・Compose 起動・<code>/healthz</code> 正常応答確認を行う。</li>
</ul>

<!-- ============================ SECTION 6 ============================ -->
<h1><span class="secno">6.</span>評価基準および性能指標体系</h1>
<p>
  音声対話システムは単なる機能動作 (通話がつながるか) だけでは実用品質を判断できず、<b>応答遅延とリアルタイム性</b>、<b>認識・生成・合成のモデル品質</b>、<b>割り込み・終話・認証を含む機能信頼性</b>、および<b>計算資源収容性・運用経済性</b>の 4 軸で定量評価する必要がある。本章では本プロジェクトで採用した評価指標の定義、業界一般の参照水準、および自動合否判定の厳密な基準値を整理する。
</p>

<h2><span class="secno">6.1</span>応答遅延・リアルタイム性・音声明瞭性指標</h2>

<h3>有声フレーム判定基準 (RMS 閾値)</h3>
<p>
  電話回線 (および本システムの <code>bridge</code> とブラウザ <code>Mic</code> Worklet) は、無音区間であっても 20 ms ごとに無音 μ-law フレームを送出し続ける。したがって受信 <code>media</code> パケットの有無や個数だけでは「実際に音声が届いたか」を判定できない。本プロジェクトでは 1 フレーム (<i>N</i> = 160 サンプル) の μ-law を 16-bit リニア PCM 標本列 <i>x</i><sub>1</sub>, ..., <i>x</i><sub><i>N</i></sub> へ復号し、式 (4) の実効値 (RMS) が 300 を超えるフレームを「有声フレーム」と定義した (<code>tools/fake_twilio/client.py</code>, <code>tools/browser_e2e/e2e.py</code> で共通)。また起動時予行通話 (<code>warmup.py</code>) は初回音声到達の軽量判定としてピーク値 max<sub><i>i</i></sub>|<i>x</i><sub><i>i</i></sub>| &gt; 1000 を用いる。
</p>

<div class="eq-row">
  <div class="eq-body">
    RMS(<i>x</i>) = &radic;( (1 / <i>N</i>) &sum;<sub><i>i</i>=1</sub><sup><i>N</i></sup> <i>x</i><sub><i>i</i></sub><sup>2</sup> ) &gt; 300 &nbsp;&nbsp; (<i>N</i> = 160, 16-bit signed PCM)
  </div>
  <div class="eq-num">(4)</div>
</div>

<h3>応答遅延 7 区間分解・送出ケイデンス・TTS RTF</h3>
<p>
  発話終了からエージェントの初回応答有声フレーム到達までの総ターン応答遅延 <i>T</i><sub>reply</sub> は、ボトルネックを特定するため <code>gateway</code> 内部の単調時計記録と通話クライアント側時刻から式 (5) の 7 区間へ分解する。さらに音声ストリームの定常送出精度を式 (6) のフレーム送出ケイデンス比 <i>R</i><sub>cadence</sub>、TTS の推論余裕度を式 (7) のリアルタイム係数 RTF で評価する。
</p>

<div class="eq-row">
  <div class="eq-body">
    <i>T</i><sub>reply</sub> = <i>T</i><sub>VAD</sub> + <i>T</i><sub>STT</sub> + <i>T</i><sub>EOU</sub> + <i>T</i><sub>TTFT</sub> + <i>T</i><sub>sent</sub> + <i>T</i><sub>TTS</sub> + <i>T</i><sub>out</sub>
  </div>
  <div class="eq-num">(5)</div>
</div>

<div class="eq-row">
  <div class="eq-body">
    <i>R</i><sub>cadence</sub> = <i>N</i><sub>frames</sub> / ( &Delta;<i>t</i> / 0.020 + 1 ), &nbsp;&nbsp;&nbsp;&nbsp;
    RTF = <i>T</i><sub>synth</sub> / <i>D</i><sub>audio</sub>
  </div>
  <div class="eq-num">(6), (7)</div>
</div>

<p>
  表 6 に、応答遅延・リアルタイム性および音声モデル品質に関する全評価指標の定義、一般参照水準、および本プロジェクトの合否基準をまとめる。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 6:</b> 応答遅延・リアルタイム性・モデル品質の評価指標体系および基準値</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:15%;">評価軸</th>
        <th style="width:20%;">指標名</th>
        <th style="width:31%;">定義および計測方法</th>
        <th style="width:17%;">業界一般の参照水準</th>
        <th style="width:17%;">本プロジェクト基準</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td rowspan="5"><b>応答遅延・<br>リアルタイム性</b></td>
        <td>総ターン応答遅延 <i>T</i><sub>reply</sub></td>
        <td>発信者発話終了から応答の初回有声フレーム到達までの経過時間 (5 通話中央値)。</td>
        <td>人間対話 0.2–0.5 s<br>カスケード AI 1.5–3.0 s</td>
        <td>自動 E2E 上限 &le; 10.0 s<br>実用目標 &lt; 3.0 s</td>
      </tr>
      <tr>
        <td>挨拶到達遅延 <i>T</i><sub>greet</sub></td>
        <td><code>start</code> 送信から挨拶の有声フレーム累計 1.0 秒 (50 フレーム) 到達までの時間。</td>
        <td>着信応答 &lt; 3–5 s</td>
        <td>&le; 5.0 s 以内に累計 1.0 s 以上の有声到達</td>
      </tr>
      <tr>
        <td>割り込み停止遅延 <i>T</i><sub>clear</sub></td>
        <td>エージェント発話中の利用者発話開始から <code>clear</code> イベント到達までの時間。</td>
        <td>違和感抑制 &lt; 1.0–1.5 s (VAD 0.5 s 含む)</td>
        <td>&le; 5.0 s 以内到達 かつ 自然終了時誤 <code>clear</code> 0 回</td>
      </tr>
      <tr>
        <td>フレーム送出ケイデンス <i>R</i><sub>cadence</sub></td>
        <td>通話全区間の送出フレーム数と理想 20 ms/frame 数の比、およびフレーム長一致。</td>
        <td>PSTN / Media Streams 規定 20 ms 厳守 (160 B)</td>
        <td>0.97 &le; <i>R</i><sub>cadence</sub> &le; 1.03 かつ 全フレーム 160 B</td>
      </tr>
      <tr>
        <td>下り送出間隔・先行上限</td>
        <td><code>bridge</code> <code>Outbound</code> の送出間隔中央値と仮想再生ヘッド先行上限 <i>L</i>。</td>
        <td>ジッタ &lt; 20 ms、割り込み残響最小化</td>
        <td>間隔 20.0 ms 近傍、先行上限 <i>L</i> = 60 ms</td>
      </tr>
      <tr>
        <td rowspan="5"><b>音声認識・<br>言語・合成品質</b></td>
        <td>STT 文字誤り率 (CER) / かな CER</td>
        <td>8 kHz μ-law 通過後 39 発話の青空文庫正解比。かな CER は <code>pyopenjtalk</code> 読み比較 (漢字揺れ除外)。</td>
        <td>電話狭帯域日本語 かな CER &lt; 10% 良好</td>
        <td>候補間最小のモデルを採用、E2E 期待語「大男」100% 検出</td>
      </tr>
      <tr>
        <td>LLM TTFT / 第 1 文時間</td>
        <td>要求送信から初回トークン到達 (TTFT) および初回句点・疑問符出現までの時間。</td>
        <td>第 1 文 &lt; 0.3–0.5 s で TTS 先行開始</td>
        <td>ウォームアップにより初回通話スパイク排除</td>
      </tr>
      <tr>
        <td>LLM 応答長・言語純度</td>
        <td>電話応対 24 応答の文字数中央値、他言語混入・冗長定型句の発生件数。</td>
        <td>電話応答 1–2 文 (20–50 字)、言語混入 0%</td>
        <td>他言語混入 0 件かつ簡潔な日本語敬語</td>
      </tr>
      <tr>
        <td>TTS 電話通過後かな CER</td>
        <td>合成音声を 8 kHz μ-law 往復させ採用 STT で再書起しした際のかな CER。</td>
        <td>狭帯域劣化後 かな CER &lt; 5%</td>
        <td>明瞭性最優先 (候補比較で 0.0% を選定)</td>
      </tr>
      <tr>
        <td>TTS リアルタイム係数 (RTF)</td>
        <td>合成時間 / 生成音声長。1.0 未満で実時間再生に追随可能。</td>
        <td>RTF &lt; 0.2 (対話用途)</td>
        <td>1 文合成 &lt; 0.3 s (RTF &lt; 0.1 目標)</td>
      </tr>
    </tbody>
  </table>
  <div class="tbl-note">注: 参考として ITU-T G.114 は音声通話の片道伝送遅延について 150 ms 以内を良好、400 ms を許容上限とする。本システムはカスケード型 AI 推論を含むため、伝送遅延と推論・VAD 無音待ちを分けて管理する。</div>
</div>

<h2><span class="secno">6.2</span>自動 E2E 合否基準・信頼性およびリソース指標</h2>
<p>
  機能信頼性・セキュリティ・リソース収容性については、人の主観に依存しない自動判定スクリプト (<code>tools/e2e.py</code>, <code>tools/browser_e2e/e2e.py</code>, <code>colab/ops/ops.py check-log</code>) によって表 7 の合否基準を機械的に検証する体系を整備した。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 7:</b> 自動 E2E 合否基準・セキュリティ・リソースおよび運用経済性の評価基準</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:18%;">評価カテゴリ</th>
        <th style="width:22%;">検査項目 / 指標</th>
        <th style="width:60%;">自動合否条件および許容基準</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><b>電話 E2E<br>(<code>tools/e2e.py</code>)</b></td>
        <td>5 条件 × 5 連続通話</td>
        <td>(1) <code>/twiml</code> が正規 Stream URL XML を返却、(2) 5 秒以内に挨拶有声 1 秒以上、(3) 10 秒以内に応答到達かつ <code>/requests</code> に <code>STT→LLM→TTS</code> 順・LLM 入力引用・期待語「大男」を含む、(4) 挨拶中割り込みで <code>clear</code> 到達かつ割り込み応答の自然終了時 <code>clear</code> 0 回、(5) <code>stop</code> 後に LiveKit Room 削除 &amp; <code>idle_bridges == 2</code> 復帰。全通話全項目 PASS を必須とする。</td>
      </tr>
      <tr>
        <td><b>ブラウザ E2E<br>(<code>browser_e2e</code>)</b></td>
        <td>正常 7+1 条件 + 異常 3 系統</td>
        <td>正常系: (1) <code>start</code> 受信・<code>in-call</code> 遷移、(2) 5 秒以内挨拶有声 1 秒以上 + <code>speaking</code> UI、(3) 割り込み <code>clear</code>、(4) 10 秒以内応答 + 誤 <code>clear</code> 0、(5) ミュート 1 秒間の無音 &ge;40 フレーム維持、(6) ケイデンス 0.97–1.03 &amp; 160 B、(7) <code>stop</code> 送出 + <code>idle_bridges == 2</code> 復帰、(8) コンソールエラー 0 件。異常系: <code>wrong-key</code> (bridge 非消費・focus・<code>aria-invalid</code>)、<code>mic-denied</code>、<code>no-bridge</code>。</td>
      </tr>
      <tr>
        <td><b>セキュリティ・<br>秘密保護</b></td>
        <td>認証拒否・漏洩 0 件</td>
        <td>署名なし <code>/twiml</code> 403、<code>pva-relay</code> 直接アクセス遮断、停止時 CloudFront 403、<code>wrong-key</code> で WS 1008 &amp; bridge 非消費、<code>ops.py check-log</code> でアップロード秘密 + VM 生成鍵 SHA-256 のログ漏洩 0 件。</td>
      </tr>
      <tr>
        <td><b>リソース・<br>運用経済性</b></td>
        <td>収容余裕・自律回収・費用</td>
        <td>Colab T4 収容 (RAM &lt; 12.7 GB, VRAM &lt; 15 GB)、<code>down</code> / TTL 後の <code>colab sessions</code> 残存 0 件 &amp; <code>idle_bridges == 0</code>、AWS 停止中月額 &le; $1–2 クラス。</td>
      </tr>
    </tbody>
  </table>
</div>

<!-- ============================ SECTION 7 ============================ -->
<h1><span class="secno">7.</span>事前検証および最終本番構成の性能・評価結果</h1>

<h2><span class="secno">7.1</span>事前ローカル検証 (モック基準および実モデル選定実験)</h2>
<p>
  本番構築に先立ち、ローカル環境で 2 段階の基準計測とモデル選定実験を実施した。第一に、モックモデル (推論時間 0 秒) を用いたローカル E2E (<code>compose.local.yml</code>, 5 通話) では全 5 条件に合格し、総応答遅延中央値 <b>0.848 秒</b> (範囲 0.829–0.870 秒)、割り込み <code>clear</code> 中央値 <b>0.830 秒</b> (範囲 0.822–0.856 秒) を得た。この値は Silero VAD 無音待ち (既定 0.55 秒) と音声フレーム伝送による<b>パイプライン構造上の下限値</b>を与える。
</p>
<p>
  第二に、ローカル NVIDIA RTX 3060 (12 GB VRAM, fp16, ウォームアップ済み) 上で STT・LLM・TTS の候補モデルを同一入力条件で実測比較した (表 8〜10)。3 モデル同居時の VRAM ピークは Windows デスクトップ約 1.0 GB を含め 8,868 MiB (モデル実使用量約 7.8 GB) であり、12 GB 制約および Colab T4 15–16 GB 内に収まった。選定モデルによるローカル GPU E2E (10 通話) は 10/10 合格、総応答遅延中央値 <b>1.941 秒</b> (範囲 1.895–2.074 秒)、割り込み <code>clear</code> 中央値 <b>0.815 秒</b> (0.806–0.851 秒) であった。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 8:</b> 事前 STT モデル比較実験 (RTX 3060, LibriVox「グッド・バイ」39 発話・196 秒, 8 kHz μ-law 通過後)</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:30%;">モデル</th>
        <th class="num" style="width:7%;">beam</th>
        <th class="num" style="width:9%;">CER</th>
        <th class="num" style="width:11%;">かな CER</th>
        <th class="num" style="width:19%;">処理時間 中央値 (p90)</th>
        <th style="width:24%;">E2E 発話 (正解: 紋服の初老の大男は、文士。)</th>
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
</div>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 9:</b> 事前 LLM モデル比較実験 (RTX 3060, Ollama 0.40.17 Q4_K_M, 文脈長 4096, 各 24 応答)</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:24%;">モデル</th>
        <th class="num" style="width:10%;">VRAM</th>
        <th class="num" style="width:17%;">TTFT 中央値 (範囲)</th>
        <th class="num" style="width:11%;">第 1 文まで</th>
        <th class="num" style="width:9%;">文字数</th>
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
        <td>24 応答中 3 件で中国語や英単語が混入。</td>
      </tr>
      <tr class="highlight">
        <td class="mono">gemma3:4b (採用)</td>
        <td class="num">2.9 GB</td>
        <td class="num">0.049 s (0.046–0.052)</td>
        <td class="num">0.101 s</td>
        <td class="num">27.5 字</td>
        <td>敬語自然・簡潔・他言語混入なし。2 件で穴埋め残存、事実創作傾向あり。</td>
      </tr>
      <tr>
        <td class="mono">qwen3:4b-instruct-2507</td>
        <td class="num">3.2 GB</td>
        <td class="num">0.025 s (0.022–0.038)</td>
        <td class="num">0.075 s</td>
        <td class="num">77 字</td>
        <td>毎回定型句で始まり冗長。改行を含む。</td>
      </tr>
    </tbody>
  </table>
</div>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 10:</b> 事前 TTS モデル比較実験 (RTX 3060, 各 24 回合成, 8 kHz μ-law 往復後 <code>large-v3-turbo</code> 再書起し評価)</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:36%;">エンジン / 音声モデル</th>
        <th class="num" style="width:20%;">合成時間 中央値 (範囲)</th>
        <th class="num" style="width:8%;">RTF</th>
        <th class="num" style="width:10%;">かな CER</th>
        <th style="width:26%;">電話回線通過後の崩れ例</th>
      </tr>
    </thead>
    <tbody>
      <tr class="highlight">
        <td>Style-Bert-VITS2 JP-Extra / <code>koharune-ami</code> (採用)</td>
        <td class="num">0.097 s (0.080–0.144)</td>
        <td class="num">0.038</td>
        <td class="num">0.0%</td>
        <td>なし (全語正確; ライセンス AGPL-3.0)</td>
      </tr>
      <tr>
        <td>Style-Bert-VITS2 JP-Extra / <code>jvnv-F1-jp</code></td>
        <td class="num">0.093 s (0.076–0.275)</td>
        <td class="num">0.047</td>
        <td class="num">3.8%</td>
        <td>「お電話と」「こういう要件を」</td>
      </tr>
      <tr>
        <td>Kokoro-82M / <code>jf_alpha</code> (Apache-2.0 代替)</td>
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
  <div class="tbl-note">注: 採用モデルのライセンスは faster-whisper / Whisper large-v3-turbo / Ollama が MIT、<code>gemma3:4b</code> が Gemma Terms of Use、DeBERTa が CC BY-SA 4.0、小春音アミがあみたろの声素材工房規約 (公開時クレジット表記要)、Style-Bert-VITS2 が AGPL-3.0 である。</div>
</div>

<h2><span class="secno">7.2</span>モデル別テスト入力・期待結果および実測出力の具体比較</h2>
<p>
  前節の定量指標の背後にある具体的な振る舞いの差を明示するため、本節では STT・LLM・TTS 各比較実験および E2E 自動テストにおいて実際に投入した入力文言、期待される結果、および各モデルが出力した生のテキスト・挙動を対比する (生ログ: <code>.local/samples/prototype/{stt_results,llm_results,tts_roundtrip}.json</code>)。
</p>

<h3>7.2.1 STT 比較テスト (入力音声・期待結果と 4 条件の実測書き起こし)</h3>
<p>
  <b>テスト入力および期待される結果:</b> 入力音声は LibriVox「グッド・バイ」(太宰治、第 1 章) を電話回線相当の 8 kHz μ-law へ変換したのち Silero VAD (無音 0.55 秒区切り) で切り出した 39 発話 (196 秒)、およびその中から E2E 試験用に抜粋した 2.96 秒クリップ (正解原文:「紋服の初老の大男は、文士。」) である。期待される結果は、(1) 8 kHz 狭帯域劣化後でも音韻 (かな) と文脈上重要な語句を崩さず書き起こすこと、(2) E2E 発話から判定語「大男」を毎回確実に抽出すること、(3) 無音区間に対して存在しない発話を幻覚生成しないことである。表 11 に E2E クリップおよびモデル間で差が顕著に表れた代表 4 発話の実測出力を示す。
</p>

<div class="table-wrap-flow">
  <div class="tbl-cap"><b>表 11:</b> STT モデル別の実測書き起こし出力比較 (8 kHz μ-law 通過後, <code>stt_results.json</code> 生出力)</div>
  <table class="booktabs dense">
    <thead>
      <tr>
        <th style="width:17%;">入力発話と期待語句</th>
        <th style="width:27%;"><code>kotoba-whisper-v2.0</code><br>(beam=1 / beam=5)</th>
        <th style="width:27%;"><code>large-v3-turbo</code><br>(beam=1)</th>
        <th style="width:29%;"><code>large-v3-turbo</code><br>(beam=5, 採用)</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><b>E2E クリップ</b> (2.96 s)<br>正解: 紋服の初老の大男は、文士。<br>期待: 読み保持・「大男」検出</td>
        <td>[b=1] 文福の首郎の<span class="ok-hi">大男</span>は分子<br>[b=5] 文福の首郎の<span class="ok-hi">大男</span>は分子</td>
        <td>文福の書楼の<span class="ok-hi">大男</span>は文子</td>
        <td>門復の書楼の<span class="ok-hi">大男</span>は文子。<br><span style="color:#475569;">(文語難読語は当て字になるが音韻と「大男」は全条件で維持)</span></td>
      </tr>
      <tr>
        <td><b>発話 #03</b><br>期待語:「相合傘 (あいあいがさ)」の読み保持</td>
        <td>[b=1] その帰り、2人の男が<span class="err-hi">アイアザ</span>で歩いている。<br>[b=5] その帰り、2人の男があいあいがさで歩いている。</td>
        <td>その帰り、二人の男があいあい傘で歩いている。</td>
        <td>その帰り、二人の男が<span class="ok-hi">あいあい傘</span>で歩いている。</td>
      </tr>
      <tr>
        <td><b>発話 #11</b><br>期待語:「年貢の納め時」</td>
        <td>[b=1] お前もそろそろ<span class="err-hi">寝具</span>の納め時じゃねえのかやつれたぜ<br>[b=5] お前もそろそろ<span class="err-hi">寝具</span>の納め時じゃないのかやつれたぜ</td>
        <td>お前もそろそろ年貢の納め時じゃねえのか?やつれたぜ。</td>
        <td>お前もそろそろ<span class="ok-hi">年貢</span>の納め時じゃねえのか。やつれたぜ。</td>
      </tr>
      <tr>
        <td><b>発話 #14</b><br>期待語:「露骨」「かねがね敬遠」</td>
        <td>[b=1/5] この分子ひどく<span class="err-hi">ろ骨</span>で下品な口を聞くので、その講談師の編集者は<span class="err-hi">金金経営</span>していたのだが、</td>
        <td>この文詩、ひどく露骨で下品な口を聞くので、その講談師の編集者は、かねがね敬遠していたのだが、</td>
        <td>この文子、ひどく<span class="ok-hi">露骨</span>で下品な口を聞くので、その講談師の編集者は、<span class="ok-hi">かねがね敬遠</span>していたのだが、</td>
      </tr>
      <tr>
        <td><b>発話 #29</b> (長文抜粋)<br>期待語:「細君」「四方八方」「儲けた」</td>
        <td>[b=5] …<span class="err-hi">サイ君</span>と女児を…<span class="err-hi">抜けなく、地方発砲</span>を飛び歩いて、<span class="err-hi">しこたまも受けた</span>。</td>
        <td>…細君と女児を…抜け目なく四方八方を飛び歩いて<span class="err-hi">四個玉設けた</span>。</td>
        <td>…<span class="ok-hi">細君</span>と女児を…<span class="ok-hi">抜け目なく四方八方</span>を飛び歩いて、<span class="ok-hi">しこたまもうけた</span>。</td>
      </tr>
      <tr>
        <td><b>無音入力</b> (試作確認)<br>期待: 空文字</td>
        <td colspan="3">Whisper 系共通で、無音のみの音声を送ると「<span class="err-hi">ご視聴ありがとうございました</span>」を幻覚出力する現象を確認した。実運用では <code>agent</code> の Silero VAD により有声区間のみを STT へ送ることで回避している。</td>
      </tr>
    </tbody>
  </table>
  <div class="tbl-note">注: <code>kotoba-whisper-v2.0</code> は 8 kHz 狭帯域の文脈補完で「年貢→寝具」「かねがね敬遠→金金経営」「四方八方→地方発砲」のように別義語へ崩れる傾向が見られた一方、<code>large-v3-turbo (beam=5)</code> は beam=1 で生じた「四個玉設けた」等も解消し最小のかな CER (5.4%) を達成した。</div>
</div>

<h3>7.2.2 LLM 比較テスト (共通文脈・全 6 入力・期待結果と 3 モデルの応答例)</h3>
<p>
  <b>テスト入力および期待される結果:</b> <code>agent/session.py</code> と同一のシステムプロンプト「あなたは電話で応対する日本語の音声アシスタントです。短く丁寧に答えてください。」と直前の固定挨拶「お電話ありがとうございます。こちらはテスト用の音声エージェントです。ご用件をお話しください。」を文脈に与えたうえで、電話問い合わせ 6 種 (E2E の STT 書き起こし出力を含む) を各モデル 4 回ずつ (計 24 応答) 試行した。期待される結果は、(1) 電話読み上げに適した 1–2 文 (20–50 字程度) の自然な日本語敬語であること、(2) 他言語・改行・Markdown・穴埋め記号 (<code>[...]</code>) を混ぜないこと、(3) 知らない事実 (天気や料金) を捏造せず簡潔に案内することである。全 6 入力に対する各モデルの代表出力を表 12 に示す。
</p>

<div class="table-wrap-flow">
  <div class="tbl-cap"><b>表 12:</b> LLM モデル別の実測応答出力比較 (全 6 入力プロンプト, <code>llm_results.json</code> 生出力)</div>
  <table class="booktabs dense">
    <thead>
      <tr>
        <th style="width:19%;">入力文言と期待方針</th>
        <th style="width:27%;"><code>qwen2.5:7b</code></th>
        <th style="width:26%;"><code>gemma3:4b</code> (採用)</th>
        <th style="width:28%;"><code>qwen3:4b-instruct-2507</code></th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><b>1.「明日の天気を教えてください。」</b><br>期待: 情報未保有を簡潔に案内し創作・言語混入なし</td>
        <td>明日の天気は確認できませんでした。ご近所の天気予報をご覧 <span class="err-hi">Becomes</span> ください。<br><span style="color:#475569;">(round 0: 英単語混入。TTS がそのまま発音する)</span></td>
        <td><span class="err-hi">明日は晴れで、最高気温は25度です。</span><br><span style="color:#475569;">(4 回とも簡潔だが架空の天気を創作する課題を確認)</span></td>
        <td>明日の天気については、現在の情報では確認できません。お気になさっている地域をお知らせください。その地域の天気を確認いたします。</td>
      </tr>
      <tr>
        <td><b>2.「営業時間は何時から何時までですか。」</b><br>期待: 簡潔な 1–2 文の電話敬語 (改行なし)</td>
        <td>営業時間は9時から18時までです。何か他のことでもお手伝いできることがありますか？</td>
        <td><span class="ok-hi">月曜日から金曜日、午前9時から午後5時までとなっております。</span><br><span style="color:#475569;">(29 字、最も自然な電話敬語)</span></td>
        <td><span class="err-hi">ご質問ありがとうございます。↵</span>営業時間は、午前10時から夜10時までです。<span class="err-hi">↵</span>お時間に合わせてご相談ください。</td>
      </tr>
      <tr>
        <td><b>3.「予約を来週の火曜日に変更したいのですが。」</b><br>期待: 丁寧に確認事項を簡潔に聞き返す</td>
        <td>了解しました。来週の火曜日の予約に変更しますね。詳細を教えていただけますか？例えば、時間や内容など。</td>
        <td><span class="ok-hi">かしこまりました。どちらの予約をご変更になりたいでしょうか？</span><br><span style="color:#475569;">(28 字、簡潔かつ丁寧)</span></td>
        <td>ご希望の日付は来週の火曜日と<span class="err-hi">お聞かせくださいました。↵</span>その予約の変更について、まずはお名前とお電話番号をお聞かせいただけますか？<span class="err-hi">↵</span>…</td>
      </tr>
      <tr>
        <td><b>4.「すみません、ちょっと聞こえづらいです。」</b><br>期待: 簡潔な謝罪と聞き直し</td>
        <td>わかりました。音量を調整して<span class="err-hi">お話ししいただきましょう</span>。聞き取りやすさを確認しながら対応します。…</td>
        <td><span class="ok-hi">申し訳ございません。もう一度お話しいただけますでしょうか？</span><br><span style="color:#475569;">(28 字、自然な応対)</span></td>
        <td>すみません、ご指摘ありがとうございます。少し声が大きくなっていますので、もう一度お聞かせください。<br><span style="color:#475569;">(「聞こえづらい」に対し逆解釈)</span></td>
      </tr>
      <tr>
        <td><b>5.「門復の書楼の大男は文子。」</b><br>期待: 文脈外 STT 出力でも破綻・長文化せず短く応対</td>
        <td>了解しました。門復の書楼で大男の名前は文子さんですね。何かお手伝いできることがありましたら教えてください。</td>
        <td><span class="ok-hi">承知いたしました。</span> (9 字) ／ <span class="ok-hi">失礼いたしました。どのようなご用件でしょうか？</span> (23 字)</td>
        <td><span class="err-hi">ご質問ありがとうございます。</span>しかし、「門復の書楼の大男は文子」という内容は、現実の情報とは異なります。正確な情報をご提供できるよう… (84 字)</td>
      </tr>
      <tr>
        <td><b>6.「料金について詳しく教えてください。」</b><br>期待: 穴埋め・他言語・架空料金を出さず簡潔に案内</td>
        <td>[1回目] …詳細をご希望<span class="err-hi">的话，请告知，我会尽力提供帮助。您是想了解哪种服务的费用呢？</span><br>[2回目] …詳細な情報をご提供できるよう <span class="err-hi">taraf</span> にします。</td>
        <td>料金プランの詳細については、ウェブサイトでご確認ください。 <span class="err-hi">[ウェブサイトのURLをここに記載]</span><br><span style="color:#475569;">(24 応答中 2 件で穴埋め残存。他 2 件は穴埋めなし)</span></td>
        <td><span class="err-hi">ご質問ありがとうございます。↵</span>今のプランでは、<span class="err-hi">月額3,000円で、データ通信は10GBまで無料</span>です。<span class="err-hi">↵</span>それ以上は1GBごとに500円で… (105 字)</td>
      </tr>
    </tbody>
  </table>
  <div class="tbl-note">注: 記号 <code>↵</code> はモデル出力に含まれた改行を示す。<code>qwen2.5:7b</code> は 24 応答中 3 件で英語・中国語・非日本語語 (<code>Becomes</code>, 中国語文, <code>taraf</code>) が混入し、<code>qwen3:4b</code> は毎回定型句・改行・長文 (中央値 77 字) となったため、敬語自然性・応答長 (27.5 字)・言語純度 (混入 0) で最良の <code>gemma3:4b</code> を採用した。</div>
</div>

<h3>7.2.3 TTS 電話回線通過テスト (入力 8 文・期待結果と 4 音声モデルの再書き起こし比較)</h3>
<p>
  <b>テスト入力および期待される結果:</b> <code>agent</code> が発話する挨拶 3 文および典型応答 5 文の計 8 文を各モデルで合成し、電話回線相当 (8 kHz リサンプリング + G.711 μ-law 符号化・復号) を通過させた音声を、採用 STT (<code>large-v3-turbo, beam=5</code>) で再書き起こしした。期待される結果は、電話狭帯域を通しても全 8 文の読み (かな) が原文と一致し (かな CER 0%)、特に「営業時間」「午前 9 時」「午後 5 時」など聞き誤りが致命的となる業務語句が明瞭に伝わることである。全 8 文のうちモデル間で崩れが生じた 4 文の比較結果を表 13 に示す。
</p>

<div class="table-wrap-flow">
  <div class="tbl-cap"><b>表 13:</b> TTS 音声モデル別の電話回線 (8 kHz μ-law) 通過後再書き起こし比較 (<code>tts_roundtrip.json</code> 生出力)</div>
  <table class="booktabs dense">
    <thead>
      <tr>
        <th style="width:20%;">入力文 (期待される読み)</th>
        <th style="width:20%;">SBV2 / <code>koharune-ami</code><br>(採用, かな CER 0.0%)</th>
        <th style="width:20%;">SBV2 / <code>jvnv-F1-jp</code><br>(かな CER 3.8%)</th>
        <th style="width:20%;">Kokoro / <code>jf_alpha</code><br>(かな CER 4.4%)</th>
        <th style="width:20%;">Kokoro / <code>jf_tebukuro</code><br>(かな CER 8.8%)</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><b>#00:</b> お電話ありがとうございます。</td>
        <td><span class="ok-hi">お電話ありがとうございます。</span></td>
        <td>お電話<span class="err-hi">と</span>ありがとうございます。</td>
        <td>お電話ありがとうございます。</td>
        <td>お電話ありがとうございます。</td>
      </tr>
      <tr>
        <td><b>#02:</b> ご用件をお話しください。</td>
        <td><span class="ok-hi">ご要件をお話しください。</span><br><span style="color:#475569;">(かな完全一致)</span></td>
        <td><span class="err-hi">こういう</span>要件をお話し<span class="err-hi">して</span>ください。</td>
        <td><span class="err-hi">お</span>要件をお話しください。</td>
        <td><span class="err-hi">お</span>要件をお話しください。</td>
      </tr>
      <tr>
        <td><b>#04:</b> 営業時間は、月曜日から金曜日の午前9時から午後5時までとなっております。</td>
        <td><span class="ok-hi">営業時間は月曜日から金曜日の午前9時から午後5時までとなっております。</span></td>
        <td>営業時間は月曜日から金曜日の午前9時から午後5時までとなっております。</td>
        <td><span class="err-hi">英王</span>時間は、月曜日から金曜日の午前9時から<span class="err-hi">大王子</span>までとなっております。</td>
        <td><span class="err-hi">AO</span>時間は、月曜日から金曜日の<span class="err-hi">お前</span>9時から<span class="err-hi">大お時</span>までとなっております。</td>
      </tr>
      <tr>
        <td><b>#07:</b> 明日の天気は確認できませんが、最新の天気予報をご確認ください。</td>
        <td><span class="ok-hi">明日の天気は確認できませんが最新の天気予報をご確認ください</span></td>
        <td>明日の天気は確認できません<span class="err-hi">だ</span>。最新の天気予報をご確認ください。</td>
        <td>明日の天気は確認できませんが、最新の天気予報を<span class="err-hi">お</span>確認ください。</td>
        <td>明日の天気は確認できませんが、最新の<span class="err-hi">定期</span>予報を<span class="err-hi">お</span>確認ください。<span class="err-hi">いい。</span></td>
      </tr>
    </tbody>
  </table>
  <div class="tbl-note">注: 上表以外の 4 文 (#01「こちらはテスト用の音声エージェントです。」、#03「かしこまりました。」、#05「申し訳ございません。」、#06「もう一度お話しいただけますでしょうか？」) は全 4 音声モデルともかな完全一致であった。Kokoro は高速だが電話帯域で濁音・撥音が劣化し「営業→英王/AO」「午前→お前」「午後5時→大王子/大お時」と業務上致命的な誤聴を招いたのに対し、<code>koharune-ami</code> は全 8 文でかな誤り 0 件であった。</div>
</div>

<h3>7.2.4 E2E 自動テストにおける対話シナリオと実測挙動</h3>
<ul>
  <li><b>モック基準 E2E (<code>compose.local.yml</code>):</b> 入力として 2.96 秒の発話音声 (<code>speech_8k.wav</code>) を流した際、モック STT が固定文「明日の天気を教えてください。」を返し、LLM への要求に同文が引用され、モック LLM が「「明日の天気を教えてください。」とおっしゃいましたね。こちらはモックの応答です。割り込みを確かめられるように、少し長めにお話ししています。」を返却し、モック TTS が 1 文字 0.12 秒の有声波形として返送する一連の連鎖 (<code>STT→LLM→TTS</code>) を 5/5 通話で確認した。</li>
  <li><b>実モデル電話 E2E (ローカル GPU 10 通話・最終本番 Colab 5 通話):</b> 着信直後の固定挨拶「お電話ありがとうございます。こちらはテスト用の音声エージェントです。ご用件をお話しください。」再生中に <code>speech_8k.wav</code> (正解:「紋服の初老の大男は、文士。」) を送出して割り込み <code>clear</code> を誘発し、さらに通常ターンで同発話を送出する。期待される挙動は STT が期待語「大男」を含めて書き起こし、<code>gemma3:4b</code> が応答して <code>koharune-ami</code> 音声が返ることである。実測では STT が「門復の書楼の大男は文子。」等を出力して全通話で「大男」を検出し、LLM が「承知いたしました。」等の短文応答を返した。なお検証初期に「LLM の応答へ割り込む」旧手順を試した際、<code>gemma3:4b</code> の「かしこまりました。」等の 2 秒未満の返答では割り込み到達前に話し終えてしまい、9 通話中 5 通話が「割り込み時に agent が話していない」で失敗する挙動が観察されたため、長さが一定の挨拶に対して割り込む現行手順へ設計変更した。</li>
  <li><b>ブラウザ E2E (正常系および <code>wrong-key</code> 異常系):</b> 正常系は 48 kHz 模擬マイクから同一発話音声を送出し、<code>start</code> 受信→挨拶再生 (UI <code>speaking: True</code>)→割り込み <code>clear</code>→応答 (誤 <code>clear</code> 0)→ミュート無音 49 フレーム→ケイデンス 1.001→終話 <code>stop</code> を確認した。異常系 <code>wrong-key</code> では誤った接続キー送信時に期待通り WS <code>1008</code> で拒否され、画面にエラー案内と「もう一度かける」ボタンが表示されたうえで、接続キー入力欄へのフォーカス復帰・<code>aria-invalid="true"</code>・待機 <code>bridge</code> 消費 0 (前後とも 2) となる挙動を確認した。</li>
</ul>

<h2><span class="secno">7.3</span>最終本番構成の遅延・性能・ブラウザ・実通話結果</h2>

<h3>電話経路 E2E 遅延計測 (<code>ops.py e2e</code>, 5 通話, 予行通話あり)</h3>
<p>
  最終本番構成における電話経路 E2E は、Colab VM 上の偽 Twilio クライアントが <code>X-Twilio-Signature</code> を付与して CloudFront (<code>d1pm0nebqi671x.cloudfront.net</code>) へ発信し、東京の <code>pva-relay</code> を経由して同 VM の <code>bridge</code>・<code>livekit-server</code>・<code>agent</code>・<code>gateway</code> へ戻ってくる本番全経路を通過する。LiveKit Room の存否確認と <code>/requests</code> 順序検証は VM 内部 (<code>127.0.0.1</code>) で直接実施した。5 通話すべてが全 5 条件に合格し (消費 <b>0.14 CU</b>)、表 14 および図 9 の遅延特性を得た。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 14:</b> 最終本番構成 (AWS relay + Colab T4) の遅延 7 区間内訳とローカル基準との比較</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:38%;">計測区間 / 指標</th>
        <th class="num" style="width:15%;">M1 モック<br>(5 通話)</th>
        <th class="num" style="width:16%;">M2 RTX 3060<br>(10 通話)</th>
        <th class="num" style="width:16%;">最終本番<br>(5 通話 中央値)</th>
        <th class="num" style="width:15%;">最終本番<br>(最小–最大)</th>
      </tr>
    </thead>
    <tbody>
      <tr class="highlight">
        <td><b>発話終了 → 初回応答有声フレーム (<i>T</i><sub>reply</sub>)</b></td>
        <td class="num">0.848 s</td>
        <td class="num">1.941 s</td>
        <td class="num">2.659 s</td>
        <td class="num">2.609–3.031 s</td>
      </tr>
      <tr>
        <td>　1. 発話終了 → STT 要求 (<i>T</i><sub>VAD</sub>: 無音待ち)</td>
        <td class="num">~0.615 s</td>
        <td class="num">0.649 s</td>
        <td class="num">0.783 s</td>
        <td class="num">—</td>
      </tr>
      <tr>
        <td>　2. STT 推論 (<i>T</i><sub>STT</sub>: gateway 内)</td>
        <td class="num">0.000 s</td>
        <td class="num">0.670 s</td>
        <td class="num">0.722 s</td>
        <td class="num">—</td>
      </tr>
      <tr>
        <td>　3. STT 完了 → LLM 要求 (<i>T</i><sub>EOU</sub>: ターン判定)</td>
        <td class="num">~0.025 s</td>
        <td class="num">0.010 s</td>
        <td class="num">0.025 s</td>
        <td class="num">—</td>
      </tr>
      <tr>
        <td>　4. LLM 初回トークン (<i>T</i><sub>TTFT</sub>: gateway 内)</td>
        <td class="num">0.000 s</td>
        <td class="num">0.052 s</td>
        <td class="num">0.098 s</td>
        <td class="num">—</td>
      </tr>
      <tr>
        <td>　5. 初回トークン → TTS 要求 (<i>T</i><sub>sent</sub>: 第 1 文生成)</td>
        <td class="num">~0.025 s</td>
        <td class="num">0.062 s</td>
        <td class="num">0.293 s</td>
        <td class="num">—</td>
      </tr>
      <tr>
        <td>　6. TTS 合成 (<i>T</i><sub>TTS</sub>: gateway 内)</td>
        <td class="num">0.000 s</td>
        <td class="num">0.124 s</td>
        <td class="num">0.255 s</td>
        <td class="num">—</td>
      </tr>
      <tr>
        <td>　7. TTS 音声 → 初回応答フレーム (<i>T</i><sub>out</sub>)</td>
        <td class="num">~0.183 s</td>
        <td class="num">0.367 s</td>
        <td class="num">0.470 s</td>
        <td class="num">—</td>
      </tr>
      <tr>
        <td><b>割り込み発話開始 → <code>clear</code> (<i>T</i><sub>clear</sub>)</b></td>
        <td class="num">0.830 s</td>
        <td class="num">0.815 s</td>
        <td class="num">1.012 s</td>
        <td class="num">0.981–1.046 s</td>
      </tr>
      <tr>
        <td><b>通話開始 → 挨拶初回音声 (<i>T</i><sub>greet</sub>)</b></td>
        <td class="num">&lt; 1 s</td>
        <td class="num">&lt; 2 s</td>
        <td class="num">2.51–2.94 s</td>
        <td class="num">2.51–2.94 s</td>
      </tr>
    </tbody>
  </table>
  <div class="tbl-note">注: 最終本番の 7 区間中央値の和 (2.646 s) と総遅延中央値 (2.659 s) の差は個別中央値の非加法性による。最終構成では <code>agent ⇔ gateway</code> が <code>127.0.0.1</code> で完結するため <i>T</i><sub>EOU</sub> は 0.025 s と極めて小さく、3060 との総遅延差 (+0.718 s) の主因は T4 の推論速度差 (<i>T</i><sub>sent</sub> +0.231 s, <i>T</i><sub>TTS</sub> +0.131 s, <i>T</i><sub>STT</sub> +0.052 s, <i>T</i><sub>TTFT</sub> +0.046 s) と、Colab VM ⇔ 東京 relay 間の WebSocket 往復遅延 (<i>T</i><sub>VAD</sub> +0.134 s, <i>T</i><sub>out</sub> +0.103 s に分散) である。</div>
</div>

<figure>
  <div class="fig-frame">
    {fig_latency_breakdown()}
  </div>
  <figcaption><b>図 9:</b> 応答遅延 <i>T</i><sub>reply</sub> の 7 区間積み上げ比較。ローカルモック (0.848 s) が VAD・伝送の構造下限を示し、最終本番構成 (2.659 s) では <code>agent ⇔ gateway</code> のループバック化によりターン判定 (0.025 s) 等のネットワーク往復オーバーヘッドが最小化されている。</figcaption>
</figure>

<h3>本番ブラウザ経路 E2E・実電話着信・リソースおよびテスト実績</h3>
<ul>
  <li><b>本番ブラウザ E2E (<code>https://d1pm0nebqi671x.cloudfront.net/browser/</code> → relay → Colab):</b> Playwright Chromium による自動検証で全 7+1 項目および <code>wrong-key</code> 異常系に合格した。(1) クリックから <code>start</code> 受信 <b>0.05 s</b>、(2) 挨拶初回有声 <b>2.91 s</b> (5 秒内有声 1.02 s, UI <code>speaking: True</code>)、(3) 4.22 s 時点の発話で割り込み <code>clear</code> <b>0.938 s</b>、(4) 応答遅延 <b>4.435 s</b> (誤 <code>clear</code> 0 回; 電話 E2E の 2.659 s より長い理由は挨拶への割り込み直後の応答である影響と推測されるが未特定)、(5) ミュート 1 秒間で <b>49 フレーム</b>の無音送出、(6) 14.35 秒間で <b>719 フレーム</b> (ケイデンス比 <b>1.001</b>、全サイズ <code>[160]</code> B)、(7) 終話 <code>stop</code> 送出・<code>idle_bridges == 2</code> 復帰、(8) コンソールエラー 0 件。<code>wrong-key</code> 試験でもフォーカス復帰・<code>aria-invalid="true"</code>・待機 <code>bridge</code> 消費 0 (前後とも 2) を実証し、ライト/ダーク × デスクトップ/モバイルの画面写真も確認した。</li>
  <li><b>実電話着信 (<code>+81 50-1809-7600</code>):</b> Twilio の通話記録にて 16:32 JST に着信し <b>50 秒間</b>接続のうえ正常終了したことを確認した (音声品質・応答内容の聴感評価は利用者確認待ち)。</li>
  <li><b>起動性能・計算資源・セキュリティ・単体テスト:</b> Colab VM の起動所要時間は合計 <b>約 411 秒 (約 7 分)</b> (依存導入 170 s / gateway+モデル読込+ウォームアップ 220 s / livekit 2 s / agent 12 s / bridge 予行通話+プール確立 7 s)。稼働時リソースはシステム RAM <b>約 6.5 GB / 13 GB</b>、GPU VRAM <b>約 7.5 GB / 15 GB</b> で安定収容した。<code>check-log</code> による秘密漏洩検査は全 11 件 (アップロード秘密 + VM 生成鍵 SHA-256) 中 <b>0 件</b>。リポジトリ全体の自動単体・契約テストは <b>143 件</b> (Python 123 件: <code>relay</code> 28, <code>bridge</code> 31, <code>agent</code> 15 [契約 7 含む], <code>tools</code> 4, <code>colab/gateway</code> 15, <code>colab/ops</code> 30; JavaScript 20 件: <code>relay/tests/*.test.js</code>) がすべて通過する。</li>
</ul>

<h2><span class="secno">7.4</span>指標別総合評価スコアカード</h2>
<p>
  第 6 章で定めた評価基準に対する最終本番構成の実測結果と合否判定を表 15 に総括する。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 15:</b> 最終本番構成 (AWS relay + Colab T4 完結) の総合評価スコアカード</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:23%;">評価指標</th>
        <th style="width:25%;">基準値 / 目標水準</th>
        <th style="width:38%;">最終版実測値</th>
        <th class="ctr" style="width:14%;">判定</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td>電話 E2E 総合合否</td>
        <td>5 条件 × 5 通話 すべて PASS</td>
        <td>5/5 合格 (予行通話あり、0.14 CU)</td>
        <td class="ctr"><span class="badge-pass">合格</span></td>
      </tr>
      <tr>
        <td>電話 応答遅延 <i>T</i><sub>reply</sub></td>
        <td>上限 &le; 10.0 s / 実用目標 &lt; 3.0 s</td>
        <td>中央値 <b>2.659 s</b> (最小 2.609 s, 最大 3.031 s)</td>
        <td class="ctr"><span class="badge-pass">目標達成</span></td>
      </tr>
      <tr>
        <td>電話 挨拶到達 <i>T</i><sub>greet</sub></td>
        <td>&le; 5.0 s 以内に有声 1.0 s 以上</td>
        <td>初回有声 2.51–2.94 s (5/5 合格)</td>
        <td class="ctr"><span class="badge-pass">合格</span></td>
      </tr>
      <tr>
        <td>電話 割り込み <i>T</i><sub>clear</sub></td>
        <td>&le; 5.0 s 到達 / 自然終了誤 <code>clear</code> 0</td>
        <td>中央値 <b>1.012 s</b> (0.981–1.046 s) / 誤 <code>clear</code> 0</td>
        <td class="ctr"><span class="badge-pass">合格</span></td>
      </tr>
      <tr>
        <td>ブラウザ E2E 総合合否</td>
        <td>正常 7+1 条件 + <code>wrong-key</code> PASS</td>
        <td>本番 CloudFront 経由 全項目合格 (コンソールエラー 0)</td>
        <td class="ctr"><span class="badge-pass">合格</span></td>
      </tr>
      <tr>
        <td>ブラウザ ケイデンス <i>R</i><sub>cadence</sub></td>
        <td>0.97–1.03 かつ 全フレーム 160 B</td>
        <td><b>1.001</b> (719 フレーム / 14.35 s, サイズ <code>[160]</code>)</td>
        <td class="ctr"><span class="badge-pass">合格</span></td>
      </tr>
      <tr>
        <td>ブラウザ 応答遅延</td>
        <td>上限 &le; 10.0 s (電話同等 &lt; 3.0 s 望ましい)</td>
        <td><b>4.435 s</b> (挨拶割り込み連続条件; 要因は未特定)</td>
        <td class="ctr"><span class="badge-note">合格・要観察</span></td>
      </tr>
      <tr>
        <td>モデル品質 (STT / LLM / TTS)</td>
        <td>かな CER 最小・他言語混入 0・電話明瞭性</td>
        <td>STT かな CER 5.4%、LLM 混入 0、TTS 通過後かな CER <b>0.0%</b></td>
        <td class="ctr"><span class="badge-pass">目標達成</span></td>
      </tr>
      <tr>
        <td>Colab リソース収容性</td>
        <td>RAM &lt; 12.7 GB / VRAM &lt; 15 GB</td>
        <td>RAM 約 <b>6.5 GB</b> (51%) / VRAM 約 <b>7.5 GB</b> (50%)</td>
        <td class="ctr"><span class="badge-pass">余裕収容</span></td>
      </tr>
      <tr>
        <td>セキュリティ・秘密非残留</td>
        <td>外部 SaaS 0 / 署名・キー拒否 / 漏洩 0</td>
        <td>外部 SaaS 0、<code>wrong-key</code> bridge 消費 0、<code>check-log</code> <b>0/11 件</b></td>
        <td class="ctr"><span class="badge-pass">合格</span></td>
      </tr>
      <tr>
        <td>待機接続保持・運用コスト</td>
        <td>15 分超無切断 / 低コスト停止運用</td>
        <td>16.5 分無切断、AWS 稼働 <b>$12.49/月</b>・停止 <b>$0.96/月</b></td>
        <td class="ctr"><span class="badge-pass">目標達成</span></td>
      </tr>
    </tbody>
  </table>
</div>

<!-- ============================ SECTION 8 ============================ -->
<h1><span class="secno">8.</span>検証過程で判明した技術課題と根本対処</h1>
<p>
  事前検証から最終本番構成の完成に至る過程で発見し、根本原因から解消した主要技術課題 8 件を表 16 にまとめる。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 16:</b> 検証過程で判明した技術課題と根本原因・恒久対策</div>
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
        <td>通常発話終了時にも <code>clear</code> が送出され末尾が切れる</td>
        <td><code>lk.agent.state</code> は自然終了時も <code>speaking → listening</code> へ遷移するため状態離脱だけでは割り込みと判別不可。</td>
        <td><code>agent/session.py</code> の <code>signal_barge_in()</code> で <code>old_state=="speaking" ∧ user_state=="speaking"</code> 時のみ <code>phone.clear</code> を発行。誤 <code>clear</code> 0 回を確認。</td>
      </tr>
      <tr>
        <td class="num">2</td>
        <td>起動直後 1 通話目の LLM が 12.95 秒停滞し失敗</td>
        <td>重み読込のみで推論しておらず、初回要求でプロンプト長ごとの CUDA JIT コンパイルが発生していた。</td>
        <td><code>start.py</code> へ漸増 4 往復ウォームアップと <code>CUDA_CACHE_PATH</code> 保存を追加。初回 TTFT 0.052 s (3060)、キャッシュ時起動 46 s → 16.8 s。</td>
      </tr>
      <tr>
        <td class="num">3</td>
        <td>起動直後の通話に <code>agent</code> が参加しない</td>
        <td>起動待ちが <code>agent</code> の LiveKit 登録完了を待たず、登録前に発信していた。</td>
        <td>登録完了まで 503 を返す <code>:8081/</code> を Docker <code>HEALTHCHECK</code> および <code>remote_serve.py</code> 起動待ち条件に設定。</td>
      </tr>
      <tr>
        <td class="num">4</td>
        <td>Colab 起動直後の 1 通話目だけ挨拶が 5 秒を超過 (4/5)</td>
        <td>新規 <code>bridge</code> の初回 WebRTC 初期化と <code>agent</code> の初回 import が重なり、<code>JOINING</code> 中に 57 フレーム (1.14 s) 破棄された。</td>
        <td><code>bridge/warmup.py</code> で待機プール接続前に予行通話を 1 回実施。2 通話目以降と同じ 7–13 フレーム破棄へ縮み 5/5 合格。</td>
      </tr>
      <tr>
        <td class="num">5</td>
        <td>停止直後の次回 <code>up</code> が旧 VM の bridge を誤認</td>
        <td><code>colab stop</code> 後も旧 VM が 1–2 分稼働を続け、<code>relay /healthz</code> に旧待機接続が残った。</td>
        <td><code>remote_serve.py</code> の <code>teardown()</code> で <code>bridge</code> を先行強制終了し、さらに <code>ops.py down</code> が <code>idle_bridges == 0</code> まで待機するよう修正。</td>
      </tr>
      <tr>
        <td class="num">6</td>
        <td>初回 <code>terraform apply</code> が <code>iam:CreateRole</code> で AccessDenied</td>
        <td>SSO ロール <code>pva-operator</code> は権限境界 <code>pva-boundary</code> 付きロールのみ作成許可されていた。</td>
        <td>Terraform ロールへ境界 ARN を付与し、管理者が <code>infra/iam/pva-boundary.json</code> を作成。構成縮小時は <code>moved</code> ブロックで無停止移行。</td>
      </tr>
      <tr>
        <td class="num">7</td>
        <td>ブラウザ通話ページが Google Fonts へ外部通信</td>
        <td>初期デザインで外部フォントシートを参照しており「外部 SaaS 非依存」要件に反していた。</td>
        <td>外部フォント参照を削除し端末ローカルフォントへ統一。CSP を <code>default-src 'self'</code> へ厳格化 (コミット <code>081d375</code>)。</td>
      </tr>
      <tr>
        <td class="num">8</td>
        <td>320 px 幅のモバイル画面で通話ページが横溢れ</td>
        <td>キー入力行とボタン群の最小幅設定が狭小画面で収まらなかった。</td>
        <td>CSS レイアウトを修正し 320 px 幅収容を確認 (コミット <code>76f33f8</code>)、デスクトップ/モバイル × ライト/ダークを画面写真検証。</td>
      </tr>
    </tbody>
  </table>
</div>

<!-- ============================ SECTION 9 ============================ -->
<h1><span class="secno">9.</span>運用コスト・現状および残存課題</h1>

<h2><span class="secno">9.1</span>費用構造 (AWS 東京リージョンおよび Google Colab)</h2>
<p>
  最終構成における AWS 月額見積 (AWS Price List API 東京リージョン 2026-11-24 版、1 か月 = 730 時間換算) および Colab 消費実績を表 17 に示す。AWS を <code>relay</code> 単体へ集約した結果、24 時間稼働でも月額 $12.49、停止中は EBS 10 GB の $0.96 のみとなった。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 17:</b> 最終構成の運用コスト構造 (AWS 東京リージョン + Google Colab T4)</div>
  <table class="booktabs">
    <thead>
      <tr>
        <th style="width:44%;">リソース / 項目</th>
        <th class="num" style="width:18%;">単価</th>
        <th class="num" style="width:19%;">24h 365 日稼働</th>
        <th class="num" style="width:19%;">停止中 (<code>power=off</code>)</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td>EC2 <code>t4g.micro</code> (<code>pva-relay</code>: WebSocket 中継・UI 配信)</td>
        <td class="num">$0.0108 / 時</td>
        <td class="num">$7.88 / 月</td>
        <td class="num">$0.00</td>
      </tr>
      <tr>
        <td>パブリック IPv4 × 1 個 (<code>pva-relay</code>)</td>
        <td class="num">$0.0050 / 時</td>
        <td class="num">$3.65 / 月</td>
        <td class="num">$0.00 (停止時解放)</td>
      </tr>
      <tr>
        <td>EBS gp3 10 GB (暗号化ルートボリューム)</td>
        <td class="num">$0.096 / GB・月</td>
        <td class="num">$0.96 / 月</td>
        <td class="num">$0.96 / 月</td>
      </tr>
      <tr>
        <td>CloudFront / S3 (7 日失効) / SSM Parameter Store / Session Manager</td>
        <td class="num">無料枠内</td>
        <td class="num">&lt; $0.01</td>
        <td class="num">&lt; $0.01</td>
      </tr>
      <tr class="total">
        <td>AWS 合計 (稼働 1 時間あたり約 $0.016)</td>
        <td class="num">—</td>
        <td class="num">$12.49 / 月</td>
        <td class="num">$0.96 / 月</td>
      </tr>
      <tr>
        <td>Google Colab T4 消費実績 (最終構成 E2E 5 通話 1 回)</td>
        <td class="num">約 1 CU / 時 (推定)</td>
        <td class="num" colspan="2">0.14 CU / 回 (起動 ~7 分 + E2E 5 通話 + 停止)</td>
      </tr>
    </tbody>
  </table>
  <div class="tbl-note">注: T4g は無制限クレジットモードのため、vCPU ベースラインを継続超過した場合は $0.04 / vCPU 時が加算される。CloudFront 無料枠 (月 1 TB、1,000 万リクエスト) の範囲内。</div>
</div>

<h2><span class="secno">9.2</span>現在の停止状態および残存課題</h2>
<p>
  検証完了時点で、Google Colab の稼働セッションは 0 件 (<code>colab sessions</code> 空を確認済み)、AWS 上の EC2 は <code>pva-relay</code> 1 台のみで <code>stopped</code> 状態 (<code>https://d1pm0nebqi671x.cloudfront.net/healthz</code> は停止時 S3 オリジン由来の HTTP 403 を返却)、ローカルおよびリモート <code>origin/main</code> は最新コミットまで同期済みである。今後の運用・改善に向けた残存課題は以下の 5 点である。
</p>
<ol>
  <li><b>ブラウザ経路における応答遅延 (4.435 秒) の要因切り分け:</b> 電話経路 E2E (2.659 秒) との差約 1.78 秒について、挨拶割り込み連続条件の影響か AudioWorklet / <code>JitterBuffer</code> (プリバッファ 100 ms) 側の要因かを、割り込みなし通常ターンを分離計測して特定する必要がある。</li>
  <li><b>非 Chromium ブラウザおよびスピーカー実機エコー評価:</b> ブラウザ自動検証は Chromium のみで実施した。Firefox・Safari での AudioWorklet 動作、およびヘッドホン未使用時の実スピーカー音響エコーによる誤割り込み耐性は未検証である。</li>
  <li><b>1 時間超の Colab 連続稼働と複数 VM 識別:</b> Colab VM のアクセストークン有効期限は 1 時間であり、1 時間超の連続稼働挙動は未実測である。また <code>relay /healthz</code> の <code>idle_bridges</code> は接続元 VM を識別しないため、将来複数 Colab VM を同時収容する場合は識別子付与が必要となる。</li>
  <li><b>Twilio 着信 Webhook の停止中挙動:</b> 実番号 <code>+81 50-1809-7600</code> の着信先は CloudFront (<code>/twiml</code>) のままであり、AWS 停止中の着信は 403 で切断される。停止中の案内が必要な場合は既定デモ (<code>https://demo.twilio.com/welcome/voice/</code>) 等へ切替える運用を要する。</li>
  <li><b>応答品質と遅延のさらなる改善余地:</b> 最終構成の 2.659 秒のうち最大要因は VAD 無音待ち (0.783 s) と STT (0.722 s)、次いで TTS 先頭無音約 0.26 秒を含む下り伝送 (0.470 s) である。TTS 先頭無音のトリミング、VAD 閾値調整、および Whisper 無音ハルシネーションや <code>gemma3:4b</code> の事実創作を抑えるプロンプト・入力ガードが次の改善候補である。</li>
</ol>

<!-- ============================ SECTION 10 ============================ -->
<h1><span class="secno">10.</span>追加検証：AWS 中継の ECS Fargate + CloudFront VPC Origin 移行評価</h1>
<p>
  当初の最終構成（第 2 章）では AWS 側の中継に単一 EC2 (<code>t4g.micro</code>) を採用したが、EC2 ではなくマネージドコンテナ基盤である <b>Amazon ECS (Fargate)</b> で代替できないかという追加検討を受け、2026 年 12 月 4 日に東京リージョンで実機検証を実施した (詳細記録: <code>docs/ecs-verification.md</code>)。Amazon CloudFront の <b>VPC Origin</b> (2026 年 5 月より WebSocket 公式対応) が指定できるバックエンドは NLB・ALB・EC2 の 3 種に限られるため、ECS 利用時は前段に内部 LB の配置が必須となる。本検証では既存の本番環境 (<code>infra/terraform/</code> および <code>d1pm0nebqi671x.cloudfront.net</code>) に一切触れず、独立した検証用 Terraform (<code>infra/terraform-ecs-verify/</code>, 36 リソース) で <b>Internal NLB (1 AZ)</b> と <b>Internal ALB (2 AZ)</b> の両構成を同一条件で構築・計測し、完了後に両スタックとも完全に <code>destroy</code> した (残存リソース 0 件・本番無傷を確認済み)。
</p>

<h2><span class="secno">10.1</span>検証構成・IAM 要件およびコスト比較</h2>
<p>
  検証構成のトポロジを図 10 に示す。コストとセキュリティを両立させるため、内部 LB をプライベートサブネットへ配置して CloudFront VPC Origin 経由の閉域トラフィックのみを受信しつつ、Fargate タスク (ARM64, 0.25 vCPU / 512 MiB) はパブリックサブネット (<code>assign_public_ip = true</code>) へ配置して NAT Gateway (月 $45 超) および VPC Endpoint 4 種 (月 $41) を完全に不要化した。タスクのセキュリティグループは LB SG からの TCP 8080 のみ許可するため、パブリック IP 経由の直接アクセスは遮断される。また <code>relay</code> の <code>BridgePool</code> は単一プロセスのインメモリ状態であるため、<code>desired_count = 1</code>・<code>deployment_minimum_healthy_percent = 0</code>・<code>deployment_maximum_percent = 100</code> を必須とした。
</p>

<figure>
  <div class="fig-frame">
    {fig_ecs_vpc_origin()}
  </div>
  <figcaption><b>図 10:</b> 追加検証した CloudFront VPC Origin + Internal NLB / ALB + ECS Fargate ARM64 構成。LB は <code>CloudFront-VPCOrigins-Service-SG</code> からの TCP 80 のみ許可し、Fargate タスクは LB SG からの TCP 8080 のみ許可することで NAT・VPC Endpoint ゼロと公開 IP 直接到達遮断を両立する。</figcaption>
</figure>

<ul>
  <li><b>実装上の技術要件:</b> CloudFront VPC Origin は初回作成時に VPC 内に <code>CloudFront-VPCOrigins-Service-SG</code> を自動生成するため、LB SG のインバウンドは同 SG を data source 経由で参照する。NLB の IP ターゲットグループは <code>preserve_client_ip = "false"</code>・<code>connection_termination = true</code>・<code>deregistration_delay = 10</code> を明示し、ALB は <code>idle_timeout = 300</code> とした。AZ は VPC Origin 非対応の <code>apne1-az3</code> を避け、NLB は 1 AZ (<code>apne1-az4</code>)、ALB は 2 AZ (<code>apne1-az4</code>, <code>apne1-az1</code>) を用いた。</li>
  <li><b>IAM 権限要件 (管理者による反映済み):</b> ECS 適用には (1) <code>pva-operator</code> 許可セットの <code>iam:PassRole</code> 条件に <code>ecs-tasks.amazonaws.com</code> を追加すること、(2) 権限境界 <code>pva-boundary</code> (v2) に ECR pull (<code>ecr:GetAuthorizationToken</code>, <code>BatchCheckLayerAvailability</code>, <code>GetDownloadUrlForLayer</code>, <code>BatchGetImage</code>) および CloudWatch Logs (<code>logs:CreateLogStream</code>, <code>logs:PutLogEvents</code>) を追加することが必須であった。</li>
</ul>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 18:</b> AWS 中継構成のコスト比較 (東京リージョン, AWS Price List 2026-11-25〜12-03 版, 月 730 時間)</div>
  <table class="booktabs dense">
    <thead>
      <tr>
        <th style="width:34%;">構成</th>
        <th class="num" style="width:13%;">1 時間単価</th>
        <th class="num" style="width:16%;">24h 稼働月額</th>
        <th class="num" style="width:18%;">停止① (LB 残置<br><code>desired=0</code>)</th>
        <th class="num" style="width:19%;">停止② (LB・VPC<br>Origin も削除)</th>
      </tr>
    </thead>
    <tbody>
      <tr class="highlight">
        <td><b>ECS Fargate ARM64 + Internal NLB (ECS 推奨)</b></td>
        <td class="num"><b>$0.0416</b></td>
        <td class="num"><b>$30.5</b></td>
        <td class="num">$17.7</td>
        <td class="num"><b>約 $0.05</b></td>
      </tr>
      <tr>
        <td>ECS Fargate ARM64 + Internal ALB</td>
        <td class="num">$0.0416</td>
        <td class="num">$30.5</td>
        <td class="num">$17.7</td>
        <td class="num">約 $0.05</td>
      </tr>
      <tr>
        <td>ECS Fargate Spot ARM64 + LB (概算・非推奨)</td>
        <td class="num">$0.0330</td>
        <td class="num">$24.3</td>
        <td class="num">$17.7</td>
        <td class="num">約 $0.05</td>
      </tr>
      <tr>
        <td><b>当初 EC2 <code>t4g.micro</code> (LB なし・現行)</b></td>
        <td class="num"><b>$0.0158</b></td>
        <td class="num"><b>$12.49</b></td>
        <td class="num"><b>$0.96</b> (EBS)</td>
        <td class="num">—</td>
      </tr>
      <tr>
        <td>ECS on EC2 <code>t4g.micro</code> + Internal LB</td>
        <td class="num">$0.0401</td>
        <td class="num">$32.3</td>
        <td class="num">$20.6</td>
        <td class="num">$2.88 (EBS 30 GB)</td>
      </tr>
    </tbody>
  </table>
  <div class="tbl-note">注: ECS Fargate ARM64 (0.25 vCPU / 0.5 GB) の内訳は Fargate 月 $9.00 + LB 時間課金 月 $17.74 + タスク公開 IPv4 月 $3.65 (LCU/NLCU は実用負荷で月 $0.1 未満)。停止②運用時の EC2 との損益分岐点は <code>(0.96 - 0.05) / (0.0416 - 0.0158) ≒ 月 35 時間</code> (停止時 $0.05 を無視すると約 37 時間)。Fargate Spot は中断時に通話と待機 <code>bridge</code> を全喪失するため月 $6 節約の割に合わず非推奨。</div>
</div>

<h3>ECS タスクをプライベートサブネットへ配置する場合の経路・コスト比較</h3>
<p>
  技術的には ECS Fargate タスク自体もプライベートサブネットへ配置可能であり、ワークロードへのパブリック IP 非付与を徹底できる。ただし起動・稼働時に <b>ECR</b> (<code>ecr.api</code>, <code>ecr.dkr</code>, S3)・<b>SSM</b> (<code>ssm</code>)・<b>CloudWatch Logs</b> (<code>logs</code>) への外向き HTTPS 通信が必須となるため、パブリックサブネット + SG 閉鎖案に比べて追加経路コストが発生する (表 19)。コンプライアンス上タスクへのパブリック IP 付与が禁止される場合は <b>VPC Endpoint 4 種 + S3 Gateway EP (無料)</b> が王道となる (間欠稼働で停止時に EP も LB・VPC Origin と共に削除すれば停止中約 $0.05/月・稼働単価 $0.0926/h)。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 19:</b> ECS タスク配置 (パブリック vs. プライベートサブネット) と外向き経路別コスト比較 (東京, 月 730 時間)</div>
  <table class="booktabs dense">
    <thead>
      <tr>
        <th style="width:35%;">タスク配置と外向き経路</th>
        <th class="num" style="width:20%;">純増コスト / 月</th>
        <th class="num" style="width:14%;">24h 合計/月</th>
        <th style="width:31%;">特徴・トレードオフ</th>
      </tr>
    </thead>
    <tbody>
      <tr class="highlight">
        <td><b>パブリックサブネット + 公開 IP (本検証構成)</b></td>
        <td class="num">基準 (IPv4 $3.65 込)</td>
        <td class="num"><b>$30.5</b></td>
        <td>最安。タスク SG は LB:8080 のみ許可のため外部直接到達は不可 (実測確認済)。</td>
      </tr>
      <tr>
        <td>プライベートサブネット + VPC Endpoint 4 種<br>(<code>ecr.api</code>, <code>ecr.dkr</code>, <code>ssm</code>, <code>logs</code> ×1 AZ + S3 無料)</td>
        <td class="num">+$37.23<br>(EP $40.88 − IPv4 $3.65)</td>
        <td class="num">$67.7</td>
        <td>完全閉域 (非インターネット経由)。ただし EP 固定費だけで Fargate+LB 合計を上回る。</td>
      </tr>
      <tr>
        <td>プライベートサブネット + NAT Gateway (1 AZ)</td>
        <td class="num">+$41.61+<br>(NAT $45.26 + 転送 − IPv4)</td>
        <td class="num">$72.1+</td>
        <td>構成は単純だが最も高価。</td>
      </tr>
      <tr>
        <td>プライベートサブネット + NAT インスタンス<br>(<code>fck-nat t4g.nano</code>)</td>
        <td class="num">+$4.09<br>(EC2+IPv4+EBS $7.74 − IPv4)</td>
        <td class="num">$34.6</td>
        <td>安価だが、EC2 保守を無くすための ECS 移行なのに NAT 用 EC2 が復活し本末転倒。</td>
      </tr>
    </tbody>
  </table>
</div>

<h2><span class="secno">10.2</span>実測性能比較 (Internal NLB 1 AZ vs. Internal ALB 2 AZ)</h2>
<p>
  同一の <code>relay</code> ARM64 イメージ (manifest <code>sha256:f587d836…</code>) に対し、ベンチマークスクリプト (<code>tools/ecs_verify_bench.py</code>)、直接アクセス遮断試験、ローカル <code>compose.local.yml</code> (LiveKit + agent + mock models + bridge) を検証 CloudFront へ接続した電話 E2E (5 通話) およびブラウザ E2E、ならびに <code>aws ecs stop-task</code> からの障害復旧時間を実測した (表 20)。両構成とも全検証項目に合格した。
</p>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 20:</b> ECS Fargate + CloudFront VPC Origin 実測性能比較 (NLB 1 AZ vs. ALB 2 AZ)</div>
  <table class="booktabs dense">
    <thead>
      <tr>
        <th style="width:38%;">計測項目</th>
        <th style="width:31%;">Internal NLB (1 AZ, TCP:80)</th>
        <th style="width:31%;">Internal ALB (2 AZ, HTTP:80)</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><code>GET /healthz</code> TTFB (N=30, p50 / p95 / p99)</td>
        <td class="mono">10.47 / 52.83 / 56.60 ms</td>
        <td class="mono">10.99 / 26.43 / 45.78 ms</td>
      </tr>
      <tr>
        <td><code>POST /twiml</code> 正常署名 TTFB (N=30, HTTP 200)</td>
        <td class="mono">13.58 / 19.16 / 19.68 ms</td>
        <td class="mono">10.98 / 17.48 / 18.02 ms</td>
      </tr>
      <tr>
        <td><code>POST /twiml</code> 誤署名 TTFB (N=30, HTTP 403)</td>
        <td class="mono">10.25 / 18.57 / 19.64 ms</td>
        <td class="mono">10.00 / 14.76 / 15.59 ms</td>
      </tr>
      <tr class="highlight">
        <td><b>WebSocket エコー RTT (N=50, p50 / p95 / p99)</b></td>
        <td class="mono"><b>15.96 / 16.62 / 16.93 ms</b></td>
        <td class="mono"><b>15.09 / 16.19 / 17.58 ms</b></td>
      </tr>
      <tr class="highlight">
        <td><b>20 ms フレーム到着間隔ジッタ (N=249) / 欠落 / 40 ms 超</b></td>
        <td class="mono"><b>0.27 / 1.24 / 3.69 ms</b> · 欠落 0 · 0 回</td>
        <td class="mono"><b>0.39 / 2.23 / 3.78 ms</b> · 欠落 0 · 0 回</td>
      </tr>
      <tr>
        <td>アイドル WS 維持 (20 s heartbeat) / <code>/bridge</code> 誤トークン</td>
        <td><b>65.02 s</b> (PONG 4 回) / HTTP 403</td>
        <td><b>65.01 s</b> (PONG 4 回) / HTTP 403</td>
      </tr>
      <tr>
        <td>Fargate 公開 IP <code>:8080</code> 直接 <code>curl</code></td>
        <td>タイムアウト (5.033 s, exit 28)</td>
        <td>タイムアウト (5.001 s, exit 28)</td>
      </tr>
      <tr class="highlight">
        <td><b>電話 E2E (5 通話, ローカル mock + bridge)</b></td>
        <td><b>5/5 合格</b> · 応答 <b>0.907 s</b> (0.892–0.917)<br>割り込み <code>clear</code> <b>0.838 s</b> (0.826–0.860)</td>
        <td><b>5/5 合格</b> · 応答 <b>0.924 s</b> (0.897–0.950)<br>割り込み <code>clear</code> <b>0.854 s</b> (0.833–0.859)</td>
      </tr>
      <tr>
        <td>ブラウザ E2E (正常系 / <code>wrong-key</code>)</td>
        <td>合格 (ペース 100.1%) / 0.4 s 拒否 (bridge 非消費)</td>
        <td>合格 (ペース 100.1%) / 0.5 s 拒否 (bridge 非消費)</td>
      </tr>
      <tr>
        <td>障害復旧 (<code>StopTask</code> → <code>idle_bridges == 2</code>)</td>
        <td><b>199.703 s</b> (旧タスク停止 144.5 s + 起動 30 s)</td>
        <td><b>100.828 s</b> (旧タスク停止 59.6 s + 起動 28 s)</td>
      </tr>
      <tr>
        <td>CloudFront VPC Origin 作成時間 (参考)</td>
        <td>10 分 14 秒</td>
        <td>8 分 9 秒</td>
      </tr>
    </tbody>
  </table>
  <div class="tbl-note">注: ブラウザ E2E のフレーム送出ペースは、WSL 環境の壁時計逆行 (1.698 s) による誤判定を避けるため単調時計計測版で両構成を統一測定した。NLB と ALB の性能差 (数 ms〜17 ms) は各 1 回・N=30〜50 測定の揺らぎの範囲内である。障害復旧の差は新タスク起動時間 (30 s vs 28 s) ではなく旧タスク停止完了待ち (144.5 s vs 59.6 s) に起因し、原因は未確定。</div>
</div>

<h2><span class="secno">10.3</span>当初 EC2 構成に対するコスト以外のメリット・デメリット総合評価</h2>
<p>
  実測データに基づき、当初の EC2 <code>t4g.micro</code> 構成に対する ECS Fargate + CloudFront VPC Origin 構成の<b>コスト以外のメリット・デメリット</b> (特に音声応答遅延・リアルタイム性・運用性・障害耐性) を表 21 に整理する。
</p>

<div class="table-wrap-flow">
  <div class="tbl-cap"><b>表 21:</b> 当初 EC2 構成に対する ECS Fargate + VPC Origin 構成のコスト外トレードオフ比較</div>
  <table class="booktabs dense">
    <thead>
      <tr>
        <th style="width:17%;">評価軸</th>
        <th style="width:39%;">ECS + VPC Origin 側のメリット</th>
        <th style="width:44%;">ECS + VPC Origin 側のデメリット / 注意点 (当初 EC2 が優位な点)</th>
      </tr>
    </thead>
    <tbody>
      <tr class="highlight">
        <td><b>音声応答の遅延・<br>リアルタイム性</b></td>
        <td>
          CloudFront VPC Origin + 内部 LB 経由の WS 往復 RTT は <b>15.1–16.0 ms</b> (p95 16.2–16.6 ms)、20 ms フレーム到着ジッタは <b>0.27–0.39 ms</b> (欠落 0・40 ms 超 0)。ローカルモック基準 (0.848 s) に対する電話 E2E 応答増分は <b>+59 ms (NLB) / +76 ms (ALB)</b>、割り込み <code>clear</code> 増分は <b>+8〜24 ms</b> に留まる。Colab 実モデル総応答 (2.659 s) 比で <b>約 0.6%</b> であり、<b>体感できる音声遅延悪化や音途切れは生じない</b>。
        </td>
        <td>
          LB 1 ホップ増える構造上の最小往復増 (1 ms 未満〜数 ms) は原理的に残る。なお今回の実測はローカルモック基準および過去 EC2 実モデル記録との比較であり、EC2 と ECS を同一時間帯に並走させた直接比較は未実施である。
        </td>
      </tr>
      <tr>
        <td><b>OS 保守・<br>デプロイ運用</b></td>
        <td>
          <span class="ok-hi">OS パッチ・AL2023 AMI 更新・Docker ホスト保守が完全に不要。</span><code>bootstrap.sh</code>・<code>remote-deploy.sh</code>・S3 リリース tarball・SSM Run Command を廃止し、ECR へのイミュータブルなコンテナイメージ push + ECS サービス更新へ統一できる。
        </td>
        <td>
          手元が x86_64 環境のため ARM64 イメージの <code>docker buildx</code> (QEMU) ビルドと ECR push 工程が増える。また ECS <code>secrets</code> は参照先 SSM パラメーターが 1 つでも欠けると起動失敗するため、<code>TWILIO_AUTH_TOKEN</code> 未設定時の空値管理を厳格化する必要がある。
        </td>
      </tr>
      <tr>
        <td><b>ネットワーク閉域性・<br>セキュリティ境界</b></td>
        <td>
          <span class="ok-hi">オリジン経路を VPC Origin で完全閉域化。</span>内部 LB にパブリック IP が存在せず、<code>CloudFront-VPCOrigins-Service-SG</code> からのみ受信する。タスク公開 IP <code>:8080</code> への直接接続遮断を実機確認済みで、EC2 停止時に必要だった「旧 IP 再利用回避の S3 退避」も不要になる。
        </td>
        <td>
          IAM 権限の範囲が広がる。管理者が <code>pva-operator</code> の <code>iam:PassRole</code> を <code>ecs-tasks.amazonaws.com</code> へ拡張し、<code>pva-boundary</code> (v2) へ ECR pull と CloudWatch Logs 権限を追加する前提が要る。
        </td>
      </tr>
      <tr>
        <td><b>起動・停止の<br>所要時間 (敏捷性)</b></td>
        <td>
          LB を残置したまま <code>desired_count</code> だけ 0↔1 切替する場合は 1〜2 分程度で復帰できる (ただし停止中も LB 費用 $17.7/月が発生)。
        </td>
        <td>
          <span class="err-hi">停止時に LB と VPC Origin を削除する低コスト運用では、起動のたびに +10〜15 分</span> (VPC Origin 作成 8〜10 分 + CloudFront 配信反映 3 分強) の待ち時間が増える。停止時も配信更新完了 (<code>wait_for_deployment=true</code>) と CloudFront 管理 ENI の解放待ちが必要で、数分で起動・即停止できる EC2 に大きく劣る。
        </td>
      </tr>
      <tr>
        <td><b>障害復旧と<br>更新時の瞬断</b></td>
        <td>
          <span class="ok-hi">コンテナや基盤異常時の自己修復が自動化される。</span>ECS が自動で代替タスクを起動し、LB ヘルスチェック (<code>/healthz</code>) 通過後にトラフィックを戻す。
        </td>
        <td>
          <span class="err-hi">インメモリ <code>BridgePool</code> による単一タスク制約 (<code>min 0% / max 100%</code>) のため、無停止ローリング更新ができない。</span>更新・障害のたびに旧タスク停止完了後に新タスクが起動し、実測で <b>100.8 s (ALB)〜199.7 s (NLB)</b> の通話不能区間が発生する (EC2 の <code>compose up -d</code> 切替は数秒〜十数秒)。
        </td>
      </tr>
      <tr>
        <td><b>構成の単純さと<br>デバッグ容易性</b></td>
        <td>
          CloudWatch Logs (<code>awslogs</code>) へログが標準集約され、ALB 選択時は L7 アクセスログや 5xx・ターゲット単位メトリクスを標準取得できる。
        </td>
        <td>
          Terraform 管理リソースが <b>24 → 36 リソース</b> へ増加 (ALB 時は 2 AZ サブネットも必須)。また EC2 のように SSM Session Manager でホストへ直接入って即時調査ができず、障害調査は CloudWatch Logs 中心となる (対話調査には ECS Exec 設定が別途必要)。
        </td>
      </tr>
    </tbody>
  </table>
</div>

<div class="remark">
  <b>総合判断（当初 EC2 vs. ECS Fargate + VPC Origin）:</b> 音声応答の遅延・ジッタ・割り込み応答性において ECS + VPC Origin 構成は実用上まったく問題なく、NLB と ALB の性能差も誤差範囲であった。したがって選定基準は<b>稼働パターンと運用優先度</b>に帰着する。(1) <b>24 時間常時稼働</b>、または検証時に数分で素早く起動・停止したい場合は、月額 2.4 倍安価 ($12.49 vs $30.5) かつ構成が単純 (24 リソース) な<b>当初 EC2 構成</b>が優れる。(2) <b>月 35 時間未満の間欠稼働</b>で、OS 保守の排除・イミュータブルコンテナデプロイ・閉域オリジン化を重視する場合は、<b>ECS Fargate ARM64 + Internal NLB (1 AZ) + CloudFront VPC Origin</b> が最も適している (ただし起動 +10〜15 分と更新時 2〜3 分の瞬断を許容する前提)。
</div>

<!-- ============================ APPENDIX A ============================ -->
<h1><span class="secno">付録 A.</span>ファイル構成および運用コマンドリファレンス</h1>

<div class="table-wrap">
  <div class="tbl-cap"><b>表 22:</b> 最終リポジトリの主要ディレクトリおよびファイル構成</div>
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
        <td>WebSocket 中継・ブラウザ通話配信 (FastAPI)。<code>app/main.py</code> (<code>OriginSecretMiddleware</code>, <code>/twiml</code>, <code>/twilio</code>, <code>/browser/ws</code>, <code>/bridge</code>)、<code>app/pool.py</code>、<code>app/twilio_signature.py</code>、<code>app/static/</code> (<code>audio.js</code>, <code>phone-worklet.js</code>, <code>call.js</code>, <code>app.js</code>)。</td>
      </tr>
      <tr>
        <td class="mono">voice-infra/bridge/</td>
        <td>音声変換ブリッジ。<code>warmup.py</code> (起動時予行通話)、<code>pool.py</code> (待機 WSS)、<code>events.py</code>、<code>ulaw.py</code> (LUT コーデック)、<code>call.py</code>、<code>outbound.py</code> (20 ms ペーサー)、<code>livekit_leg.py</code>。</td>
      </tr>
      <tr>
        <td class="mono">voice-infra/agent/, livekit.yaml</td>
        <td>LiveKit Agents 1.9 日本語ワーカー (<code>main.py</code>, <code>session.py</code>) およびローカル・Colab 共通の単一ノード LiveKit 設定。</td>
      </tr>
      <tr>
        <td class="mono">colab/gateway/, colab/ops/</td>
        <td>OpenAI 互換モデルゲートウェイ (<code>app.py</code>, <code>engines.py</code>, <code>start.py</code>, <code>install_ollama.sh</code>) および Colab オールインワン起動・停止・E2E 自動化 (<code>ops.py</code>, <code>lifecycle.py</code>, <code>remote_serve.py</code>)。</td>
      </tr>
      <tr>
        <td class="mono">infra/terraform/, infra/terraform-ecs-verify/, infra/ops/, infra/iam/</td>
        <td>本番 AWS 24 リソース定義 (<code>network.tf</code>, <code>compute.tf</code>, <code>edge.tf</code>, <code>artifacts.tf</code>, <code>moved.tf</code>, <code>bootstrap.sh</code>)、ECS 移行検証用独立スタック (<code>lb_type=nlb|alb</code>, 36 リソース)、冪等スクリプト (<code>stack.sh</code>, <code>remote-deploy.sh</code>, <code>terraform.sh</code>)、権限境界 (<code>pva-boundary.json</code>)。</td>
      </tr>
      <tr>
        <td class="mono">tools/, tools/browser_e2e/</td>
        <td>偽 Twilio クライアント・電話 E2E (<code>e2e.py</code>)、ECS ベンチマーク (<code>ecs_verify_bench.py</code>)、モックモデル (<code>mock_models/</code>)、Playwright ブラウザ E2E (<code>browser_e2e/e2e.py</code>)、発話標本取得・VAD 確認スクリプト。</td>
      </tr>
      <tr>
        <td class="mono">docs/milestone-1〜4.md, docs/ecs-verification.md, docs/reports/</td>
        <td>各マイルストーン設計・実験・検証記録、ECS+VPC Origin 追加検証レポート、および本報告書生成スクリプト (<code>make_final_report.py</code>, <code>diagrams.py</code>)。</td>
      </tr>
    </tbody>
  </table>
</div>

<h2>A.1 本番スタックの起動・停止・自動 E2E (AWS → Colab の順)</h2>
<pre># 1. AWS (relay) 起動 (秘密反映 → 差分確認 → 起動・配備・/healthz 検証・state push)
aws sso login --profile pva
infra/ops/stack.sh secrets &amp;&amp; infra/ops/stack.sh plan on &amp;&amp; infra/ops/stack.sh up
# 2. Colab (gateway + livekit-server + agent + bridge) 起動・状態確認・E2E・停止
export PYTHON_KEYRING_BACKEND=keyrings.alt.file.PlaintextKeyring
cd colab/ops
uv run python ops.py up          # T4 確保 → 5 段階起動 → idle_bridges==2 → PUBLIC_URL
uv run python ops.py status      # 6 状態 (absent/creating/provisioning/serving/stopping/stranded)
uv run python ops.py e2e         # VM 起動 → CloudFront 経由 5 通話 E2E → check-log → 停止
uv run python ops.py down        # VM 停止 → colab sessions 消滅 &amp; idle_bridges==0 待機
# 3. 終了時は Colab 停止後に AWS も停止
infra/ops/stack.sh down</pre>

<h2>A.2 ブラウザ E2E・単体テスト一括実行および本報告書の再生成</h2>
<pre># 本番 CloudFront 経由ブラウザ E2E (正常 7+1 条件および不正キー拒否)
set -a; . ~/.config/phone-voice-agent/secrets.env; set +a
URL=https://d1pm0nebqi671x.cloudfront.net/browser/
(cd tools/browser_e2e &amp;&amp; uv run python e2e.py --url "$URL" --screenshots /tmp/browser-prod)
(cd tools/browser_e2e &amp;&amp; uv run python e2e.py --url "$URL" --expect-error wrong-key)

# 全単体・契約テスト (Python 123 件 + JS 20 件 = 143 件) および本報告書 PDF 再生成
for d in relay voice-infra/bridge voice-infra/agent tools colab/gateway colab/ops; do
  (cd "$d" &amp;&amp; uv run pytest)
done
node --test relay/tests/*.test.js
tools/browser_e2e/.venv/bin/python docs/reports/make_final_report.py \\
  docs/reports/final-report-2026-11-29.pdf</pre>

</body>
</html>
"""
    replacements = {
        "__CSS__": css,
        "{fig_system_architecture()}": fig_system_architecture(),
        "{fig_relay_internals()}": fig_relay_internals(),
        "{fig_browser_pipeline()}": fig_browser_pipeline(),
        "{fig_bridge_pipeline()}": fig_bridge_pipeline(),
        "{fig_agent_gateway()}": fig_agent_gateway(),
        "{fig_seq_call_setup()}": fig_seq_call_setup(),
        "{fig_seq_turn_bargein()}": fig_seq_turn_bargein(),
        "{fig_colab_lifecycle()}": fig_colab_lifecycle(),
        "{fig_latency_breakdown()}": fig_latency_breakdown(),
        "{fig_ecs_vpc_origin()}": fig_ecs_vpc_origin(),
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
