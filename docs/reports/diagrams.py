"""TikZ-inspired monochrome/slate vector SVG diagrams for the final technical report.

Reflects the final production architecture (AWS CloudFront + relay only; all-in-one
Colab T4 VM running bridge, livekit-server, agent, gateway and Ollama over 127.0.0.1;
browser call UI served directly by relay over Media Streams with zero external SaaS).
"""

from __future__ import annotations

SVG_DEFS = """
<defs>
  <marker id="arr" viewBox="0 0 10 8" refX="9" refY="4" markerWidth="6.5" markerHeight="5.2" orient="auto-start-reverse">
    <path d="M 0 0.8 L 9.5 4 L 0 7.2 L 2 4 z" fill="#1e293b"/>
  </marker>
  <marker id="arr-muted" viewBox="0 0 10 8" refX="9" refY="4" markerWidth="6.5" markerHeight="5.2" orient="auto-start-reverse">
    <path d="M 0 0.8 L 9.5 4 L 0 7.2 L 2 4 z" fill="#64748b"/>
  </marker>
  <marker id="arr-navy" viewBox="0 0 10 8" refX="9" refY="4" markerWidth="6.5" markerHeight="5.2" orient="auto-start-reverse">
    <path d="M 0 0.8 L 9.5 4 L 0 7.2 L 2 4 z" fill="#1a365d"/>
  </marker>
  <marker id="arr-red" viewBox="0 0 10 8" refX="9" refY="4" markerWidth="6.5" markerHeight="5.2" orient="auto-start-reverse">
    <path d="M 0 0.8 L 9.5 4 L 0 7.2 L 2 4 z" fill="#8b1e24"/>
  </marker>
</defs>
"""


def _pill(cx: float, cy: float, w: float, h: float, text: str, cls: str = "svg-s", bg: str = "#ffffff") -> str:
    return (
        f'<rect x="{cx - w/2:.1f}" y="{cy - h/2:.1f}" width="{w:.1f}" height="{h:.1f}" '
        f'rx="1.5" fill="{bg}" fill-opacity="0.95"/>'
        f'<text x="{cx:.1f}" y="{cy + 3.0:.1f}" text-anchor="middle" class="{cls}">{text}</text>'
    )


def fig_system_architecture() -> str:
    """図1: 最終システム全体アーキテクチャおよびネットワークトポロジ (AWS relay 単一構成 + Colab 完結)."""
    return f"""
<svg viewBox="0 0 760 452" width="100%" xmlns="http://www.w3.org/2000/svg" class="tikz">
  {SVG_DEFS}
  <!-- Top Left: Callers (Phone + Browser) -->
  <rect x="8" y="8" width="104" height="44" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.1"/>
  <text x="60" y="26" text-anchor="middle" class="svg-b">発信者 (PSTN)</text>
  <text x="60" y="40" text-anchor="middle" class="svg-s">+81 50-1809-7600</text>

  <rect x="136" y="8" width="140" height="44" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.1"/>
  <text x="206" y="24" text-anchor="middle" class="svg-b">Twilio Voice</text>
  <text x="206" y="36" text-anchor="middle" class="svg-m">POST /twiml · WS /twilio</text>
  <text x="206" y="47" text-anchor="middle" class="svg-s">μ-law 8 kHz · 20 ms JSON</text>

  <rect x="136" y="64" width="140" height="44" rx="2" fill="#ffffff" stroke="#1a365d" stroke-width="1.0"/>
  <text x="206" y="80" text-anchor="middle" class="svg-b-navy">ブラウザ通話クライアント</text>
  <text x="206" y="92" text-anchor="middle" class="svg-m">GET /browser/ · /browser/ws</text>
  <text x="206" y="103" text-anchor="middle" class="svg-s">AudioWorklet · BROWSER_KEY</text>

  <line x1="112" y1="30" x2="134" y2="30" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <text x="123" y="24" text-anchor="middle" class="svg-s">音声</text>

  <!-- CloudFront -->
  <rect x="338" y="14" width="228" height="68" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="1.3"/>
  <text x="452" y="32" text-anchor="middle" class="svg-b-navy">Amazon CloudFront (TLS 終端)</text>
  <text x="452" y="46" text-anchor="middle" class="svg-m">d1pm0nebqi671x.cloudfront.net</text>
  <text x="452" y="59" text-anchor="middle" class="svg-s">CachingDisabled · X-Origin-Secret 付与</text>
  <text x="452" y="72" text-anchor="middle" class="svg-s">Auth / Signature / WS ヘッダー透過転送</text>

  <!-- Caller -> CloudFront -->
  <line x1="276" y1="30" x2="336" y2="30" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)" marker-start="url(#arr)"/>
  <text x="306" y="22" text-anchor="middle" class="svg-m">HTTPS/WSS</text>
  <path d="M 276 86 L 306 86 L 306 60 L 336 60" fill="none" stroke="#1a365d" stroke-width="1.1" marker-end="url(#arr-navy)" marker-start="url(#arr-navy)"/>
  <text x="306" y="98" text-anchor="middle" class="svg-s-navy">同一 JSON</text>

  <!-- Top Right: AWS Ops / SSM / S3 -->
  <rect x="586" y="8" width="166" height="170" rx="3" fill="#ffffff" stroke="#64748b" stroke-width="1.0"/>
  <text x="669" y="25" text-anchor="middle" class="svg-b">運用・配布・秘密管理</text>
  <rect x="596" y="34" width="146" height="36" rx="2" fill="#f8fafc" stroke="#94a3b8" stroke-width="0.8"/>
  <text x="669" y="48" text-anchor="middle" class="svg-b">SSM Parameter Store</text>
  <text x="669" y="61" text-anchor="middle" class="svg-m">/phone-voice-agent/relay/*</text>

  <rect x="596" y="78" width="146" height="36" rx="2" fill="#f8fafc" stroke="#94a3b8" stroke-width="0.8"/>
  <text x="669" y="92" text-anchor="middle" class="svg-b">S3 (pva-artifacts-*)</text>
  <text x="669" y="105" text-anchor="middle" class="svg-s">releases/&lt;sha&gt;.tar.gz (7日失効)</text>

  <rect x="596" y="122" width="146" height="46" rx="2" fill="#f8fafc" stroke="#94a3b8" stroke-width="0.8"/>
  <text x="669" y="136" text-anchor="middle" class="svg-b">IAM Boundary &amp; SSM</text>
  <text x="669" y="149" text-anchor="middle" class="svg-s">pva-boundary · SSH 非開放</text>
  <text x="669" y="161" text-anchor="middle" class="svg-s">stack.sh → RunShellScript</text>

  <!-- AWS VPC (Slimmed: Public Subnet + relay only) -->
  <rect x="296" y="128" width="276" height="116" rx="3" fill="#fcfcfd" stroke="#334155" stroke-width="1.2"/>
  <text x="304" y="142" class="svg-b">AWS VPC (ap-northeast-1a · Terraform 24)</text>

  <!-- Public Subnet -->
  <rect x="304" y="149" width="260" height="87" rx="2" fill="#f4f7f5" stroke="#475569" stroke-width="0.9" stroke-dasharray="4,2"/>
  <text x="312" y="162" class="svg-s">パブリックサブネット (10.40.0.0/24) · EIP なし</text>

  <rect x="312" y="170" width="244" height="58" rx="2" fill="#ffffff" stroke="#1a365d" stroke-width="1.2"/>
  <text x="434" y="185" text-anchor="middle" class="svg-b-navy">pva-relay (t4g.micro · arm64 · FastAPI)</text>
  <text x="434" y="198" text-anchor="middle" class="svg-m">TCP :80 → :8080  /twiml /twilio /browser/* /bridge</text>
  <text x="434" y="210" text-anchor="middle" class="svg-s">SG: CloudFront Prefix List のみ許可 · BridgePool (FIFO)</text>
  <text x="434" y="222" text-anchor="middle" class="svg-s">稼働 $12.49/月 · 停止 $0.96/月 (停止時 S3 403)</text>

  <!-- CloudFront -> IGW -> relay (routed cleanly at x=524, clear of left headers) -->
  <line x1="524" y1="82" x2="524" y2="100" stroke="#1a365d" stroke-width="1.2"/>
  <text x="518" y="94" text-anchor="end" class="svg-m-navy">HTTP :80 + X-Origin-Secret</text>
  <rect x="478" y="100" width="92" height="17" rx="2" fill="#ffffff" stroke="#1a365d" stroke-width="1.0"/>
  <text x="524" y="111.5" text-anchor="middle" class="svg-m-navy">Internet Gateway</text>
  <line x1="524" y1="117" x2="524" y2="168" stroke="#1a365d" stroke-width="1.2" marker-end="url(#arr-navy)"/>

  <!-- SSM -> relay dashed -->
  <path d="M 586 154 L 558 196" fill="none" stroke="#64748b" stroke-width="0.95" stroke-dasharray="3,2" marker-end="url(#arr-muted)"/>

  <!-- Outbound WSS bridge -> CloudFront (routed cleanly around left of AWS VPC) -->
  <path d="M 93 278 L 93 260 L 286 260 L 286 116 L 368 116 L 368 84" fill="none" stroke="#1a365d" stroke-width="1.35" stroke-dasharray="5,2.5" marker-end="url(#arr-navy)"/>
  <text x="190" y="253" text-anchor="middle" class="svg-s-navy">外向き WSS /bridge ×2 (Bearer BRIDGE_TOKEN)</text>

  <!-- Bottom: All-in-one Google Colab T4 VM -->
  <rect x="8" y="278" width="744" height="168" rx="3" fill="#f8f9fc" stroke="#1a365d" stroke-width="1.3"/>
  <text x="18" y="296" class="svg-b-navy">Google Colab T4 VM 1 台 (RAM ~12.7 GB / VRAM 15 GB / 2 vCPU) — 外部 SaaS (ngrok 等) ゼロ・全内部通信 127.0.0.1 完結</text>
  <text x="742" y="296" text-anchor="end" class="svg-m">colab/ops 自動起動・TTL 自律回収</text>

  <!-- 4 process boxes inside Colab (wide 44-50px gaps for internal arrows) -->
  <rect x="18" y="308" width="148" height="122" rx="2" fill="#ffffff" stroke="#1a365d" stroke-width="1.1"/>
  <text x="92" y="324" text-anchor="middle" class="svg-b-navy">bridge (Python)</text>
  <text x="92" y="338" text-anchor="middle" class="svg-s">起動時 予行通話 (warmup.py)</text>
  <text x="92" y="351" text-anchor="middle" class="svg-s">外向き WSS 待機プール ×2</text>
  <text x="92" y="364" text-anchor="middle" class="svg-s">G.711 μ-law ⇔ int16 LUT</text>
  <text x="92" y="377" text-anchor="middle" class="svg-s">20 ms ペーサー (先行 60 ms)</text>
  <text x="92" y="390" text-anchor="middle" class="svg-s">phone.clear → Twilio clear</text>
  <text x="92" y="405" text-anchor="middle" class="svg-m">heartbeat=20s</text>
  <text x="92" y="418" text-anchor="middle" class="svg-s">VM 唯一の外向き接続</text>

  <rect x="210" y="308" width="120" height="122" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="270" y="324" text-anchor="middle" class="svg-b">livekit-server</text>
  <text x="270" y="338" text-anchor="middle" class="svg-m">v1.13.11 (単一バイナリ)</text>
  <text x="270" y="352" text-anchor="middle" class="svg-m">SHA-256 検証済</text>
  <text x="270" y="367" text-anchor="middle" class="svg-m">WS/API :7880</text>
  <text x="270" y="380" text-anchor="middle" class="svg-m">ICE TCP :7881</text>
  <text x="270" y="393" text-anchor="middle" class="svg-m">ICE UDP :7882</text>
  <text x="270" y="407" text-anchor="middle" class="svg-s">use_external_ip: false</text>
  <text x="270" y="420" text-anchor="middle" class="svg-s">VM 内生成鍵 (外部非露出)</text>

  <rect x="380" y="308" width="146" height="122" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="453" y="324" text-anchor="middle" class="svg-b">agent (Python)</text>
  <text x="453" y="338" text-anchor="middle" class="svg-m">livekit-agents 1.9</text>
  <text x="453" y="351" text-anchor="middle" class="svg-s">Silero VAD (事前ロード)</text>
  <text x="453" y="364" text-anchor="middle" class="svg-s">Multilingual EOU 判定</text>
  <text x="453" y="377" text-anchor="middle" class="svg-s">STT → LLM → TTS 制御</text>
  <text x="453" y="390" text-anchor="middle" class="svg-s">signal_barge_in 判定</text>
  <text x="453" y="405" text-anchor="middle" class="svg-m">Healthcheck :8081/</text>
  <text x="453" y="418" text-anchor="middle" class="svg-m">HF_HUB_OFFLINE=1</text>

  <rect x="572" y="308" width="170" height="122" rx="2" fill="#ffffff" stroke="#1a365d" stroke-width="1.1"/>
  <text x="657" y="324" text-anchor="middle" class="svg-b-navy">gateway + Ollama (GPU)</text>
  <text x="657" y="337" text-anchor="middle" class="svg-m">127.0.0.1:8000 / :11434</text>
  <text x="657" y="352" text-anchor="middle" class="svg-s">STT: faster-whisper turbo (fp16)</text>
  <text x="657" y="365" text-anchor="middle" class="svg-s">LLM: gemma3:4b (Q4_K_M, 4096)</text>
  <text x="657" y="378" text-anchor="middle" class="svg-s">TTS: Style-Bert-VITS2 (24 kHz)</text>
  <text x="657" y="392" text-anchor="middle" class="svg-s">4 往復漸増ウォームアップ済</text>
  <text x="657" y="406" text-anchor="middle" class="svg-m">RAM ~6.5 GB / VRAM ~7.5 GB</text>
  <text x="657" y="419" text-anchor="middle" class="svg-s">3 往復ループバック (0 ms)</text>

  <!-- Internal loopback arrows inside Colab -->
  <line x1="166" y1="369" x2="208" y2="369" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)" marker-start="url(#arr)"/>
  <text x="187" y="361" text-anchor="middle" class="svg-s">WebRTC</text>
  <text x="187" y="381" text-anchor="middle" class="svg-m">8k PCM</text>

  <line x1="330" y1="369" x2="378" y2="369" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)" marker-start="url(#arr)"/>
  <text x="354" y="361" text-anchor="middle" class="svg-s">WebRTC</text>
  <text x="354" y="381" text-anchor="middle" class="svg-m">127.0.0.1</text>

  <line x1="526" y1="369" x2="570" y2="369" stroke="#1a365d" stroke-width="1.1" marker-end="url(#arr-navy)" marker-start="url(#arr-navy)"/>
  <text x="548" y="361" text-anchor="middle" class="svg-m-navy">HTTP</text>
  <text x="548" y="381" text-anchor="middle" class="svg-s-navy">SSE/WAV</text>
</svg>
"""


def fig_relay_internals() -> str:
    """図2: relay 内部構造 — 電話 (/twilio) とブラウザ (/browser/ws) の共通 BridgePool 中継."""
    return f"""
<svg viewBox="0 0 760 322" width="100%" xmlns="http://www.w3.org/2000/svg" class="tikz">
  {SVG_DEFS}
  <rect x="116" y="8" width="528" height="306" rx="3" fill="#fcfcfd" stroke="#1e293b" stroke-width="1.2"/>
  <text x="128" y="25" class="svg-b">relay (FastAPI / Uvicorn :8080) — relay/app/main.py, pool.py, twilio_signature.py</text>

  <!-- Middleware bar -->
  <rect x="128" y="35" width="504" height="30" rx="2" fill="#f1f5f9" stroke="#1a365d" stroke-width="1.0"/>
  <text x="380" y="48" text-anchor="middle" class="svg-b-navy">OriginSecretMiddleware (ASGI 層)</text>
  <text x="380" y="60" text-anchor="middle" class="svg-s">X-Origin-Secret を定数時間検証 (/healthz 除外) — 不一致時 HTTP 403 / WS 1008</text>

  <!-- Left external actors -->
  <rect x="8" y="80" width="90" height="58" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="53" y="99" text-anchor="middle" class="svg-b">Twilio</text>
  <text x="53" y="112" text-anchor="middle" class="svg-m">POST /twiml</text>
  <text x="53" y="125" text-anchor="middle" class="svg-m">WS /twilio</text>

  <rect x="8" y="156" width="90" height="72" rx="2" fill="#ffffff" stroke="#1a365d" stroke-width="1.0"/>
  <text x="53" y="175" text-anchor="middle" class="svg-b-navy">ブラウザ</text>
  <text x="53" y="188" text-anchor="middle" class="svg-m">GET /browser/</text>
  <text x="53" y="201" text-anchor="middle" class="svg-m">WS /browser/ws</text>
  <text x="53" y="216" text-anchor="middle" class="svg-s">同一 Media JSON</text>

  <!-- Right external: Colab bridge -->
  <rect x="662" y="114" width="90" height="66" rx="2" fill="#ffffff" stroke="#1a365d" stroke-width="1.1"/>
  <text x="707" y="134" text-anchor="middle" class="svg-b-navy">Colab bridge</text>
  <text x="707" y="148" text-anchor="middle" class="svg-m">WS /bridge</text>
  <text x="707" y="161" text-anchor="middle" class="svg-s">POOL_SIZE=2</text>
  <text x="707" y="173" text-anchor="middle" class="svg-s">外向き常時待機</text>

  <!-- Caller Handlers (left column inside relay) -->
  <rect x="128" y="76" width="186" height="72" rx="2" fill="#ffffff" stroke="#334155" stroke-width="1.0"/>
  <text x="221" y="91" text-anchor="middle" class="svg-b">電話ハンドラ (/twiml, /twilio)</text>
  <text x="221" y="104" text-anchor="middle" class="svg-s">HMAC-SHA1 署名検証 (式 1)</text>
  <text x="221" y="117" text-anchor="middle" class="svg-s">pending[] 最大 8 件蓄積</text>
  <text x="221" y="130" text-anchor="middle" class="svg-m">event=="start" → relay_call()</text>

  <rect x="128" y="156" width="186" height="96" rx="2" fill="#f8f9fc" stroke="#1a365d" stroke-width="1.0"/>
  <text x="221" y="171" text-anchor="middle" class="svg-b-navy">ブラウザハンドラ (/browser/*)</text>
  <text x="221" y="184" text-anchor="middle" class="svg-s">静的配信 + 厳格 CSP (外部読込 0)</text>
  <text x="221" y="197" text-anchor="middle" class="svg-s">先頭 auth 5 秒検証 (不正 1008)</text>
  <text x="221" y="210" text-anchor="middle" class="svg-s">relay が start (browser-*) 生成</text>
  <text x="221" y="223" text-anchor="middle" class="svg-s">media / stop (&le;1024 B) のみ透過</text>
  <text x="221" y="236" text-anchor="middle" class="svg-m">→ 共通 relay_call() へ合流</text>

  <!-- BridgePool center -->
  <rect x="330" y="84" width="106" height="164" rx="2" fill="#f8f9fc" stroke="#1a365d" stroke-width="1.1"/>
  <text x="383" y="100" text-anchor="middle" class="svg-b-navy">BridgePool</text>
  <text x="383" y="112" text-anchor="middle" class="svg-s">(単一所有権 FIFO)</text>

  <rect x="340" y="121" width="86" height="34" rx="2" fill="#ffffff" stroke="#475569" stroke-width="0.8"/>
  <text x="383" y="135" text-anchor="middle" class="svg-m">_idle: deque</text>
  <text x="383" y="147" text-anchor="middle" class="svg-s">[IdleBridge, ...]</text>

  <rect x="340" y="163" width="86" height="34" rx="2" fill="#ffffff" stroke="#475569" stroke-width="0.8"/>
  <text x="383" y="177" text-anchor="middle" class="svg-m">_waiters: deque</text>
  <text x="383" y="189" text-anchor="middle" class="svg-s">[Future, ...]</text>

  <text x="383" y="214" text-anchor="middle" class="svg-s">枯渇時 WS 1013</text>
  <text x="383" y="228" text-anchor="middle" class="svg-m">/healthz → len</text>

  <!-- Bridge Handler -->
  <rect x="452" y="76" width="180" height="176" rx="2" fill="#ffffff" stroke="#334155" stroke-width="1.0"/>
  <text x="542" y="92" text-anchor="middle" class="svg-b">Bridge 側ハンドラ (WS /bridge)</text>
  <rect x="462" y="102" width="160" height="34" rx="2" fill="#f8fafc" stroke="#94a3b8" stroke-width="0.8"/>
  <text x="542" y="116" text-anchor="middle" class="svg-m">Bearer BRIDGE_TOKEN</text>
  <text x="542" y="128" text-anchor="middle" class="svg-s">定数時間照合・不一致 1008</text>

  <rect x="462" y="144" width="160" height="44" rx="2" fill="#f8fafc" stroke="#94a3b8" stroke-width="0.8"/>
  <text x="542" y="158" text-anchor="middle" class="svg-b">待機登録 (IdleBridge)</text>
  <text x="542" y="170" text-anchor="middle" class="svg-m">peer: Future[WebSocket]</text>
  <text x="542" y="181" text-anchor="middle" class="svg-s">割当前送信は警告し切断</text>

  <rect x="462" y="196" width="160" height="46" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="0.9"/>
  <text x="542" y="210" text-anchor="middle" class="svg-b">下り透過ループ</text>
  <text x="542" y="222" text-anchor="middle" class="svg-s">peer.done() 確認後</text>
  <text x="542" y="234" text-anchor="middle" class="svg-m">peer.result().send_text()</text>

  <!-- External arrows -->
  <line x1="98" y1="109" x2="126" y2="109" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)" marker-start="url(#arr)"/>
  <line x1="98" y1="192" x2="126" y2="192" stroke="#1a365d" stroke-width="1.1" marker-end="url(#arr-navy)" marker-start="url(#arr-navy)"/>
  <line x1="634" y1="147" x2="660" y2="147" stroke="#1a365d" stroke-width="1.1" marker-end="url(#arr-navy)" marker-start="url(#arr-navy)"/>

  <!-- Pool arrows -->
  <line x1="314" y1="114" x2="328" y2="114" stroke="#1a365d" stroke-width="1.0" marker-end="url(#arr-navy)"/>
  <line x1="314" y1="196" x2="328" y2="196" stroke="#1a365d" stroke-width="1.0" marker-end="url(#arr-navy)"/>
  <line x1="452" y1="166" x2="438" y2="166" stroke="#1a365d" stroke-width="1.0" marker-end="url(#arr-navy)"/>

  <!-- Bottom cross relay -->
  <path d="M 221 252 L 221 282 L 542 282 L 542 254" fill="none" stroke="#1a365d" stroke-width="1.1" stroke-dasharray="4,2" marker-end="url(#arr-navy)" marker-start="url(#arr-navy)"/>
  {_pill(382, 282, 310, 15, "relay_call(): peer.set_result(caller) で電話・ブラウザを同一透過中継", "svg-s-navy", "#fcfcfd")}
  <text x="380" y="303" text-anchor="middle" class="svg-s">1 接続 = 1 通話: どちらの端点が切断しても finally 節で pool.discard() と対向 WS クローズを確実に実行</text>
</svg>
"""


def fig_browser_pipeline() -> str:
    """図3: ブラウザ通話クライアント (relay/app/static/) AudioWorklet 音声パイプラインと状態機械."""
    return f"""
<svg viewBox="0 0 760 286" width="100%" xmlns="http://www.w3.org/2000/svg" class="tikz">
  {SVG_DEFS}
  <!-- Upstream: Mic -> relay -->
  <rect x="8" y="8" width="744" height="84" rx="3" fill="#fcfcfd" stroke="#334155" stroke-width="1.0"/>
  <text x="18" y="23" class="svg-b-navy">ブラウザ上り経路 (audio.js / phone-worklet.js): マイク入力 → 8 kHz μ-law 20 ms 厳密送出</text>

  <rect x="20" y="34" width="128" height="48" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="84" y="49" text-anchor="middle" class="svg-b">getUserMedia</text>
  <text x="84" y="61" text-anchor="middle" class="svg-s">AEC / NS / AGC 有効</text>
  <text x="84" y="73" text-anchor="middle" class="svg-m">deviceRate (48 kHz)</text>

  <rect x="174" y="34" width="128" height="48" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="238" y="49" text-anchor="middle" class="svg-b">2 段 LPF (3.4 kHz)</text>
  <text x="238" y="61" text-anchor="middle" class="svg-m">BiquadFilter × 2</text>
  <text x="238" y="73" text-anchor="middle" class="svg-s">折返し雑音 (aliasing) 防止</text>

  <rect x="328" y="34" width="154" height="48" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="1.0"/>
  <text x="405" y="49" text-anchor="middle" class="svg-b-navy">Mic AudioWorklet</text>
  <text x="405" y="61" text-anchor="middle" class="svg-s">線形補間 Resampler → 8 kHz</text>
  <text x="405" y="73" text-anchor="middle" class="svg-m">ulawEncode → 160 B / 20 ms</text>

  <rect x="508" y="34" width="110" height="48" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="563" y="49" text-anchor="middle" class="svg-b">app.js</text>
  <text x="563" y="61" text-anchor="middle" class="svg-m">Base64 JSON</text>
  <text x="563" y="73" text-anchor="middle" class="svg-s">ミュート時も無音送出</text>

  <rect x="642" y="34" width="98" height="48" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="1.1"/>
  <text x="691" y="51" text-anchor="middle" class="svg-b-navy">WSS /browser/ws</text>
  <text x="691" y="64" text-anchor="middle" class="svg-m">event: media</text>
  <text x="691" y="76" text-anchor="middle" class="svg-m">event: stop</text>

  <line x1="148" y1="58" x2="172" y2="58" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <line x1="302" y1="58" x2="326" y2="58" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <line x1="482" y1="58" x2="506" y2="58" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <line x1="618" y1="58" x2="640" y2="58" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>

  <!-- Downstream: relay -> Speaker -->
  <rect x="8" y="102" width="744" height="86" rx="3" fill="#fcfcfd" stroke="#334155" stroke-width="1.0"/>
  <text x="18" y="117" class="svg-b-navy">ブラウザ下り経路: Media Streams 受信 → JitterBuffer 吸収・clear 即時消去 → 再生</text>

  <rect x="642" y="128" width="98" height="48" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="1.1"/>
  <text x="691" y="144" text-anchor="middle" class="svg-b-navy">WS 受信</text>
  <text x="691" y="157" text-anchor="middle" class="svg-m">media / clear</text>
  <text x="691" y="169" text-anchor="middle" class="svg-s">Base64 復号</text>

  <rect x="448" y="128" width="168" height="48" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="1.0"/>
  <text x="532" y="143" text-anchor="middle" class="svg-b-navy">Speaker Worklet (JitterBuffer)</text>
  <text x="532" y="156" text-anchor="middle" class="svg-s">prebuffer 100 ms / 上限 1.0 s</text>
  <text x="532" y="168" text-anchor="middle" class="svg-m">ulawDecode + 補間 + clear() 即消去</text>

  <rect x="292" y="128" width="130" height="48" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="357" y="144" text-anchor="middle" class="svg-b">2 段 LPF (3.4 kHz)</text>
  <text x="357" y="157" text-anchor="middle" class="svg-s">補間高域イメージ除去</text>
  <text x="357" y="169" text-anchor="middle" class="svg-m">→ destination 出力</text>

  <rect x="20" y="128" width="246" height="48" rx="2" fill="#ffffff" stroke="#64748b" stroke-width="0.9"/>
  <text x="143" y="143" text-anchor="middle" class="svg-b">発話インジケータ (RMS 50 ms 集計)</text>
  <text x="143" y="156" text-anchor="middle" class="svg-m">RMS &gt; 0.01 → agentAudible (1000 ms ホールド)</text>
  <text x="143" y="169" text-anchor="middle" class="svg-s">オーブ音量連動 (prefers-reduced-motion 配慮)</text>

  <line x1="642" y1="152" x2="618" y2="152" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <line x1="448" y1="152" x2="424" y2="152" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <line x1="292" y1="152" x2="268" y2="152" stroke="#64748b" stroke-width="1.0" stroke-dasharray="3,2" marker-end="url(#arr-muted)"/>

  <!-- Bottom: call.js pure FSM -->
  <rect x="8" y="198" width="744" height="80" rx="3" fill="#ffffff" stroke="#334155" stroke-width="1.0"/>
  <text x="18" y="213" class="svg-b">純粋状態機械 call.js: reduce(state, event) → state</text>

  <rect x="24" y="232" width="72" height="32" rx="14" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>
  <text x="60" y="251" text-anchor="middle" class="svg-m">idle</text>

  <rect x="132" y="232" width="136" height="32" rx="14" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>
  <text x="200" y="251" text-anchor="middle" class="svg-m">connecting(mic|relay)</text>

  <rect x="308" y="232" width="128" height="32" rx="14" fill="#eef2f7" stroke="#1a365d" stroke-width="1.3"/>
  <text x="372" y="251" text-anchor="middle" class="svg-m-navy">in-call(muted,aud)</text>

  <rect x="478" y="232" width="100" height="32" rx="14" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>
  <text x="528" y="251" text-anchor="middle" class="svg-m">ended(by)</text>

  <rect x="608" y="232" width="132" height="32" rx="14" fill="#fff8f8" stroke="#8b1e24" stroke-width="1.0"/>
  <text x="674" y="251" text-anchor="middle" class="svg-m-red">error(5 理由)</text>

  <line x1="96" y1="248" x2="130" y2="248" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  <text x="113" y="242" text-anchor="middle" class="svg-s">call</text>

  <line x1="268" y1="248" x2="306" y2="248" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  <text x="287" y="242" text-anchor="middle" class="svg-s">start</text>

  <line x1="436" y1="248" x2="476" y2="248" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  <text x="456" y="242" text-anchor="middle" class="svg-s">終了</text>

  <path d="M 200 232 L 200 220 L 674 220 L 674 230" fill="none" stroke="#8b1e24" stroke-width="0.9" stroke-dasharray="3,2" marker-end="url(#arr-red)"/>
  {_pill(450, 220, 274, 12, "mic-denied / wrong-key (1008) / no-bridge (1013) / network", "svg-s-red", "#ffffff")}
</svg>
"""


def fig_bridge_pipeline() -> str:
    """図4: bridge 内部オーディオ処理パイプライン (予行通話 warmup + 上り/下り + CallSession)."""
    return f"""
<svg viewBox="0 0 760 364" width="100%" xmlns="http://www.w3.org/2000/svg" class="tikz">
  {SVG_DEFS}
  <!-- Warmup banner -->
  <rect x="8" y="8" width="744" height="24" rx="2" fill="#f4f7f5" stroke="#1a365d" stroke-width="0.9"/>
  <text x="380" y="23" text-anchor="middle" class="svg-s-navy">起動時予行通話 (bridge/warmup.py): 待機プール接続前に warmup-* Room で 1 回通話 → 挨拶ピーク &gt; 1000 確認後に切断 (初回 WebRTC/import 遅延を先払い)</text>

  <!-- Upstream Path -->
  <rect x="8" y="40" width="744" height="90" rx="3" fill="#fcfcfd" stroke="#334155" stroke-width="1.0"/>
  <text x="18" y="56" class="svg-b-navy">上り経路 (Caller → LiveKit): 8 kHz μ-law JSON → 16-bit PCM WebRTC</text>

  <rect x="20" y="68" width="122" height="50" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="81" y="84" text-anchor="middle" class="svg-b">pool.py</text>
  <text x="81" y="96" text-anchor="middle" class="svg-m">ws.receive()</text>
  <text x="81" y="109" text-anchor="middle" class="svg-s">先頭受信で通話分離</text>

  <rect x="168" y="68" width="134" height="50" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="235" y="84" text-anchor="middle" class="svg-b">events.parse_event</text>
  <text x="235" y="96" text-anchor="middle" class="svg-s">タグ付き共用体へ検証</text>
  <text x="235" y="109" text-anchor="middle" class="svg-m">Base64 → 160 B μ-law</text>

  <rect x="328" y="68" width="134" height="50" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="395" y="84" text-anchor="middle" class="svg-b">ulaw_decode (LUT)</text>
  <text x="395" y="96" text-anchor="middle" class="svg-m">_DECODE[uint8[160]]</text>
  <text x="395" y="109" text-anchor="middle" class="svg-s">int16[160] (audioop 一致)</text>

  <rect x="488" y="68" width="126" height="50" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="551" y="84" text-anchor="middle" class="svg-b">CallSession</text>
  <text x="551" y="96" text-anchor="middle" class="svg-s">JOINING 中は破棄計数</text>
  <text x="551" y="109" text-anchor="middle" class="svg-s">ACTIVE 時のみ送出</text>

  <rect x="638" y="68" width="102" height="50" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="1.1"/>
  <text x="689" y="84" text-anchor="middle" class="svg-b-navy">LiveKitLeg</text>
  <text x="689" y="96" text-anchor="middle" class="svg-m">AudioSource(8k,1)</text>
  <text x="689" y="109" text-anchor="middle" class="svg-s">capture_frame()</text>

  <line x1="142" y1="93" x2="166" y2="93" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <line x1="302" y1="93" x2="326" y2="93" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <line x1="462" y1="93" x2="486" y2="93" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <line x1="614" y1="93" x2="636" y2="93" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>

  <!-- Downstream Path -->
  <rect x="8" y="140" width="744" height="118" rx="3" fill="#fcfcfd" stroke="#334155" stroke-width="1.0"/>
  <text x="18" y="156" class="svg-b-navy">下り経路 (LiveKit → Twilio/ブラウザ): WebRTC 音声 → 20 ms 均等ペーシング送出 &amp; 割り込み clear 制御</text>

  <rect x="626" y="168" width="114" height="54" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="1.1"/>
  <text x="683" y="184" text-anchor="middle" class="svg-b-navy">AudioStream</text>
  <text x="683" y="197" text-anchor="middle" class="svg-m">8000 Hz, 1 ch</text>
  <text x="683" y="210" text-anchor="middle" class="svg-s">任意長 int16 フレーム</text>

  <rect x="476" y="168" width="124" height="54" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="538" y="184" text-anchor="middle" class="svg-b">Rechunker</text>
  <text x="538" y="197" text-anchor="middle" class="svg-s">端数バッファ保持</text>
  <text x="538" y="210" text-anchor="middle" class="svg-m">厳密 160 サンプル分割</text>

  <rect x="330" y="168" width="120" height="54" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="390" y="184" text-anchor="middle" class="svg-b">ulaw_encode</text>
  <text x="390" y="197" text-anchor="middle" class="svg-m">_ENCODE[uint16]</text>
  <text x="390" y="210" text-anchor="middle" class="svg-s">→ _frames deque</text>

  <rect x="164" y="168" width="140" height="54" rx="2" fill="#ffffff" stroke="#1a365d" stroke-width="1.1"/>
  <text x="234" y="183" text-anchor="middle" class="svg-b-navy">Outbound.run ペーサー</text>
  <text x="234" y="196" text-anchor="middle" class="svg-m">_playhead, lead_s=60ms</text>
  <text x="234" y="209" text-anchor="middle" class="svg-s">_generation で世代検証</text>

  <rect x="20" y="168" width="118" height="54" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="79" y="184" text-anchor="middle" class="svg-b">relay WS 送出</text>
  <text x="79" y="197" text-anchor="middle" class="svg-m">event: "media"</text>
  <text x="79" y="210" text-anchor="middle" class="svg-m">event: "clear"</text>

  <line x1="626" y1="195" x2="602" y2="195" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <line x1="476" y1="195" x2="452" y2="195" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <line x1="330" y1="195" x2="306" y2="195" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <line x1="164" y1="195" x2="140" y2="195" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>

  <path d="M 683 222 L 683 244 L 234 244 L 234 224" fill="none" stroke="#8b1e24" stroke-width="1.1" stroke-dasharray="4,2" marker-end="url(#arr-red)"/>
  {_pill(458, 244, 336, 15, 'data_received(topic="phone.clear") → clear(): 残キュー破棄・_generation++', "svg-s-red", "#fcfcfd")}

  <!-- CallSession FSM -->
  <rect x="8" y="268" width="744" height="88" rx="3" fill="#ffffff" stroke="#334155" stroke-width="1.0"/>
  <text x="18" y="284" class="svg-b">CallSession 状態遷移 (bridge/call.py)</text>

  <rect x="30" y="305" width="132" height="36" rx="16" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>
  <text x="96" y="327" text-anchor="middle" class="svg-m">AWAITING_START</text>

  <rect x="218" y="305" width="112" height="36" rx="16" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>
  <text x="274" y="327" text-anchor="middle" class="svg-m">JOINING</text>

  <rect x="392" y="305" width="112" height="36" rx="16" fill="#eef2f7" stroke="#1a365d" stroke-width="1.3"/>
  <text x="448" y="327" text-anchor="middle" class="svg-m-navy">ACTIVE</text>

  <rect x="590" y="305" width="128" height="36" rx="16" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>
  <text x="654" y="327" text-anchor="middle" class="svg-m">ENDED</text>

  <line x1="162" y1="323" x2="216" y2="323" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <text x="189" y="316" text-anchor="middle" class="svg-s">Start 受信</text>

  <line x1="330" y1="323" x2="390" y2="323" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <text x="360" y="316" text-anchor="middle" class="svg-s">join 完了</text>

  <line x1="504" y1="323" x2="588" y2="323" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <text x="546" y="314" text-anchor="middle" class="svg-s">Stop / WS断 /</text>
  <text x="546" y="335" text-anchor="middle" class="svg-s">Agent 退出</text>

  <path d="M 274 305 L 274 288 L 654 288 L 654 303" fill="none" stroke="#64748b" stroke-width="0.9" stroke-dasharray="3,2" marker-end="url(#arr-muted)"/>
  {_pill(464, 288, 206, 14, "join 失敗 / Stop (Room 削除・全タスク cancel)", "svg-s", "#ffffff")}
</svg>
"""


def fig_agent_gateway() -> str:
    """図5: Colab VM 内の agent カスケードパイプラインと gateway GPU 推論 (127.0.0.1 直結)."""
    return f"""
<svg viewBox="0 0 760 318" width="100%" xmlns="http://www.w3.org/2000/svg" class="tikz">
  {SVG_DEFS}
  <rect x="8" y="8" width="360" height="302" rx="3" fill="#fcfcfd" stroke="#1e293b" stroke-width="1.2"/>
  <text x="18" y="25" class="svg-b">agent (livekit-agents 1.9 · Colab VM 内)</text>
  <text x="358" y="25" text-anchor="end" class="svg-m">prewarm + OFFLINE</text>

  <rect x="30" y="38" width="152" height="40" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="106" y="54" text-anchor="middle" class="svg-b">1. Silero VAD</text>
  <text x="106" y="68" text-anchor="middle" class="svg-s">無音 0.55 s で発話区間切出</text>

  <rect x="202" y="38" width="154" height="40" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="1.0"/>
  <text x="279" y="54" text-anchor="middle" class="svg-b-navy">2. openai.STT プラグイン</text>
  <text x="279" y="68" text-anchor="middle" class="svg-m">/v1/audio/transcriptions</text>

  <rect x="30" y="100" width="152" height="44" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="106" y="116" text-anchor="middle" class="svg-b">3. Multilingual EOU</text>
  <text x="106" y="129" text-anchor="middle" class="svg-s">日本語文脈で発話終了判定</text>
  <text x="106" y="140" text-anchor="middle" class="svg-s">(ONNX 推論プロセス ~800 MB)</text>

  <rect x="202" y="100" width="154" height="44" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="1.0"/>
  <text x="279" y="116" text-anchor="middle" class="svg-b-navy">4. openai.LLM プラグイン</text>
  <text x="279" y="129" text-anchor="middle" class="svg-m">SSE /v1/chat/completions</text>
  <text x="279" y="140" text-anchor="middle" class="svg-s">句点・疑問符で文単位分割</text>

  <rect x="202" y="166" width="154" height="46" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="1.0"/>
  <text x="279" y="182" text-anchor="middle" class="svg-b-navy">5. openai.TTS プラグイン</text>
  <text x="279" y="195" text-anchor="middle" class="svg-m">WAV /v1/audio/speech</text>
  <text x="279" y="207" text-anchor="middle" class="svg-s">24 kHz → LiveKit トラック送出</text>

  <rect x="30" y="166" width="152" height="46" rx="2" fill="#fff8f8" stroke="#8b1e24" stroke-width="1.0"/>
  <text x="106" y="181" text-anchor="middle" class="svg-b-red">signal_barge_in 監視</text>
  <text x="106" y="194" text-anchor="middle" class="svg-m-xs">old=="speaking" ∧ user=="speaking"</text>
  <text x="106" y="206" text-anchor="middle" class="svg-s-red">reliable data: phone.clear</text>

  <rect x="20" y="232" width="336" height="66" rx="2" fill="#f8fafc" stroke="#64748b" stroke-width="0.9"/>
  <text x="30" y="248" class="svg-b">プロンプト・挨拶・運用パラメータ (agent/session.py)</text>
  <text x="30" y="263" class="svg-s">• 挨拶: 「お電話ありがとうございます。こちらはテスト用の音声エージェントです…」</text>
  <text x="30" y="276" class="svg-s">• 割り込み: interruption.mode="vad", aec_warmup_duration=None</text>
  <text x="30" y="289" class="svg-s">• 登録監視: :8081/ が LiveKit 登録完了まで 503 → 起動順制御に利用</text>

  <line x1="182" y1="58" x2="200" y2="58" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  <path d="M 279 78 L 279 89 L 106 89 L 106 98" fill="none" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  <line x1="182" y1="122" x2="200" y2="122" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  <line x1="279" y1="144" x2="279" y2="164" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  <path d="M 30 58 L 18 58 L 18 189 L 28 189" fill="none" stroke="#8b1e24" stroke-width="1.0" stroke-dasharray="3,2" marker-end="url(#arr-red)"/>

  <!-- Right container: colab/gateway -->
  <rect x="408" y="8" width="344" height="302" rx="3" fill="#fcfcfd" stroke="#1a365d" stroke-width="1.2"/>
  <text x="418" y="25" class="svg-b-navy">colab/gateway (127.0.0.1:8000 · GPU)</text>
  <text x="742" y="25" text-anchor="end" class="svg-m">VM 内生成鍵</text>

  <rect x="420" y="38" width="118" height="44" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="0.9"/>
  <text x="479" y="54" text-anchor="middle" class="svg-m">stt_lock</text>
  <text x="479" y="67" text-anchor="middle" class="svg-s">asyncio.to_thread()</text>
  <text x="479" y="78" text-anchor="middle" class="svg-s">GPU 推論直列化</text>

  <rect x="556" y="38" width="184" height="44" rx="2" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>
  <text x="648" y="53" text-anchor="middle" class="svg-b">WhisperSTT (CTranslate2)</text>
  <text x="648" y="66" text-anchor="middle" class="svg-s">large-v3-turbo · fp16 · beam=5</text>
  <text x="648" y="77" text-anchor="middle" class="svg-m">vad_filter=False, no_ts=True</text>

  <rect x="420" y="100" width="118" height="48" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="0.9"/>
  <text x="479" y="116" text-anchor="middle" class="svg-b">SSE 中継プロキシ</text>
  <text x="479" y="129" text-anchor="middle" class="svg-m">httpx.AsyncClient</text>
  <text x="479" y="141" text-anchor="middle" class="svg-s">行単位ストリーム + TTFT</text>

  <rect x="556" y="100" width="184" height="48" rx="2" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>
  <text x="648" y="115" text-anchor="middle" class="svg-b">ollama serve (127.0.0.1:11434)</text>
  <text x="648" y="128" text-anchor="middle" class="svg-s">gemma3:4b (Q4_K_M · 2.9 GB)</text>
  <text x="648" y="141" text-anchor="middle" class="svg-m">KEEP_ALIVE=-1, CTX=4096</text>

  <rect x="420" y="166" width="118" height="48" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="0.9"/>
  <text x="479" y="182" text-anchor="middle" class="svg-m">tts_lock</text>
  <text x="479" y="195" text-anchor="middle" class="svg-s">asyncio.to_thread()</text>
  <text x="479" y="207" text-anchor="middle" class="svg-s">soxr.resample → 24 kHz</text>

  <rect x="556" y="166" width="184" height="48" rx="2" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>
  <text x="648" y="181" text-anchor="middle" class="svg-b">StyleBertVits2TTS</text>
  <text x="648" y="194" text-anchor="middle" class="svg-s">koharune-ami (Neutral) + DeBERTa</text>
  <text x="648" y="207" text-anchor="middle" class="svg-m">BERT fp32 変換 · wav_bytes()</text>

  <rect x="420" y="232" width="320" height="66" rx="2" fill="#f8fafc" stroke="#64748b" stroke-width="0.9"/>
  <text x="428" y="248" class="svg-b">RequestLog (インメモリ 500 件) &amp; 起動ウォームアップ (start.py)</text>
  <text x="428" y="263" class="svg-s">• GET /requests (VM 内 E2E が読取): stt, first_token_s, first_audio_s</text>
  <text x="428" y="276" class="svg-s">• 4 往復漸増会話で CUDA JIT 完了 + CUDA_CACHE_PATH (~65 MB) 保存</text>
  <text x="428" y="289" class="svg-s">• 全モデル HF リビジョン固定 (safetensors / CTranslate2 / GGUF のみ)</text>

  <line x1="538" y1="60" x2="554" y2="60" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  <line x1="538" y1="124" x2="554" y2="124" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  <line x1="538" y1="190" x2="554" y2="190" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>

  <!-- Loopback HTTP arrows -->
  <line x1="356" y1="58" x2="418" y2="58" stroke="#1a365d" stroke-width="1.1" marker-end="url(#arr-navy)" marker-start="url(#arr-navy)"/>
  <line x1="356" y1="122" x2="418" y2="122" stroke="#1a365d" stroke-width="1.1" marker-end="url(#arr-navy)" marker-start="url(#arr-navy)"/>
  <line x1="356" y1="188" x2="418" y2="188" stroke="#1a365d" stroke-width="1.1" marker-end="url(#arr-navy)" marker-start="url(#arr-navy)"/>
  {_pill(388, 49, 44, 11, "127.0.0.1", "svg-m-navy", "#ffffff")}
  {_pill(388, 113, 44, 11, "127.0.0.1", "svg-m-navy", "#ffffff")}
  {_pill(388, 179, 44, 11, "127.0.0.1", "svg-m-navy", "#ffffff")}
</svg>
"""


def fig_seq_call_setup() -> str:
    """図6: 着信確立〜初回挨拶送出シーケンス図 (電話 / ブラウザ共通経路)."""
    actors = [
        (58, "Twilio/Browser"),
        (164, "CloudFront"),
        (274, "relay (AWS)"),
        (398, "bridge (Colab)"),
        (518, "LiveKit"),
        (620, "agent"),
        (712, "gateway"),
    ]
    top_y = 34
    bot_y = 408
    lines = []
    for x, name in actors:
        w = 88 if x in (58, 398) else 80
        lines.append(
            f'<rect x="{x - w/2:.1f}" y="8" width="{w}" height="24" rx="2" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>'
            f'<text x="{x}" y="24" text-anchor="middle" class="svg-b">{name}</text>'
            f'<line x1="{x}" y1="{top_y}" x2="{x}" y2="{bot_y}" stroke="#cbd5e1" stroke-width="0.9" stroke-dasharray="3,3"/>'
        )

    def msg(x1: int, x2: int, y: int, text: str, w: int, dashed: bool = False, color: str = "#1e293b") -> str:
        dash = ' stroke-dasharray="4,2"' if dashed else ""
        mk = "arr-navy" if color == "#1a365d" else "arr"
        cls = "svg-s-navy" if color == "#1a365d" else "svg-s"
        mid = (x1 + x2) / 2
        return (
            f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="{color}" stroke-width="1.05"{dash} marker-end="url(#{mk})"/>'
            + _pill(mid, y - 7.5, w, 12, text, cls, "#ffffff")
        )

    def note_box(x: int, y: int, w: int, text: str) -> str:
        return (
            f'<rect x="{x - w/2:.1f}" y="{y - 8:.1f}" width="{w}" height="16" rx="1.5" fill="#f8fafc" stroke="#64748b" stroke-width="0.75"/>'
            f'<text x="{x}" y="{y + 3}" text-anchor="middle" class="svg-s">{text}</text>'
        )

    body = "\n".join(lines)
    steps = [
        '<rect x="138" y="40" width="440" height="20" rx="2" fill="#f4f7f5" stroke="#64748b" stroke-width="0.8" stroke-dasharray="3,2"/>',
        '<text x="358" y="53" text-anchor="middle" class="svg-s">[事前状態] bridge が予行通話 (warmup) 完了後、Colab→CloudFront→relay へ待機 WS ×2 維持</text>',
        msg(58, 164, 82, "1. POST /twiml 又は auth", 104),
        msg(164, 274, 99, "HTTP/WS + X-Origin-Secret", 112),
        msg(274, 58, 118, "電話: TwiML 返却 / ブラウザ: 認証受理", 174, dashed=True),
        msg(58, 274, 141, "2. WSS /twilio (start) 又は /browser/ws (relay が start 生成)", 246, color="#1a365d"),
        note_box(274, 160, 178, "BridgePool.acquire(5s) → 1 本確保"),
        msg(274, 398, 184, "3. 待機 WS 割当・connected, start 転送", 142, color="#1a365d"),
        msg(398, 274, 206, "3'. 補充用 待機 WS を即時再接続", 132, dashed=True, color="#1a365d"),
        note_box(398, 224, 134, "State: AWAITING → JOINING"),
        msg(398, 518, 248, "4. create_room(call-&lt;CallSid&gt;)", 120),
        msg(398, 518, 268, "5. connect &amp; publish_track(8kHz)", 124),
        msg(398, 518, 288, "6. create_dispatch ※公開後", 116, color="#1a365d"),
        note_box(398, 307, 130, "State: JOINING → ACTIVE"),
        msg(518, 620, 324, "7. Job 割当・entrypoint()", 98),
        msg(620, 712, 343, "8. 127.0.0.1 /audio/speech", 96),
        msg(712, 620, 362, "24 kHz WAV (SBV2)", 84, dashed=True),
        msg(620, 518, 378, "9. 挨拶音声配信", 74),
        msg(518, 398, 390, "AudioStream (8k int16)", 96),
        msg(398, 58, 404, "10. Rechunk(160) → μ-law → Outbound 20 ms ペーシング送出 (relay 透過)", 294, color="#1a365d"),
    ]
    return f"""
<svg viewBox="0 0 760 418" width="100%" xmlns="http://www.w3.org/2000/svg" class="tikz">
  {SVG_DEFS}
  {body}
  {"".join(steps)}
</svg>
"""


def fig_seq_turn_bargein() -> str:
    """図7: 発話応答カスケード・割り込み (Barge-in) 制御および終話クリーンアップシーケンス図."""
    actors = [
        (58, "Twilio/Browser"),
        (168, "relay (AWS)"),
        (288, "bridge (Colab)"),
        (414, "LiveKit"),
        (546, "agent"),
        (686, "gateway"),
    ]
    top_y = 34
    bot_y = 456
    lines = []
    for x, name in actors:
        w = 88 if x in (58, 288) else 80
        lines.append(
            f'<rect x="{x - w/2:.1f}" y="8" width="{w}" height="24" rx="2" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>'
            f'<text x="{x}" y="24" text-anchor="middle" class="svg-b">{name}</text>'
            f'<line x1="{x}" y1="{top_y}" x2="{x}" y2="{bot_y}" stroke="#cbd5e1" stroke-width="0.9" stroke-dasharray="3,3"/>'
        )

    def msg(x1: int, x2: int, y: int, text: str, w: int, dashed: bool = False, color: str = "#1e293b") -> str:
        dash = ' stroke-dasharray="4,2"' if dashed else ""
        mk = "arr-red" if color == "#8b1e24" else ("arr-navy" if color == "#1a365d" else "arr")
        cls = "svg-s-red" if color == "#8b1e24" else ("svg-s-navy" if color == "#1a365d" else "svg-s")
        mid = (x1 + x2) / 2
        return (
            f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="{color}" stroke-width="1.05"{dash} marker-end="url(#{mk})"/>'
            + _pill(mid, y - 7.5, w, 12, text, cls, "#ffffff")
        )

    def band(y: int, h: int, title: str, bg: str = "#f8fafc", stroke: str = "#94a3b8") -> str:
        return (
            f'<rect x="12" y="{y}" width="736" height="{h}" rx="2" fill="{bg}" fill-opacity="0.52" stroke="{stroke}" stroke-width="0.8" stroke-dasharray="4,2"/>'
            f'<text x="20" y="{y + 13}" class="svg-b">{title}</text>'
        )

    body = "\n".join(lines)
    steps = [
        band(40, 190, "フェーズ A: 通常発話応答 (STT → EOU → LLM SSE → 文単位 TTS; Colab 127.0.0.1 内完結)"),
        msg(58, 288, 73, "media (μ-law 160 B / 20 ms) — relay 透過", 178),
        msg(288, 546, 93, "ulaw_decode → AudioSource(8 kHz PCM) → WebRTC", 204),
        '<rect x="464" y="101" width="164" height="16" rx="1.5" fill="#ffffff" stroke="#64748b" stroke-width="0.75"/>',
        '<text x="546" y="112" text-anchor="middle" class="svg-s">Silero VAD 無音 0.55 s 検出</text>',
        msg(546, 686, 134, "POST 127.0.0.1 /transcriptions", 126),
        msg(686, 546, 152, '200 {"text":"..."} (Whisper)', 116, dashed=True),
        '<rect x="464" y="159" width="164" height="16" rx="1.5" fill="#ffffff" stroke="#64748b" stroke-width="0.75"/>',
        '<text x="546" y="170" text-anchor="middle" class="svg-s">Multilingual EOU 発話完了判定</text>',
        msg(546, 686, 191, "chat/completions ⇔ SSE (0 ms)", 124, color="#1a365d"),
        msg(546, 686, 208, "句点ごとに audio/speech (WAV)", 130, color="#1a365d"),
        msg(546, 58, 224, "AudioStream(8k) → Rechunk(160) → Outbound 20 ms ペーシング → media", 296, color="#1a365d"),

        band(238, 118, "フェーズ B: 割り込み (Barge-in) 制御 — 発話中の電話・ブラウザ再生キュー即時フラッシュ", bg="#fff8f8", stroke="#8b1e24"),
        msg(58, 546, 270, "応答再生中に利用者が発話開始 (min_interruption_duration 0.5 s)", 256, color="#8b1e24"),
        '<rect x="438" y="278" width="216" height="16" rx="1.5" fill="#ffffff" stroke="#8b1e24" stroke-width="0.8"/>',
        '<text x="546" y="289" text-anchor="middle" class="svg-s-red">old_state=="speaking" ∧ user_state=="speaking"</text>',
        msg(546, 414, 310, 'publish_data(topic="phone.clear")', 132, color="#8b1e24"),
        msg(414, 288, 328, "Outbound.clear() [_generation++]", 132, color="#8b1e24"),
        msg(288, 58, 348, '{"event":"clear"} (relay 透過 → Twilio/JitterBuffer 即消去)', 234, color="#8b1e24"),

        band(366, 86, "フェーズ C: 終話・リソース解放 (Room 削除と待機プール自動回復)"),
        msg(58, 288, 396, "event: stop (または WS 切断) — relay 透過", 174),
        msg(288, 414, 415, "delete_room(call-&lt;CallSid&gt;)", 118),
        msg(288, 168, 431, "WS クローズ (対向もクローズ)", 122, dashed=True),
        '<rect x="132" y="436" width="214" height="15" rx="1.5" fill="#ffffff" stroke="#64748b" stroke-width="0.75"/>',
        '<text x="239" y="446" text-anchor="middle" class="svg-s">idle_bridges == POOL_SIZE (2) 維持確認</text>',
    ]
    return f"""
<svg viewBox="0 0 760 466" width="100%" xmlns="http://www.w3.org/2000/svg" class="tikz">
  {SVG_DEFS}
  {body}
  {"".join(steps)}
</svg>
"""


def fig_colab_lifecycle() -> str:
    """図8: Colab ランタイム 6 状態遷移・5 段階起動順序および二重 TTL 自律回収."""
    return f"""
<svg viewBox="0 0 760 302" width="100%" xmlns="http://www.w3.org/2000/svg" class="tikz">
  {SVG_DEFS}
  <!-- Top: 6-state FSM -->
  <rect x="8" y="8" width="744" height="126" rx="3" fill="#fcfcfd" stroke="#334155" stroke-width="1.0"/>
  <text x="18" y="24" class="svg-b">状態遷移モデル (colab/ops/lifecycle.py: derive_state(listed, idle_bridges&gt;0, holder))</text>

  <rect x="24" y="44" width="88" height="32" rx="14" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="68" y="64" text-anchor="middle" class="svg-m">absent</text>

  <rect x="152" y="44" width="96" height="32" rx="14" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="200" y="64" text-anchor="middle" class="svg-m">creating</text>

  <rect x="288" y="44" width="114" height="32" rx="14" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="345" y="64" text-anchor="middle" class="svg-m">provisioning</text>

  <rect x="448" y="44" width="100" height="32" rx="14" fill="#eef2f7" stroke="#1a365d" stroke-width="1.4"/>
  <text x="498" y="64" text-anchor="middle" class="svg-m-navy">serving</text>

  <rect x="598" y="44" width="104" height="32" rx="14" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="650" y="64" text-anchor="middle" class="svg-m">stopping</text>

  <rect x="288" y="94" width="114" height="26" rx="11" fill="#fff8f8" stroke="#8b1e24" stroke-width="1.0"/>
  <text x="345" y="111" text-anchor="middle" class="svg-m-red">stranded</text>

  <line x1="112" y1="60" x2="150" y2="60" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <text x="131" y="54" text-anchor="middle" class="svg-s">up</text>

  <line x1="248" y1="60" x2="286" y2="60" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <text x="267" y="54" text-anchor="middle" class="svg-s">VM 出現</text>

  <line x1="402" y1="60" x2="446" y2="60" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <text x="424" y="54" text-anchor="middle" class="svg-s">idle&gt;0</text>

  <line x1="548" y1="60" x2="596" y2="60" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <text x="572" y="53" text-anchor="middle" class="svg-s">down / TTL</text>

  <path d="M 650 76 L 650 126 L 68 126 L 68 78" fill="none" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  {_pill(530, 126, 174, 12, "VM 消滅 かつ relay idle_bridges==0", "svg-s", "#fcfcfd")}

  <path d="M 345 76 L 345 92" fill="none" stroke="#8b1e24" stroke-width="0.95" stroke-dasharray="3,2" marker-end="url(#arr-red)"/>
  <text x="353" y="87" class="svg-s-red">holder 異常終了</text>
  <path d="M 288 107 L 82 107 L 82 78" fill="none" stroke="#8b1e24" stroke-width="0.95" stroke-dasharray="3,2" marker-end="url(#arr-red)"/>
  {_pill(186, 107, 126, 12, "up が colab stop 後に再作成", "svg-s-red", "#fcfcfd")}

  <!-- Middle: 5-stage Colab boot sequence -->
  <rect x="8" y="142" width="744" height="58" rx="3" fill="#ffffff" stroke="#1a365d" stroke-width="1.0"/>
  <text x="18" y="157" class="svg-b-navy">remote_serve.py 起動シーケンス (合計 ~411 s ≈ 7 分, 各段 readiness 待機)</text>

  <rect x="20" y="164" width="128" height="28" rx="2" fill="#f8fafc" stroke="#475569" stroke-width="0.8"/>
  <text x="84" y="176" text-anchor="middle" class="svg-b">1. 依存・バイナリ導入</text>
  <text x="84" y="187" text-anchor="middle" class="svg-s">170 s (SHA-256 + uv)</text>

  <rect x="166" y="164" width="144" height="28" rx="2" fill="#f8fafc" stroke="#475569" stroke-width="0.8"/>
  <text x="238" y="176" text-anchor="middle" class="svg-b">2. gateway + ウォームアップ</text>
  <text x="238" y="187" text-anchor="middle" class="svg-s">220 s (/healthz OK)</text>

  <rect x="328" y="164" width="112" height="28" rx="2" fill="#f8fafc" stroke="#475569" stroke-width="0.8"/>
  <text x="384" y="176" text-anchor="middle" class="svg-b">3. livekit-server</text>
  <text x="384" y="187" text-anchor="middle" class="svg-s">2 s (:7880 200)</text>

  <rect x="458" y="164" width="116" height="28" rx="2" fill="#f8fafc" stroke="#475569" stroke-width="0.8"/>
  <text x="516" y="176" text-anchor="middle" class="svg-b">4. agent 登録</text>
  <text x="516" y="187" text-anchor="middle" class="svg-s">12 s (:8081 200)</text>

  <rect x="592" y="164" width="148" height="28" rx="2" fill="#eef2f7" stroke="#1a365d" stroke-width="1.0"/>
  <text x="666" y="176" text-anchor="middle" class="svg-b-navy">5. bridge 予行通話+プール</text>
  <text x="666" y="187" text-anchor="middle" class="svg-s">7 s (idle_bridges == 2)</text>

  <line x1="148" y1="178" x2="164" y2="178" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  <line x1="310" y1="178" x2="326" y2="178" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  <line x1="440" y1="178" x2="456" y2="178" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  <line x1="574" y1="178" x2="590" y2="178" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>

  <!-- Bottom: Dual TTL & Security -->
  <rect x="8" y="208" width="354" height="86" rx="3" fill="#ffffff" stroke="#334155" stroke-width="1.0"/>
  <text x="18" y="223" class="svg-b">ローカル側: ops.py + holder デーモン</text>
  <text x="18" y="238" class="svg-s">• fcntl.flock(LOCK_EX) 単一排他、PR_SET_PDEATHSIG(SIGKILL)</text>
  <text x="18" y="251" class="svg-s">• down は VM 消滅 + relay の idle_bridges==0 まで待機 (旧 VM 誤認防止)</text>
  <text x="18" y="264" class="svg-s">• check-log: アップロード秘密 + VM 生成鍵 SHA-256 (11 件) の漏洩 0 検証</text>
  <text x="18" y="277" class="svg-s">• Watchdog (deadline + 120 s) → child.kill() → colab stop</text>

  <rect x="398" y="208" width="354" height="86" rx="3" fill="#ffffff" stroke="#1a365d" stroke-width="1.1"/>
  <text x="408" y="223" class="svg-b-navy">Colab VM 側: 二重 TTL 回収 &amp; 秘密保護</text>
  <text x="408" y="238" class="svg-s">• LiveKit / gateway 鍵は VM 内生成 (token_urlsafe(32))・外部非露出</text>
  <text x="408" y="251" class="svg-s">• [TTL 1] deadline 到達 → bridge 先行 SIGKILL → runtime.unassign()</text>
  <text x="408" y="264" class="svg-s">• [TTL 2] 独立 REAPER が deadline + 15 s 後に TBE_RUNTIME_ADDR/unassign</text>
  <text x="408" y="277" class="svg-s">• E2E モード: VM 内から CloudFront 経由で 5 通話実行し内部 API も検査</text>

  <line x1="362" y1="251" x2="396" y2="251" stroke="#1a365d" stroke-width="1.1" marker-end="url(#arr-navy)" marker-start="url(#arr-navy)"/>
  <text x="379" y="244" text-anchor="middle" class="svg-m-navy">exec</text>
</svg>
"""


def fig_latency_breakdown() -> str:
    """図9: 環境別応答遅延 7 区間積み上げ比較 (ローカルモック / ローカル RTX 3060 / 最終本番 AWS relay + Colab T4)."""
    stages = [
        ("VAD 無音待ち", 0.649, 0.783, "#334155", True),
        ("STT (gateway)", 0.670, 0.722, "#1a365d", True),
        ("EOU ターン判定", 0.010, 0.025, "#64748b", True),
        ("LLM TTFT", 0.052, 0.098, "#0f766e", True),
        ("第 1 文生成待ち", 0.062, 0.293, "#475569", True),
        ("TTS 合成", 0.124, 0.255, "#94a3b8", False),
        ("先頭無音+下り伝送", 0.367, 0.470, "#cbd5e1", False),
    ]
    x0 = 178
    max_s = 3.2
    bar_w = 480.0
    scale = bar_w / max_s

    def draw_stacked(y: int, idx: int, total_label: str) -> str:
        cx = float(x0)
        parts = []
        for name, v3060, vprod, color, dark_bg in stages:
            val = v3060 if idx == 0 else vprod
            w = val * scale
            parts.append(f'<rect x="{cx:.1f}" y="{y}" width="{w:.1f}" height="26" fill="{color}" stroke="#ffffff" stroke-width="0.9"/>')
            if w >= 25:
                cls = "svg-m-inv" if dark_bg else "svg-m"
                parts.append(f'<text x="{cx + w/2:.1f}" y="{y + 16}" text-anchor="middle" class="{cls}">{val:.2f}</text>')
            cx += w
        parts.append(f'<text x="{cx + 7:.1f}" y="{y + 16}" class="svg-b">{total_label}</text>')
        return "\n".join(parts)

    # Mock bar (baseline reference: VAD ~0.61 + pipeline ~0.05 + out ~0.19 = 0.848)
    mock_segs = [
        (0.615, "#334155", True),
        (0.050, "#64748b", True),
        (0.183, "#cbd5e1", False),
    ]
    mx = float(x0)
    mock_parts = []
    for val, color, dark_bg in mock_segs:
        w = val * scale
        mock_parts.append(f'<rect x="{mx:.1f}" y="26" width="{w:.1f}" height="24" fill="{color}" stroke="#ffffff" stroke-width="0.9"/>')
        if w >= 26:
            cls = "svg-m-inv" if dark_bg else "svg-m"
            mock_parts.append(f'<text x="{mx + w/2:.1f}" y="41" text-anchor="middle" class="{cls}">{val:.2f}</text>')
        mx += w
    mock_parts.append(f'<text x="{mx + 7:.1f}" y="41" class="svg-b">中央値 0.848 s (下限基準)</text>')

    grid = []
    for t in [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0]:
        gx = x0 + t * scale
        grid.append(
            f'<line x1="{gx:.1f}" y1="16" x2="{gx:.1f}" y2="156" stroke="#e2e8f0" stroke-width="0.8"/>'
            f'<text x="{gx:.1f}" y="170" text-anchor="middle" class="svg-m">{t:.1f} s</text>'
        )

    legend = []
    for i, (name, _, _, color, _) in enumerate(stages):
        col = i % 4
        row = i // 4
        lx = 24 + col * 182
        ly = 192 + row * 17
        legend.append(
            f'<rect x="{lx}" y="{ly - 8}" width="10" height="10" fill="{color}" stroke="#334155" stroke-width="0.5"/>'
            f'<text x="{lx + 15}" y="{ly}" class="svg-s">{name}</text>'
        )

    return f"""
<svg viewBox="0 0 760 220" width="100%" xmlns="http://www.w3.org/2000/svg" class="tikz">
  {"".join(grid)}
  <line x1="{x0}" y1="16" x2="{x0}" y2="156" stroke="#1e293b" stroke-width="1.0"/>
  <line x1="{x0}" y1="156" x2="{x0 + bar_w}" y2="156" stroke="#1e293b" stroke-width="1.0"/>

  <text x="168" y="37" text-anchor="end" class="svg-b">M1 ローカル (モック)</text>
  <text x="168" y="48" text-anchor="end" class="svg-s">(推論 0 s ベースライン, 5 通話)</text>
  {"".join(mock_parts)}

  <text x="168" y="79" text-anchor="end" class="svg-b">M2 ローカル GPU</text>
  <text x="168" y="91" text-anchor="end" class="svg-s">(RTX 3060, 10 通話)</text>
  {draw_stacked(67, 0, "中央値 1.941 s")}

  <text x="168" y="125" text-anchor="end" class="svg-b-navy">最終本番 (AWS+Colab T4)</text>
  <text x="168" y="137" text-anchor="end" class="svg-s">(CloudFront→relay→Colab, 5 通話)</text>
  {draw_stacked(113, 1, "中央値 2.659 s")}

  {"".join(legend)}
</svg>
"""


def fig_ecs_vpc_origin() -> str:
    """図10: 追加検証した CloudFront VPC Origin + 内部 NLB/ALB + ECS Fargate ARM64 構成."""
    return f"""
<svg viewBox="0 0 760 236" width="100%" xmlns="http://www.w3.org/2000/svg" class="tikz">
  {SVG_DEFS}
  <!-- Left: Callers / Colab bridge -->
  <rect x="8" y="48" width="114" height="78" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.1"/>
  <text x="65" y="67" text-anchor="middle" class="svg-b">Twilio / ブラウザ</text>
  <text x="65" y="81" text-anchor="middle" class="svg-b-navy">+ Colab bridge</text>
  <text x="65" y="96" text-anchor="middle" class="svg-m">/twiml /twilio</text>
  <text x="65" y="109" text-anchor="middle" class="svg-m">/browser/* /bridge</text>

  <!-- CloudFront -->
  <rect x="148" y="48" width="128" height="78" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="1.3"/>
  <text x="212" y="66" text-anchor="middle" class="svg-b-navy">Amazon CloudFront</text>
  <text x="212" y="80" text-anchor="middle" class="svg-s">TLS 終端 · CachingDisabled</text>
  <text x="212" y="93" text-anchor="middle" class="svg-s">X-Origin-Secret 付与</text>
  <text x="212" y="106" text-anchor="middle" class="svg-s">WebSocket 透過対応</text>
  <text x="212" y="118" text-anchor="middle" class="svg-m">(2026/05〜 VPC Origin)</text>

  <line x1="122" y1="87" x2="146" y2="87" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)" marker-start="url(#arr)"/>
  <text x="134" y="79" text-anchor="middle" class="svg-s">WSS</text>

  <!-- Verification VPC -->
  <rect x="302" y="8" width="450" height="220" rx="3" fill="#fcfcfd" stroke="#334155" stroke-width="1.2"/>
  <text x="312" y="24" class="svg-b">検証 VPC (10.41.0.0/16 · NAT / Endpoint なし · 36 リソース)</text>

  <!-- IGW badge -->
  <rect x="648" y="11" width="96" height="17" rx="2" fill="#ffffff" stroke="#1a365d" stroke-width="0.9"/>
  <text x="696" y="22.5" text-anchor="middle" class="svg-m-navy">IGW (外向き 443)</text>

  <!-- VPC Origin ENI box -->
  <rect x="310" y="48" width="102" height="78" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="1.1" stroke-dasharray="4,2"/>
  <text x="361" y="66" text-anchor="middle" class="svg-b-navy">VPC Origin ENI</text>
  <text x="361" y="80" text-anchor="middle" class="svg-s">CloudFront 管理</text>
  <text x="361" y="93" text-anchor="middle" class="svg-m">VPCOrigins-</text>
  <text x="361" y="104" text-anchor="middle" class="svg-m">Service-SG</text>
  <text x="361" y="118" text-anchor="middle" class="svg-s">閉域 HTTP :80</text>

  <line x1="276" y1="87" x2="308" y2="87" stroke="#1a365d" stroke-width="1.2" marker-end="url(#arr-navy)" marker-start="url(#arr-navy)"/>
  <text x="292" y="78" text-anchor="middle" class="svg-s-navy">閉域</text>

  <!-- Private Subnet + Internal LB -->
  <rect x="444" y="34" width="128" height="108" rx="2" fill="#f1f5f9" stroke="#475569" stroke-width="0.9" stroke-dasharray="4,2"/>
  <text x="508" y="46" text-anchor="middle" class="svg-s">プライベートサブネット</text>
  <rect x="451" y="52" width="114" height="82" rx="2" fill="#ffffff" stroke="#1a365d" stroke-width="1.15"/>
  <text x="508" y="67" text-anchor="middle" class="svg-b-navy">Internal NLB / ALB</text>
  <text x="508" y="80" text-anchor="middle" class="svg-s">NLB: 1 AZ · TCP:80</text>
  <text x="508" y="92" text-anchor="middle" class="svg-s">ALB: 2 AZ · HTTP:80</text>
  <text x="508" y="105" text-anchor="middle" class="svg-m">preserve_client_ip</text>
  <text x="508" y="115" text-anchor="middle" class="svg-m">=false (NLB)</text>
  <text x="508" y="128" text-anchor="middle" class="svg-s">HC: HTTP /healthz</text>

  <line x1="412" y1="87" x2="449" y2="87" stroke="#1a365d" stroke-width="1.1" marker-end="url(#arr-navy)" marker-start="url(#arr-navy)"/>
  {_pill(428, 76, 22, 11, ":80", "svg-m", "#fcfcfd")}

  <!-- Public Subnet + ECS Fargate -->
  <rect x="606" y="34" width="138" height="108" rx="2" fill="#f4f7f5" stroke="#475569" stroke-width="0.9" stroke-dasharray="4,2"/>
  <text x="675" y="46" text-anchor="middle" class="svg-s">パブリックサブネット</text>
  <rect x="613" y="52" width="124" height="82" rx="2" fill="#ffffff" stroke="#1a365d" stroke-width="1.2"/>
  <text x="675" y="67" text-anchor="middle" class="svg-b-navy">ECS Fargate ARM64</text>
  <text x="675" y="80" text-anchor="middle" class="svg-m">0.25 vCPU / 512 MiB</text>
  <text x="675" y="92" text-anchor="middle" class="svg-s">desired=1 (min0/max100)</text>
  <text x="675" y="105" text-anchor="middle" class="svg-s">SG: LB のみ :8080 許可</text>
  <text x="675" y="117" text-anchor="middle" class="svg-s-red">公開 IP:8080 直接遮断</text>
  <text x="675" y="129" text-anchor="middle" class="svg-m">assign_public_ip=true</text>

  <line x1="565" y1="87" x2="611" y2="87" stroke="#1a365d" stroke-width="1.1" marker-end="url(#arr-navy)" marker-start="url(#arr-navy)"/>
  {_pill(589, 76, 30, 11, ":8080", "svg-m", "#fcfcfd")}

  <!-- Bottom Right: ECR / SSM / CloudWatch Logs via IGW -->
  <rect x="606" y="166" width="138" height="52" rx="2" fill="#ffffff" stroke="#64748b" stroke-width="0.9"/>
  <text x="675" y="181" text-anchor="middle" class="svg-b">ECR / SSM / Logs</text>
  <text x="675" y="195" text-anchor="middle" class="svg-s">IGW 経由 443/53 取得</text>
  <text x="675" y="209" text-anchor="middle" class="svg-m">pva-boundary v2</text>

  <line x1="675" y1="134" x2="675" y2="164" stroke="#64748b" stroke-width="1.0" stroke-dasharray="3,2" marker-end="url(#arr-muted)"/>
  <text x="712" y="154" text-anchor="middle" class="svg-s">TCP 443 / DNS</text>

  <!-- Bottom Left: Security & single-task constraints note -->
  <rect x="310" y="166" width="276" height="52" rx="2" fill="#f8fafc" stroke="#94a3b8" stroke-width="0.8"/>
  <text x="320" y="180" class="svg-b">セキュリティ境界と単一タスク制約</text>
  <text x="320" y="194" class="svg-s">• 公開 IP への直接 curl :8080 は SG で全遮断 (実測 5 s タイムアウト)</text>
  <text x="320" y="208" class="svg-s">• BridgePool 制約により単一タスク固定 (置換時 101–200 s 瞬断)</text>
</svg>
"""
