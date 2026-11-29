"""TikZ-inspired monochrome/slate vector SVG diagrams for the technical report.

Every diagram uses crisp geometric primitives, exact component/protocol names from the
codebase, and matching serif/gothic/monospace font stacks so the output reads like a
LaTeX monograph.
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
        f'rx="1.5" fill="{bg}" fill-opacity="0.94"/>'
        f'<text x="{cx:.1f}" y="{cy + 3.0:.1f}" text-anchor="middle" class="{cls}">{text}</text>'
    )


def fig_system_architecture() -> str:
    """図1: システム全体アーキテクチャおよびネットワークトポロジ."""
    return f"""
<svg viewBox="0 0 760 456" width="100%" xmlns="http://www.w3.org/2000/svg" class="tikz">
  {SVG_DEFS}
  <!-- Top External Tier -->
  <rect x="8" y="8" width="96" height="48" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.1"/>
  <text x="56" y="28" text-anchor="middle" class="svg-b">発信者 (PSTN)</text>
  <text x="56" y="43" text-anchor="middle" class="svg-s">+81 50-1809-7600</text>

  <rect x="136" y="8" width="132" height="48" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.1"/>
  <text x="202" y="26" text-anchor="middle" class="svg-b">Twilio Voice</text>
  <text x="202" y="39" text-anchor="middle" class="svg-m">POST /twiml · Streams</text>
  <text x="202" y="51" text-anchor="middle" class="svg-s">μ-law 8 kHz · 20 ms JSON</text>

  <rect x="330" y="8" width="214" height="48" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="1.3"/>
  <text x="437" y="25" text-anchor="middle" class="svg-b-navy">Amazon CloudFront (TLS 終端)</text>
  <text x="437" y="38" text-anchor="middle" class="svg-m">*.cloudfront.net · CachingDisabled</text>
  <text x="437" y="50" text-anchor="middle" class="svg-s">X-Origin-Secret 付与 · Auth/Sig/WS 転送</text>

  <!-- Arrows top tier -->
  <line x1="104" y1="32" x2="134" y2="32" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <text x="119" y="26" text-anchor="middle" class="svg-s">音声</text>

  <line x1="268" y1="32" x2="328" y2="32" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)" marker-start="url(#arr)"/>
  <text x="298" y="24" text-anchor="middle" class="svg-m">HTTPS/WSS</text>
  <text x="298" y="45" text-anchor="middle" class="svg-s">署名付き</text>

  <!-- AWS VPC Container -->
  <rect x="8" y="96" width="538" height="350" rx="3" fill="#fcfcfd" stroke="#334155" stroke-width="1.2"/>
  <text x="18" y="113" class="svg-b">AWS VPC (ap-northeast-1a, 10.40.0.0/16) — Terraform 42 リソース</text>
  <text x="18" y="440" class="svg-s">運用アクセス: SSM Session Manager のみ (SSH ポート非開放・パブリック鍵なし)</text>

  <!-- IGW Badge on VPC top border -->
  <rect x="376" y="84" width="122" height="20" rx="2" fill="#ffffff" stroke="#1a365d" stroke-width="1.0"/>
  <text x="437" y="97" text-anchor="middle" class="svg-m-navy">Internet Gateway (IGW)</text>

  <!-- Public Subnet -->
  <rect x="20" y="126" width="514" height="104" rx="2" fill="#f4f7f5" stroke="#475569" stroke-width="0.9" stroke-dasharray="4,2"/>
  <text x="29" y="141" class="svg-b">パブリックサブネット (10.40.0.0/24)  0.0.0.0/0 → IGW</text>
  <text x="526" y="141" text-anchor="end" class="svg-s">map_public_ip_on_launch (EIP なし)</text>

  <rect x="34" y="152" width="174" height="68" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.1"/>
  <text x="121" y="169" text-anchor="middle" class="svg-b">pva-nat (NAT インスタンス)</text>
  <text x="121" y="182" text-anchor="middle" class="svg-m">fck-nat · t4g.nano (arm64)</text>
  <text x="121" y="195" text-anchor="middle" class="svg-s">source_dest_check = false</text>
  <text x="121" y="208" text-anchor="middle" class="svg-s">SG: 10.40.1.0/24 から全許可</text>

  <rect x="320" y="152" width="202" height="68" rx="2" fill="#ffffff" stroke="#1a365d" stroke-width="1.2"/>
  <text x="421" y="169" text-anchor="middle" class="svg-b-navy">pva-relay (t4g.micro · FastAPI)</text>
  <text x="421" y="182" text-anchor="middle" class="svg-m">TCP :80 → :8080  /twiml /twilio /bridge</text>
  <text x="421" y="195" text-anchor="middle" class="svg-s">SG: CloudFront Prefix List のみ許可</text>
  <text x="421" y="208" text-anchor="middle" class="svg-s">BridgePool (FIFO) · 透過 JSON 中継</text>

  <!-- CloudFront -> IGW -> relay -->
  <line x1="437" y1="56" x2="437" y2="83" stroke="#1a365d" stroke-width="1.2"/>
  <line x1="437" y1="104" x2="437" y2="150" stroke="#1a365d" stroke-width="1.2" marker-end="url(#arr-navy)"/>
  {_pill(437, 118, 134, 13, "HTTP :80 + X-Origin-Secret", "svg-m-navy", "#fcfcfd")}

  <!-- Private Subnet -->
  <rect x="20" y="246" width="514" height="182" rx="2" fill="#faf7f2" stroke="#475569" stroke-width="0.9" stroke-dasharray="4,2"/>
  <text x="29" y="261" class="svg-b">プライベートサブネット (10.40.1.0/24)  0.0.0.0/0 → pva-nat ENI</text>
  <text x="526" y="261" text-anchor="end" class="svg-s">SG: インバウンド全拒否 (0 ルール)</text>

  <!-- voice-infra EC2 -->
  <rect x="32" y="272" width="490" height="146" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.1"/>
  <text x="42" y="288" class="svg-b">pva-voice (t4g.medium · arm64 · 4 GiB RAM) — docker compose (network_mode: host)</text>

  <!-- 3 containers with generous spacing for arrows -->
  <rect x="42" y="299" width="136" height="108" rx="2" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>
  <text x="110" y="315" text-anchor="middle" class="svg-b">bridge</text>
  <text x="110" y="328" text-anchor="middle" class="svg-s">待機 WS プール (2 本)</text>
  <text x="110" y="341" text-anchor="middle" class="svg-s">G.711 μ-law ⇔ int16</text>
  <text x="110" y="354" text-anchor="middle" class="svg-s">CallSession 状態機械</text>
  <text x="110" y="367" text-anchor="middle" class="svg-s">20 ms ペーサー (60 ms)</text>
  <text x="110" y="380" text-anchor="middle" class="svg-s">phone.clear → clear</text>
  <text x="110" y="395" text-anchor="middle" class="svg-m">heartbeat=20s</text>

  <rect x="220" y="299" width="114" height="108" rx="2" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>
  <text x="277" y="315" text-anchor="middle" class="svg-b">livekit-server</text>
  <text x="277" y="328" text-anchor="middle" class="svg-m">v1.13.11 (単一ノード)</text>
  <text x="277" y="343" text-anchor="middle" class="svg-m">WS/API :7880</text>
  <text x="277" y="356" text-anchor="middle" class="svg-m">ICE TCP :7881</text>
  <text x="277" y="369" text-anchor="middle" class="svg-m">ICE UDP :7882</text>
  <text x="277" y="384" text-anchor="middle" class="svg-s">use_external_ip: false</text>
  <text x="277" y="397" text-anchor="middle" class="svg-s">call-&lt;CallSid&gt;</text>

  <rect x="376" y="299" width="136" height="108" rx="2" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>
  <text x="444" y="315" text-anchor="middle" class="svg-b">agent</text>
  <text x="444" y="328" text-anchor="middle" class="svg-m">livekit-agents 1.9</text>
  <text x="444" y="341" text-anchor="middle" class="svg-s">Silero VAD (事前ロード)</text>
  <text x="444" y="354" text-anchor="middle" class="svg-s">Multilingual EOU 判定</text>
  <text x="444" y="367" text-anchor="middle" class="svg-s">STT → LLM → TTS 制御</text>
  <text x="444" y="380" text-anchor="middle" class="svg-s">signal_barge_in 判定</text>
  <text x="444" y="395" text-anchor="middle" class="svg-m">Healthcheck :8081/</text>

  <!-- Internal host arrows (42px gaps) -->
  <line x1="178" y1="353" x2="218" y2="353" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)" marker-start="url(#arr)"/>
  <text x="198" y="344" text-anchor="middle" class="svg-s">WebRTC</text>
  <text x="198" y="366" text-anchor="middle" class="svg-m">PCM 8k</text>

  <line x1="334" y1="353" x2="374" y2="353" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)" marker-start="url(#arr)"/>
  <text x="354" y="344" text-anchor="middle" class="svg-s">WebRTC</text>
  <text x="354" y="366" text-anchor="middle" class="svg-m">loopback</text>

  <!-- Outbound WSS path: bridge -> NAT -> Internet -> CloudFront -->
  <path d="M 110 299 L 110 222" fill="none" stroke="#1a365d" stroke-width="1.2" marker-end="url(#arr-navy)"/>
  {_pill(110, 236, 134, 13, "外向き WSS (Bearer 認証)", "svg-m-navy", "#fcfcfd")}

  <path d="M 121 152 L 121 72 L 368 72 L 368 58" fill="none" stroke="#1a365d" stroke-width="1.2" stroke-dasharray="5,2.5" marker-end="url(#arr-navy)"/>
  {_pill(246, 72, 224, 13, "NAT → インターネット経由 → CloudFront (/bridge)", "svg-s-navy", "#ffffff")}

  <!-- Right Side: Colab T4 -->
  <rect x="588" y="218" width="164" height="228" rx="3" fill="#f8f9fc" stroke="#1a365d" stroke-width="1.2"/>
  <text x="670" y="236" text-anchor="middle" class="svg-b-navy">Google Colab (T4 · 16 GB)</text>
  <text x="670" y="249" text-anchor="middle" class="svg-m">colab/gateway (:8000)</text>

  <rect x="598" y="260" width="144" height="34" rx="2" fill="#ffffff" stroke="#475569" stroke-width="0.9"/>
  <text x="670" y="274" text-anchor="middle" class="svg-b">STT: faster-whisper</text>
  <text x="670" y="287" text-anchor="middle" class="svg-s">large-v3-turbo (fp16, b=5)</text>

  <rect x="598" y="301" width="144" height="40" rx="2" fill="#ffffff" stroke="#475569" stroke-width="0.9"/>
  <text x="670" y="315" text-anchor="middle" class="svg-b">LLM: Ollama 0.40.17</text>
  <text x="670" y="327" text-anchor="middle" class="svg-s">gemma3:4b (Q4_K_M · 4096)</text>
  <text x="670" y="337" text-anchor="middle" class="svg-m">127.0.0.1:11434 SSE</text>

  <rect x="598" y="348" width="144" height="34" rx="2" fill="#ffffff" stroke="#475569" stroke-width="0.9"/>
  <text x="670" y="362" text-anchor="middle" class="svg-b">TTS: Style-Bert-VITS2</text>
  <text x="670" y="375" text-anchor="middle" class="svg-s">koharune-ami (24 kHz)</text>

  <rect x="598" y="390" width="144" height="46" rx="2" fill="#ffffff" stroke="#64748b" stroke-width="0.9" stroke-dasharray="3,2"/>
  <text x="670" y="405" text-anchor="middle" class="svg-m">ngrok 固定ドメイン公開</text>
  <text x="670" y="417" text-anchor="middle" class="svg-s">X-Colab-Endpoint 付与</text>
  <text x="670" y="429" text-anchor="middle" class="svg-s">colab/ops 自動起動・停止</text>

  <!-- agent -> NAT -> ngrok -> Colab -->
  <path d="M 512 353 L 586 353" fill="none" stroke="#1e293b" stroke-width="1.2" marker-end="url(#arr)"/>
  {_pill(550, 339, 54, 12, "HTTPS", "svg-m", "#ffffff")}
  {_pill(550, 366, 62, 12, "NAT/ngrok", "svg-s", "#ffffff")}
  {_pill(550, 378, 62, 12, "OpenAI 互換", "svg-s", "#ffffff")}

  <!-- Top Right: AWS Ops / SSM / S3 -->
  <rect x="588" y="8" width="164" height="184" rx="3" fill="#ffffff" stroke="#64748b" stroke-width="1.0"/>
  <text x="670" y="26" text-anchor="middle" class="svg-b">運用・配布・秘密管理</text>
  <rect x="598" y="36" width="144" height="38" rx="2" fill="#f8fafc" stroke="#94a3b8" stroke-width="0.8"/>
  <text x="670" y="51" text-anchor="middle" class="svg-b">SSM Parameter Store</text>
  <text x="670" y="64" text-anchor="middle" class="svg-m">/shared /relay /voice</text>

  <rect x="598" y="82" width="144" height="38" rx="2" fill="#f8fafc" stroke="#94a3b8" stroke-width="0.8"/>
  <text x="670" y="97" text-anchor="middle" class="svg-b">S3 (pva-artifacts-*)</text>
  <text x="670" y="110" text-anchor="middle" class="svg-s">releases/&lt;sha&gt;.tar.gz (7日)</text>

  <rect x="598" y="128" width="144" height="52" rx="2" fill="#f8fafc" stroke="#94a3b8" stroke-width="0.8"/>
  <text x="670" y="143" text-anchor="middle" class="svg-b">IAM Boundary &amp; SSM</text>
  <text x="670" y="156" text-anchor="middle" class="svg-s">pva-boundary で権限制限</text>
  <text x="670" y="169" text-anchor="middle" class="svg-s">stack.sh → RunShellScript</text>

  <path d="M 588 156 L 524 182" fill="none" stroke="#64748b" stroke-width="0.9" stroke-dasharray="3,2" marker-end="url(#arr-muted)"/>
  <path d="M 588 172 L 524 282" fill="none" stroke="#64748b" stroke-width="0.9" stroke-dasharray="3,2" marker-end="url(#arr-muted)"/>
</svg>
"""


def fig_relay_internals() -> str:
    """図2: relay 内部構造と BridgePool ペアリング・双方向透過中継."""
    return f"""
<svg viewBox="0 0 760 302" width="100%" xmlns="http://www.w3.org/2000/svg" class="tikz">
  {SVG_DEFS}
  <!-- Outer relay box -->
  <rect x="110" y="8" width="540" height="286" rx="3" fill="#fcfcfd" stroke="#1e293b" stroke-width="1.2"/>
  <text x="122" y="25" class="svg-b">relay (FastAPI / Uvicorn :8080) — relay/app/main.py, pool.py, twilio_signature.py</text>

  <!-- Middleware bar -->
  <rect x="124" y="36" width="512" height="32" rx="2" fill="#f1f5f9" stroke="#1a365d" stroke-width="1.0"/>
  <text x="380" y="50" text-anchor="middle" class="svg-b-navy">OriginSecretMiddleware (ASGI 層)</text>
  <text x="380" y="62" text-anchor="middle" class="svg-s">X-Origin-Secret を hmac.compare_digest 検証 (/healthz 除外) — 不一致時 HTTP 403 / WS 1008</text>

  <!-- Left external: Twilio -->
  <rect x="8" y="92" width="86" height="58" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="51" y="112" text-anchor="middle" class="svg-b">Twilio</text>
  <text x="51" y="125" text-anchor="middle" class="svg-m">POST /twiml</text>
  <text x="51" y="138" text-anchor="middle" class="svg-m">WS /twilio</text>

  <!-- Right external: Bridge -->
  <rect x="666" y="92" width="86" height="58" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="709" y="112" text-anchor="middle" class="svg-b">bridge</text>
  <text x="709" y="125" text-anchor="middle" class="svg-m">WS /bridge</text>
  <text x="709" y="138" text-anchor="middle" class="svg-s">POOL_SIZE=2</text>

  <!-- Twilio Handler -->
  <rect x="124" y="80" width="186" height="172" rx="2" fill="#ffffff" stroke="#334155" stroke-width="1.0"/>
  <text x="217" y="96" text-anchor="middle" class="svg-b">Twilio 側ハンドラ</text>
  <rect x="134" y="104" width="166" height="34" rx="2" fill="#f8fafc" stroke="#94a3b8" stroke-width="0.8"/>
  <text x="217" y="118" text-anchor="middle" class="svg-m">POST /twiml &amp; WS /twilio</text>
  <text x="217" y="130" text-anchor="middle" class="svg-s">HMAC-SHA1 署名検証 (式 1)</text>

  <rect x="134" y="146" width="166" height="44" rx="2" fill="#f8fafc" stroke="#94a3b8" stroke-width="0.8"/>
  <text x="217" y="160" text-anchor="middle" class="svg-b">start 待機バッファ</text>
  <text x="217" y="172" text-anchor="middle" class="svg-s">pending[] に最大 8 件蓄積</text>
  <text x="217" y="183" text-anchor="middle" class="svg-s">event=="start" で acquire()</text>

  <rect x="134" y="198" width="166" height="46" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="0.9"/>
  <text x="217" y="212" text-anchor="middle" class="svg-b">上り透過ループ</text>
  <text x="217" y="224" text-anchor="middle" class="svg-s">pending 掃出し → iter_text()</text>
  <text x="217" y="236" text-anchor="middle" class="svg-m">bridge.ws.send_text(raw)</text>

  <!-- BridgePool center (compact so bottom relay arrow clears cleanly) -->
  <rect x="326" y="84" width="108" height="146" rx="2" fill="#f8f9fc" stroke="#1a365d" stroke-width="1.1"/>
  <text x="380" y="100" text-anchor="middle" class="svg-b-navy">BridgePool</text>
  <text x="380" y="112" text-anchor="middle" class="svg-s">(単一所有権 FIFO)</text>

  <rect x="336" y="121" width="88" height="34" rx="2" fill="#ffffff" stroke="#475569" stroke-width="0.8"/>
  <text x="380" y="135" text-anchor="middle" class="svg-m">_idle: deque</text>
  <text x="380" y="147" text-anchor="middle" class="svg-s">[IdleBridge, ...]</text>

  <rect x="336" y="162" width="88" height="34" rx="2" fill="#ffffff" stroke="#475569" stroke-width="0.8"/>
  <text x="380" y="176" text-anchor="middle" class="svg-m">_waiters: deque</text>
  <text x="380" y="188" text-anchor="middle" class="svg-s">[Future, ...]</text>

  <text x="380" y="216" text-anchor="middle" class="svg-m">/healthz → len(_idle)</text>

  <!-- Bridge Handler -->
  <rect x="450" y="80" width="186" height="172" rx="2" fill="#ffffff" stroke="#334155" stroke-width="1.0"/>
  <text x="543" y="96" text-anchor="middle" class="svg-b">Bridge 側ハンドラ</text>
  <rect x="460" y="104" width="166" height="34" rx="2" fill="#f8fafc" stroke="#94a3b8" stroke-width="0.8"/>
  <text x="543" y="118" text-anchor="middle" class="svg-m">WS /bridge</text>
  <text x="543" y="130" text-anchor="middle" class="svg-s">Bearer BRIDGE_TOKEN 検証</text>

  <rect x="460" y="146" width="166" height="44" rx="2" fill="#f8fafc" stroke="#94a3b8" stroke-width="0.8"/>
  <text x="543" y="160" text-anchor="middle" class="svg-b">待機登録 (IdleBridge)</text>
  <text x="543" y="172" text-anchor="middle" class="svg-m">peer: Future[WebSocket]</text>
  <text x="543" y="183" text-anchor="middle" class="svg-s">割当前送信は警告し切断</text>

  <rect x="460" y="198" width="166" height="46" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="0.9"/>
  <text x="543" y="212" text-anchor="middle" class="svg-b">下り透過ループ</text>
  <text x="543" y="224" text-anchor="middle" class="svg-s">peer.done() 確認後</text>
  <text x="543" y="236" text-anchor="middle" class="svg-m">peer.result().send_text()</text>

  <!-- External Arrows -->
  <line x1="94" y1="121" x2="122" y2="121" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)" marker-start="url(#arr)"/>
  <line x1="638" y1="121" x2="664" y2="121" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)" marker-start="url(#arr)"/>

  <!-- Pool interactions -->
  <line x1="310" y1="168" x2="324" y2="168" stroke="#1a365d" stroke-width="1.0" marker-end="url(#arr-navy)"/>
  <line x1="450" y1="168" x2="436" y2="168" stroke="#1a365d" stroke-width="1.0" marker-end="url(#arr-navy)"/>

  <!-- Clean cross-relay arrow BELOW BridgePool (y=266) -->
  <path d="M 217 252 L 217 268 L 543 268 L 543 254" fill="none" stroke="#1a365d" stroke-width="1.1" stroke-dasharray="4,2" marker-end="url(#arr-navy)" marker-start="url(#arr-navy)"/>
  {_pill(380, 268, 286, 15, "peer.set_result(ws) 相互束縛 (双方向 JSON 透過中継)", "svg-s-navy", "#fcfcfd")}
  <text x="380" y="287" text-anchor="middle" class="svg-s">1 接続 = 1 通話: どちらの端点が切断しても finally 節で pool.discard() と対向 WS クローズを確実に実行</text>
</svg>
"""


def fig_bridge_pipeline() -> str:
    """図3: bridge 内部オーディオ処理パイプラインと CallSession 状態機械."""
    return f"""
<svg viewBox="0 0 760 336" width="100%" xmlns="http://www.w3.org/2000/svg" class="tikz">
  {SVG_DEFS}
  <!-- Top: Upstream Path -->
  <rect x="8" y="8" width="744" height="92" rx="3" fill="#fcfcfd" stroke="#334155" stroke-width="1.0"/>
  <text x="18" y="24" class="svg-b-navy">上り経路 (Caller → LiveKit): 8 kHz μ-law JSON → 16-bit PCM WebRTC</text>

  <rect x="20" y="36" width="122" height="52" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="81" y="53" text-anchor="middle" class="svg-b">pool.py</text>
  <text x="81" y="66" text-anchor="middle" class="svg-m">ws.receive()</text>
  <text x="81" y="79" text-anchor="middle" class="svg-s">先頭受信で通話分離</text>

  <rect x="168" y="36" width="134" height="52" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="235" y="53" text-anchor="middle" class="svg-b">events.parse_event</text>
  <text x="235" y="66" text-anchor="middle" class="svg-s">タグ付き共用体へ検証</text>
  <text x="235" y="79" text-anchor="middle" class="svg-m">Base64 → 160 B μ-law</text>

  <rect x="328" y="36" width="134" height="52" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="395" y="53" text-anchor="middle" class="svg-b">ulaw_decode (LUT)</text>
  <text x="395" y="66" text-anchor="middle" class="svg-m">_DECODE[uint8[160]]</text>
  <text x="395" y="79" text-anchor="middle" class="svg-s">int16[160] (audioop 一致)</text>

  <rect x="488" y="36" width="126" height="52" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="551" y="53" text-anchor="middle" class="svg-b">CallSession</text>
  <text x="551" y="66" text-anchor="middle" class="svg-s">JOINING 中は破棄計数</text>
  <text x="551" y="79" text-anchor="middle" class="svg-s">ACTIVE 時のみ送出</text>

  <rect x="638" y="36" width="102" height="52" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="1.1"/>
  <text x="689" y="53" text-anchor="middle" class="svg-b-navy">LiveKitLeg</text>
  <text x="689" y="66" text-anchor="middle" class="svg-m">AudioSource(8k,1)</text>
  <text x="689" y="79" text-anchor="middle" class="svg-s">capture_frame()</text>

  <line x1="142" y1="62" x2="166" y2="62" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <line x1="302" y1="62" x2="326" y2="62" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <line x1="462" y1="62" x2="486" y2="62" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <line x1="614" y1="62" x2="636" y2="62" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>

  <!-- Middle: Downstream Path -->
  <rect x="8" y="112" width="744" height="118" rx="3" fill="#fcfcfd" stroke="#334155" stroke-width="1.0"/>
  <text x="18" y="128" class="svg-b-navy">下り経路 (LiveKit → Twilio): WebRTC 音声 → 20 ms 均等ペーシング送出 &amp; 割り込み clear 制御</text>

  <rect x="626" y="140" width="114" height="54" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="1.1"/>
  <text x="683" y="156" text-anchor="middle" class="svg-b-navy">AudioStream</text>
  <text x="683" y="169" text-anchor="middle" class="svg-m">8000 Hz, 1 ch</text>
  <text x="683" y="182" text-anchor="middle" class="svg-s">任意長 int16 フレーム</text>

  <rect x="476" y="140" width="124" height="54" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="538" y="156" text-anchor="middle" class="svg-b">Rechunker</text>
  <text x="538" y="169" text-anchor="middle" class="svg-s">端数バッファ保持</text>
  <text x="538" y="182" text-anchor="middle" class="svg-m">厳密 160 サンプル分割</text>

  <rect x="330" y="140" width="120" height="54" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="390" y="156" text-anchor="middle" class="svg-b">ulaw_encode</text>
  <text x="390" y="169" text-anchor="middle" class="svg-m">_ENCODE[uint16]</text>
  <text x="390" y="182" text-anchor="middle" class="svg-s">→ _frames deque</text>

  <rect x="164" y="140" width="140" height="54" rx="2" fill="#ffffff" stroke="#1a365d" stroke-width="1.1"/>
  <text x="234" y="155" text-anchor="middle" class="svg-b-navy">Outbound.run ペーサー</text>
  <text x="234" y="168" text-anchor="middle" class="svg-m">_playhead, lead_s=60ms</text>
  <text x="234" y="181" text-anchor="middle" class="svg-s">_generation で世代検証</text>

  <rect x="20" y="140" width="118" height="54" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="79" y="156" text-anchor="middle" class="svg-b">relay WS 送出</text>
  <text x="79" y="169" text-anchor="middle" class="svg-m">event: "media"</text>
  <text x="79" y="182" text-anchor="middle" class="svg-m">event: "clear"</text>

  <!-- Right-to-left arrows -->
  <line x1="626" y1="167" x2="602" y2="167" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <line x1="476" y1="167" x2="452" y2="167" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <line x1="330" y1="167" x2="306" y2="167" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <line x1="164" y1="167" x2="140" y2="167" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>

  <!-- Barge-in clear control line -->
  <path d="M 683 194 L 683 216 L 234 216 L 234 196" fill="none" stroke="#8b1e24" stroke-width="1.1" stroke-dasharray="4,2" marker-end="url(#arr-red)"/>
  {_pill(458, 216, 336, 15, 'data_received(topic="phone.clear") → clear(): 残キュー破棄・_generation++', "svg-s-red", "#fcfcfd")}

  <!-- Bottom: CallSession FSM -->
  <rect x="8" y="242" width="744" height="86" rx="3" fill="#ffffff" stroke="#334155" stroke-width="1.0"/>
  <text x="18" y="258" class="svg-b">CallSession 状態遷移 (bridge/call.py)</text>

  <rect x="30" y="278" width="132" height="36" rx="16" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>
  <text x="96" y="300" text-anchor="middle" class="svg-m">AWAITING_START</text>

  <rect x="218" y="278" width="112" height="36" rx="16" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>
  <text x="274" y="300" text-anchor="middle" class="svg-m">JOINING</text>

  <rect x="392" y="278" width="112" height="36" rx="16" fill="#eef2f7" stroke="#1a365d" stroke-width="1.3"/>
  <text x="448" y="300" text-anchor="middle" class="svg-m-navy">ACTIVE</text>

  <rect x="590" y="278" width="128" height="36" rx="16" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>
  <text x="654" y="300" text-anchor="middle" class="svg-m">ENDED</text>

  <line x1="162" y1="296" x2="216" y2="296" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <text x="189" y="289" text-anchor="middle" class="svg-s">Start 受信</text>

  <line x1="330" y1="296" x2="390" y2="296" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <text x="360" y="289" text-anchor="middle" class="svg-s">join 完了</text>

  <line x1="504" y1="296" x2="588" y2="296" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <text x="546" y="287" text-anchor="middle" class="svg-s">Stop / WS断 /</text>
  <text x="546" y="308" text-anchor="middle" class="svg-s">Agent 退出</text>

  <path d="M 274 278 L 274 261 L 654 261 L 654 276" fill="none" stroke="#64748b" stroke-width="0.9" stroke-dasharray="3,2" marker-end="url(#arr-muted)"/>
  {_pill(464, 261, 206, 14, "join 失敗 / Stop (Room 削除・全タスク cancel)", "svg-s", "#ffffff")}
</svg>
"""


def fig_agent_gateway() -> str:
    """図4: agent カスケードパイプラインと colab/gateway GPU 推論内部アーキテクチャ."""
    return f"""
<svg viewBox="0 0 760 318" width="100%" xmlns="http://www.w3.org/2000/svg" class="tikz">
  {SVG_DEFS}
  <!-- Left container: voice-infra/agent -->
  <rect x="8" y="8" width="362" height="302" rx="3" fill="#fcfcfd" stroke="#1e293b" stroke-width="1.2"/>
  <text x="18" y="25" class="svg-b">voice-infra/agent (livekit-agents 1.9)</text>
  <text x="360" y="25" text-anchor="end" class="svg-m">prewarm + OFFLINE</text>

  <!-- Pipeline stages (shifted right by 10px so left red rail is completely clear) -->
  <rect x="30" y="38" width="154" height="40" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="107" y="54" text-anchor="middle" class="svg-b">1. Silero VAD</text>
  <text x="107" y="68" text-anchor="middle" class="svg-s">無音 0.55 s で発話区間切出</text>

  <rect x="204" y="38" width="154" height="40" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="1.0"/>
  <text x="281" y="54" text-anchor="middle" class="svg-b-navy">2. openai.STT プラグイン</text>
  <text x="281" y="68" text-anchor="middle" class="svg-m">/v1/audio/transcriptions</text>

  <rect x="30" y="100" width="154" height="44" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="107" y="116" text-anchor="middle" class="svg-b">3. Multilingual EOU</text>
  <text x="107" y="129" text-anchor="middle" class="svg-s">日本語文脈で発話終了判定</text>
  <text x="107" y="140" text-anchor="middle" class="svg-s">(ONNX 推論プロセス ~800 MB)</text>

  <rect x="204" y="100" width="154" height="44" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="1.0"/>
  <text x="281" y="116" text-anchor="middle" class="svg-b-navy">4. openai.LLM プラグイン</text>
  <text x="281" y="129" text-anchor="middle" class="svg-m">SSE /v1/chat/completions</text>
  <text x="281" y="140" text-anchor="middle" class="svg-s">句点・疑問符で文単位分割</text>

  <rect x="204" y="166" width="154" height="46" rx="2" fill="#f8fafc" stroke="#1a365d" stroke-width="1.0"/>
  <text x="281" y="182" text-anchor="middle" class="svg-b-navy">5. openai.TTS プラグイン</text>
  <text x="281" y="195" text-anchor="middle" class="svg-m">WAV /v1/audio/speech</text>
  <text x="281" y="207" text-anchor="middle" class="svg-s">24 kHz → LiveKit トラック送出</text>

  <rect x="30" y="166" width="154" height="46" rx="2" fill="#fff8f8" stroke="#8b1e24" stroke-width="1.0"/>
  <text x="107" y="181" text-anchor="middle" class="svg-b-red">signal_barge_in 監視</text>
  <text x="107" y="194" text-anchor="middle" class="svg-m-xs">old=="speaking" ∧ user=="speaking"</text>
  <text x="107" y="206" text-anchor="middle" class="svg-s-red">reliable data: phone.clear</text>

  <rect x="20" y="232" width="338" height="66" rx="2" fill="#f8fafc" stroke="#64748b" stroke-width="0.9"/>
  <text x="30" y="248" class="svg-b">プロンプト・挨拶・運用パラメータ (agent/session.py)</text>
  <text x="30" y="263" class="svg-s">• 挨拶: 「お電話ありがとうございます。こちらはテスト用の音声エージェントです…」</text>
  <text x="30" y="276" class="svg-s">• 割り込み: interruption.mode="vad", aec_warmup_duration=None</text>
  <text x="30" y="289" class="svg-s">• 登録監視: :8081/ が LiveKit 登録完了まで 503 → Docker HEALTHCHECK 連動</text>

  <!-- Internal agent arrows -->
  <line x1="184" y1="58" x2="202" y2="58" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  <path d="M 281 78 L 281 89 L 107 89 L 107 98" fill="none" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  <line x1="184" y1="122" x2="202" y2="122" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  <line x1="281" y1="144" x2="281" y2="164" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  <!-- Clean left rail for VAD -> barge-in (never touches EOU box) -->
  <path d="M 30 58 L 18 58 L 18 189 L 28 189" fill="none" stroke="#8b1e24" stroke-width="1.0" stroke-dasharray="3,2" marker-end="url(#arr-red)"/>

  <!-- Right container: colab/gateway -->
  <rect x="406" y="8" width="346" height="302" rx="3" fill="#fcfcfd" stroke="#1a365d" stroke-width="1.2"/>
  <text x="416" y="25" class="svg-b-navy">colab/gateway (Colab T4 · FastAPI :8000)</text>
  <text x="742" y="25" text-anchor="end" class="svg-m">Bearer API_KEY</text>

  <!-- STT row -->
  <rect x="418" y="38" width="120" height="44" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="0.9"/>
  <text x="478" y="54" text-anchor="middle" class="svg-m">stt_lock</text>
  <text x="478" y="67" text-anchor="middle" class="svg-s">asyncio.to_thread()</text>
  <text x="478" y="78" text-anchor="middle" class="svg-s">GPU 推論直列化</text>

  <rect x="556" y="38" width="184" height="44" rx="2" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>
  <text x="648" y="53" text-anchor="middle" class="svg-b">WhisperSTT (CTranslate2)</text>
  <text x="648" y="66" text-anchor="middle" class="svg-s">large-v3-turbo · fp16 · beam=5</text>
  <text x="648" y="77" text-anchor="middle" class="svg-m">vad_filter=False, no_ts=True</text>

  <!-- LLM row -->
  <rect x="418" y="100" width="120" height="48" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="0.9"/>
  <text x="478" y="116" text-anchor="middle" class="svg-b">SSE 中継プロキシ</text>
  <text x="478" y="129" text-anchor="middle" class="svg-m">httpx.AsyncClient</text>
  <text x="478" y="141" text-anchor="middle" class="svg-s">行単位ストリーム + TTFT</text>

  <rect x="556" y="100" width="184" height="48" rx="2" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>
  <text x="648" y="115" text-anchor="middle" class="svg-b">ollama serve (127.0.0.1:11434)</text>
  <text x="648" y="128" text-anchor="middle" class="svg-s">gemma3:4b (Q4_K_M · 2.9 GB)</text>
  <text x="648" y="141" text-anchor="middle" class="svg-m">KEEP_ALIVE=-1, CTX=4096</text>

  <!-- TTS row -->
  <rect x="418" y="166" width="120" height="48" rx="2" fill="#ffffff" stroke="#1e293b" stroke-width="0.9"/>
  <text x="478" y="182" text-anchor="middle" class="svg-m">tts_lock</text>
  <text x="478" y="195" text-anchor="middle" class="svg-s">asyncio.to_thread()</text>
  <text x="478" y="207" text-anchor="middle" class="svg-s">soxr.resample → 24 kHz</text>

  <rect x="556" y="166" width="184" height="48" rx="2" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>
  <text x="648" y="181" text-anchor="middle" class="svg-b">StyleBertVits2TTS</text>
  <text x="648" y="194" text-anchor="middle" class="svg-s">koharune-ami (Neutral) + DeBERTa</text>
  <text x="648" y="207" text-anchor="middle" class="svg-m">BERT fp32 変換 · wav_bytes()</text>

  <!-- RequestLog + Warmup -->
  <rect x="418" y="232" width="322" height="66" rx="2" fill="#f8fafc" stroke="#64748b" stroke-width="0.9"/>
  <text x="427" y="248" class="svg-b">RequestLog (インメモリ 500 件) &amp; 起動ウォームアップ (start.py)</text>
  <text x="427" y="263" class="svg-s">• GET /requests (NDJSON): stt.seconds, first_token_s, first_audio_s 記録</text>
  <text x="427" y="276" class="svg-s">• 4 往復漸増会話で CUDA JIT 完了 + CUDA_CACHE_PATH (~65 MB) 保存</text>
  <text x="427" y="289" class="svg-s">• 全モデル HF リビジョン固定 (safetensors / CTranslate2 / GGUF のみ)</text>

  <!-- Gateway internal arrows -->
  <line x1="538" y1="60" x2="554" y2="60" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  <line x1="538" y1="124" x2="554" y2="124" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  <line x1="538" y1="190" x2="554" y2="190" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>

  <!-- Cross HTTP arrows between agent and gateway -->
  <line x1="358" y1="58" x2="416" y2="58" stroke="#1a365d" stroke-width="1.1" marker-end="url(#arr-navy)" marker-start="url(#arr-navy)"/>
  <line x1="358" y1="122" x2="416" y2="122" stroke="#1a365d" stroke-width="1.1" marker-end="url(#arr-navy)" marker-start="url(#arr-navy)"/>
  <line x1="358" y1="188" x2="416" y2="188" stroke="#1a365d" stroke-width="1.1" marker-end="url(#arr-navy)" marker-start="url(#arr-navy)"/>
  {_pill(388, 49, 32, 11, "ngrok", "svg-s", "#ffffff")}
  {_pill(388, 113, 26, 11, "SSE", "svg-s", "#ffffff")}
  {_pill(388, 179, 26, 11, "WAV", "svg-s", "#ffffff")}
</svg>
"""


def fig_seq_call_setup() -> str:
    """図5: 着信確立〜初回挨拶送出シーケンス図."""
    actors = [
        (54, "Twilio"),
        (160, "CloudFront"),
        (272, "relay"),
        (396, "bridge"),
        (518, "LiveKit"),
        (620, "agent"),
        (712, "gateway"),
    ]
    top_y = 34
    bot_y = 406
    lines = []
    for x, name in actors:
        lines.append(
            f'<rect x="{x - 41}" y="8" width="82" height="24" rx="2" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>'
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
        '<rect x="140" y="40" width="380" height="20" rx="2" fill="#f4f7f5" stroke="#64748b" stroke-width="0.8" stroke-dasharray="3,2"/>',
        '<text x="330" y="53" text-anchor="middle" class="svg-s">[事前状態] bridge が NAT→CloudFront→relay へ待機 WS を 2 本維持 (heartbeat=20s)</text>',
        msg(54, 160, 82, "1. POST /twiml (署名付)", 98),
        msg(160, 272, 99, "HTTP + X-Origin-Secret", 104),
        msg(272, 54, 118, '200 XML &lt;Connect&gt;&lt;Stream url="wss://.../twilio"/&gt;', 202, dashed=True),
        msg(54, 272, 141, "2. WSS /twilio (CF 経由) → connected, start", 184, color="#1a365d"),
        note_box(272, 160, 178, "pending[] 蓄積 → BridgePool.acquire(5s)"),
        msg(272, 396, 184, "3. 待機 WS 割当・pending 透過転送", 132, color="#1a365d"),
        msg(396, 272, 206, "3'. 補充用 待機 WS を即時再接続", 130, dashed=True, color="#1a365d"),
        note_box(396, 224, 134, "State: AWAITING → JOINING"),
        msg(396, 518, 248, "4. create_room(call-&lt;CallSid&gt;)", 120),
        msg(396, 518, 268, "5. connect &amp; publish_track(8kHz)", 124),
        msg(396, 518, 288, "6. create_dispatch ※公開後", 116, color="#1a365d"),
        note_box(396, 307, 130, "State: JOINING → ACTIVE"),
        msg(518, 620, 324, "7. Job 割当・entrypoint()", 98),
        msg(620, 712, 343, "8. POST /v1/audio/speech", 96),
        msg(712, 620, 362, "24 kHz WAV (SBV2)", 84, dashed=True),
        msg(620, 518, 378, "9. 挨拶音声配信", 74),
        msg(518, 396, 388, "AudioStream (8k int16)", 96),
        msg(396, 54, 402, "10. Rechunk(160) → μ-law → Outbound 20 ms ペーシング送出 (relay 透過)", 294, color="#1a365d"),
    ]
    return f"""
<svg viewBox="0 0 760 416" width="100%" xmlns="http://www.w3.org/2000/svg" class="tikz">
  {SVG_DEFS}
  {body}
  {"".join(steps)}
</svg>
"""


def fig_seq_turn_bargein() -> str:
    """図6: 発話応答カスケード・割り込み (Barge-in) 制御および終話クリーンアップシーケンス図."""
    actors = [
        (54, "Twilio"),
        (164, "relay"),
        (286, "bridge"),
        (414, "LiveKit"),
        (546, "agent"),
        (686, "gateway"),
    ]
    top_y = 34
    bot_y = 456
    lines = []
    for x, name in actors:
        lines.append(
            f'<rect x="{x - 41}" y="8" width="82" height="24" rx="2" fill="#f8fafc" stroke="#1e293b" stroke-width="1.0"/>'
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
        # Phase A
        band(40, 190, "フェーズ A: 通常発話応答 (STT → EOU → LLM SSE → 文単位 TTS)"),
        msg(54, 286, 73, "media (μ-law 160 B / 20 ms) — relay 透過", 176),
        msg(286, 546, 93, "ulaw_decode → AudioSource(8 kHz PCM) → WebRTC", 204),
        '<rect x="464" y="101" width="164" height="16" rx="1.5" fill="#ffffff" stroke="#64748b" stroke-width="0.75"/>',
        '<text x="546" y="112" text-anchor="middle" class="svg-s">Silero VAD 無音 0.55 s 検出</text>',
        msg(546, 686, 134, "POST /v1/audio/transcriptions", 122),
        msg(686, 546, 152, '200 {"text":"..."} (Whisper)', 116, dashed=True),
        '<rect x="464" y="159" width="164" height="16" rx="1.5" fill="#ffffff" stroke="#64748b" stroke-width="0.75"/>',
        '<text x="546" y="170" text-anchor="middle" class="svg-s">Multilingual EOU 発話完了判定</text>',
        msg(546, 686, 191, "chat/completions ⇔ SSE", 112, color="#1a365d"),
        msg(546, 686, 208, "句点ごとに audio/speech (WAV)", 130, color="#1a365d"),
        msg(546, 54, 224, "AudioStream(8k) → Rechunk(160) → Outbound 20 ms ペーシング → Twilio media", 312, color="#1a365d"),

        # Phase B
        band(238, 118, "フェーズ B: 割り込み (Barge-in) 制御 — 発話中の電話側バッファ即時フラッシュ", bg="#fff8f8", stroke="#8b1e24"),
        msg(54, 546, 270, "応答再生中に利用者が発話開始 (min_interruption_duration 0.5 s)", 256, color="#8b1e24"),
        '<rect x="438" y="278" width="216" height="16" rx="1.5" fill="#ffffff" stroke="#8b1e24" stroke-width="0.8"/>',
        '<text x="546" y="289" text-anchor="middle" class="svg-s-red">old_state=="speaking" ∧ user_state=="speaking"</text>',
        msg(546, 414, 310, 'publish_data(topic="phone.clear")', 132, color="#8b1e24"),
        msg(414, 286, 328, "Outbound.clear() [_generation++]", 132, color="#8b1e24"),
        msg(286, 54, 348, '{"event":"clear","streamSid":"..."} (relay 透過 → 再生キュー即消去)', 244, color="#8b1e24"),

        # Phase C
        band(366, 86, "フェーズ C: 終話・リソース解放 (Room 削除と待機プール自動回復)"),
        msg(54, 286, 396, "event: stop (または WS 切断) — relay 透過", 174),
        msg(286, 414, 415, "delete_room(call-&lt;CallSid&gt;)", 118),
        msg(286, 164, 431, "WS クローズ (対向もクローズ)", 122, dashed=True),
        '<rect x="130" y="436" width="214" height="15" rx="1.5" fill="#ffffff" stroke="#64748b" stroke-width="0.75"/>',
        '<text x="237" y="446" text-anchor="middle" class="svg-s">idle_bridges == POOL_SIZE (2) 維持確認</text>',
    ]
    return f"""
<svg viewBox="0 0 760 466" width="100%" xmlns="http://www.w3.org/2000/svg" class="tikz">
  {SVG_DEFS}
  {body}
  {"".join(steps)}
</svg>
"""


def fig_colab_lifecycle() -> str:
    """図7: Colab ランタイム 6 状態遷移および Holder／Reaper 二重 TTL 制御."""
    return f"""
<svg viewBox="0 0 760 256" width="100%" xmlns="http://www.w3.org/2000/svg" class="tikz">
  {SVG_DEFS}
  <!-- Top: 6-state FSM -->
  <rect x="8" y="8" width="744" height="128" rx="3" fill="#fcfcfd" stroke="#334155" stroke-width="1.0"/>
  <text x="18" y="24" class="svg-b">状態遷移モデル (colab/ops/lifecycle.py: derive_state(listed, healthy, holder))</text>

  <rect x="24" y="44" width="88" height="34" rx="15" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="68" y="65" text-anchor="middle" class="svg-m">absent</text>

  <rect x="152" y="44" width="96" height="34" rx="15" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="200" y="65" text-anchor="middle" class="svg-m">creating</text>

  <rect x="288" y="44" width="114" height="34" rx="15" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="345" y="65" text-anchor="middle" class="svg-m">provisioning</text>

  <rect x="448" y="44" width="100" height="34" rx="15" fill="#eef2f7" stroke="#1a365d" stroke-width="1.4"/>
  <text x="498" y="65" text-anchor="middle" class="svg-m-navy">serving</text>

  <rect x="598" y="44" width="104" height="34" rx="15" fill="#ffffff" stroke="#1e293b" stroke-width="1.0"/>
  <text x="650" y="65" text-anchor="middle" class="svg-m">stopping</text>

  <!-- Stranded -->
  <rect x="288" y="96" width="114" height="28" rx="12" fill="#fff8f8" stroke="#8b1e24" stroke-width="1.0"/>
  <text x="345" y="114" text-anchor="middle" class="svg-m-red">stranded</text>

  <!-- Transitions -->
  <line x1="112" y1="61" x2="150" y2="61" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <text x="131" y="55" text-anchor="middle" class="svg-s">up</text>

  <line x1="248" y1="61" x2="286" y2="61" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <text x="267" y="55" text-anchor="middle" class="svg-s">VM 出現</text>

  <line x1="402" y1="61" x2="446" y2="61" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <text x="424" y="55" text-anchor="middle" class="svg-s">/healthz OK</text>

  <line x1="548" y1="61" x2="596" y2="61" stroke="#1e293b" stroke-width="1.1" marker-end="url(#arr)"/>
  <text x="572" y="54" text-anchor="middle" class="svg-s">down / TTL</text>

  <path d="M 650 78 L 650 128 L 68 128 L 68 80" fill="none" stroke="#1e293b" stroke-width="1.0" marker-end="url(#arr)"/>
  {_pill(526, 128, 118, 12, "colab sessions から消滅", "svg-s", "#fcfcfd")}

  <!-- Stranded paths -->
  <path d="M 345 78 L 345 94" fill="none" stroke="#8b1e24" stroke-width="0.95" stroke-dasharray="3,2" marker-end="url(#arr-red)"/>
  <text x="353" y="89" class="svg-s-red">holder 異常終了</text>
  <path d="M 288 110 L 82 110 L 82 80" fill="none" stroke="#8b1e24" stroke-width="0.95" stroke-dasharray="3,2" marker-end="url(#arr-red)"/>
  {_pill(186, 110, 126, 12, "up が colab stop 後に再作成", "svg-s-red", "#fcfcfd")}

  <!-- Bottom: Local Holder <-> Colab VM Dual-TTL Architecture -->
  <rect x="8" y="146" width="350" height="102" rx="3" fill="#ffffff" stroke="#334155" stroke-width="1.0"/>
  <text x="18" y="162" class="svg-b">ローカル側: ops.py + holder デーモン</text>
  <text x="18" y="178" class="svg-s">• fcntl.flock(LOCK_EX) で単一 holder 保証、holder.json に PID/phase/deadline</text>
  <text x="18" y="192" class="svg-s">• PR_SET_PDEATHSIG(SIGKILL): holder 死亡時に子 colab exec も確実終了</text>
  <text x="18" y="206" class="svg-s">• 死にかけ VM の ngrok 残留対策: 応答ヘッダー X-Colab-Endpoint を照合</text>
  <text x="18" y="220" class="svg-s">• Watchdog (deadline + 120s) → child.kill() → colab stop</text>
  <text x="18" y="234" class="svg-s">• 秘密値は env ファイルで転送し読込直後に削除 (check-log で漏洩 0 検証)</text>

  <rect x="402" y="146" width="350" height="102" rx="3" fill="#ffffff" stroke="#1a365d" stroke-width="1.1"/>
  <text x="412" y="162" class="svg-b-navy">Colab T4 VM 側: remote_serve.py + 独立 REAPER</text>
  <text x="412" y="178" class="svg-s">• Jupyter カーネル上で colab exec 継続実行 → VM の生存を維持</text>
  <text x="412" y="192" class="svg-s">• [TTL 機構 1] hold() が deadline 到達 → teardown() → runtime.unassign()</text>
  <text x="412" y="206" class="svg-s">• [TTL 機構 2] start_new_session 独立 REAPER が deadline + 15s 後に</text>
  <text x="420" y="219" class="svg-m">POST http://$TBE_RUNTIME_ADDR/unassign を直接実行</text>
  <text x="412" y="234" class="svg-s">• 実績: holder を SIGKILL しても期限 +25 s で VM 自動消滅を確認</text>

  <line x1="358" y1="196" x2="400" y2="196" stroke="#1a365d" stroke-width="1.1" marker-end="url(#arr-navy)" marker-start="url(#arr-navy)"/>
  <text x="379" y="188" text-anchor="middle" class="svg-m-navy">colab</text>
  <text x="379" y="209" text-anchor="middle" class="svg-m-navy">exec</text>
</svg>
"""


def fig_latency_breakdown() -> str:
    """図8: 応答遅延内訳の積み上げ棒グラフ (RTX 3060 ローカル vs AWS 本番 + Colab T4)."""
    stages = [
        ("VAD 無音待ち", 0.649, 1.028, "#334155", True),
        ("STT (gateway)", 0.670, 0.697, "#1a365d", True),
        ("EOU ターン判定", 0.010, 0.262, "#64748b", True),
        ("LLM TTFT", 0.052, 0.058, "#0f766e", True),
        ("第 1 文生成待ち", 0.062, 0.356, "#475569", True),
        ("TTS 合成", 0.124, 0.177, "#94a3b8", False),
        ("先頭無音+下り伝送", 0.367, 0.473, "#cbd5e1", False),
    ]
    x0 = 165
    max_s = 3.5
    bar_w = 512.0
    scale = bar_w / max_s

    def draw_bar(y: int, idx: int, total_label: str) -> str:
        cx = float(x0)
        parts = []
        for name, v3060, vaws, color, dark_bg in stages:
            val = v3060 if idx == 0 else vaws
            w = val * scale
            parts.append(f'<rect x="{cx:.1f}" y="{y}" width="{w:.1f}" height="28" fill="{color}" stroke="#ffffff" stroke-width="0.9"/>')
            if w >= 24:
                cls = "svg-m-inv" if dark_bg else "svg-m"
                parts.append(f'<text x="{cx + w/2:.1f}" y="{y + 17}" text-anchor="middle" class="{cls}">{val:.2f}</text>')
            cx += w
        parts.append(f'<text x="{cx + 7:.1f}" y="{y + 17}" class="svg-b">{total_label}</text>')
        return "\n".join(parts)

    grid = []
    for t in [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5]:
        gx = x0 + t * scale
        grid.append(
            f'<line x1="{gx:.1f}" y1="22" x2="{gx:.1f}" y2="124" stroke="#e2e8f0" stroke-width="0.8"/>'
            f'<text x="{gx:.1f}" y="138" text-anchor="middle" class="svg-m">{t:.1f} s</text>'
        )

    legend = []
    for i, (name, _, _, color, _) in enumerate(stages):
        col = i % 4
        row = i // 4
        lx = 24 + col * 182
        ly = 160 + row * 18
        legend.append(
            f'<rect x="{lx}" y="{ly - 8}" width="10" height="10" fill="{color}" stroke="#334155" stroke-width="0.5"/>'
            f'<text x="{lx + 15}" y="{ly}" class="svg-s">{name}</text>'
        )

    return f"""
<svg viewBox="0 0 760 190" width="100%" xmlns="http://www.w3.org/2000/svg" class="tikz">
  {"".join(grid)}
  <line x1="{x0}" y1="22" x2="{x0}" y2="124" stroke="#1e293b" stroke-width="1.0"/>
  <line x1="{x0}" y1="124" x2="{x0 + bar_w}" y2="124" stroke="#1e293b" stroke-width="1.0"/>

  <text x="156" y="45" text-anchor="end" class="svg-b">ローカル GPU</text>
  <text x="156" y="58" text-anchor="end" class="svg-s">(RTX 3060, 10 通話)</text>
  {draw_bar(33, 0, "中央値 1.941 s")}

  <text x="156" y="93" text-anchor="end" class="svg-b">AWS 本番 + Colab T4</text>
  <text x="156" y="106" text-anchor="end" class="svg-s">(CloudFront+ngrok, 5 通話)</text>
  {draw_bar(81, 1, "中央値 3.121 s")}

  {"".join(legend)}
</svg>
"""
