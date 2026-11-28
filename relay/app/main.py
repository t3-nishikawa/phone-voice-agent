import contextlib
import hmac
import json
import logging
from urllib.parse import parse_qsl, urlsplit, urlunsplit
from xml.sax.saxutils import quoteattr

from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect
from starlette.types import ASGIApp, Receive, Scope, Send

from . import twilio_signature
from .config import Settings
from .pool import BridgePool, IdleBridge

log = logging.getLogger("relay")

ORIGIN_SECRET_HEADER = "x-origin-secret"
MAX_MESSAGES_BEFORE_START = 8
_DISCONNECTED = (WebSocketDisconnect, RuntimeError, OSError)


class OriginSecretMiddleware:
    """Rejects requests that did not come through CloudFront, which adds the secret header."""

    def __init__(self, app: ASGIApp, secret: str) -> None:
        self.app = app
        self.secret = secret.encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket") or scope["path"] == "/healthz":
            await self.app(scope, receive, send)
            return
        presented = dict(scope["headers"]).get(ORIGIN_SECRET_HEADER.encode(), b"")
        if hmac.compare_digest(presented, self.secret):
            await self.app(scope, receive, send)
        elif scope["type"] == "http":
            await send({"type": "http.response.start", "status": 403, "headers": []})
            await send({"type": "http.response.body", "body": b""})
        else:
            await receive()
            await send({"type": "websocket.close", "code": 1008})


def _with_scheme(base: str, scheme: str, path: str, query: str) -> str:
    parts = urlsplit(base)
    return urlunsplit((scheme, parts.netloc, parts.path.rstrip("/") + path, query, ""))


def _public_url(settings: Settings, request_url: str, websocket: bool) -> str:
    request = urlsplit(request_url)
    base = settings.public_url or f"{request.scheme}://{request.netloc}"
    secure = urlsplit(base).scheme in ("https", "wss")
    scheme = ("wss" if secure else "ws") if websocket else ("https" if secure else "http")
    return _with_scheme(base, scheme, request.path, request.query)


def _event_name(text: str) -> str | None:
    with contextlib.suppress(ValueError, AttributeError):
        return json.loads(text).get("event")
    return None


async def _close_quietly(ws: WebSocket) -> None:
    with contextlib.suppress(Exception):
        await ws.close()


def create_app(settings: Settings) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    pool = BridgePool()

    def twilio_signed(url: str, params: list[tuple[str, str]], signature: str | None) -> bool:
        if settings.twilio_auth_token is None:
            return True
        return signature is not None and twilio_signature.is_valid(
            settings.twilio_auth_token, url, params, signature
        )

    @app.get("/healthz")
    async def healthz() -> dict[str, object]:
        return {"status": "ok", "idle_bridges": len(pool)}

    @app.post("/twiml")
    async def twiml(request: Request) -> Response:
        params = parse_qsl((await request.body()).decode(), keep_blank_values=True)
        url = _public_url(settings, str(request.url), websocket=False)
        if not twilio_signed(url, params, request.headers.get("x-twilio-signature")):
            return Response(status_code=403)
        stream_url = _public_url(
            settings, str(request.url.replace(path="/twilio", query="")), websocket=True
        )
        body = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            f"<Response><Connect><Stream url={quoteattr(stream_url)} /></Connect></Response>"
        )
        return Response(content=body, media_type="application/xml")

    @app.websocket("/twilio")
    async def twilio_stream(ws: WebSocket) -> None:
        url = _public_url(settings, str(ws.url), websocket=True)
        if not twilio_signed(url, [], ws.headers.get("x-twilio-signature")):
            await ws.close(code=1008)
            return
        await ws.accept()
        pending: list[str] = []
        try:
            async for text in ws.iter_text():
                pending.append(text)
                if _event_name(text) == "start":
                    break
                if len(pending) >= MAX_MESSAGES_BEFORE_START:
                    log.warning("no start event within %d messages", MAX_MESSAGES_BEFORE_START)
                    await _close_quietly(ws)
                    return
            else:
                return
        except _DISCONNECTED:
            return

        bridge = await pool.acquire(settings.acquire_timeout_s)
        if bridge is None:
            log.warning("no idle bridge within %.1fs; ending call", settings.acquire_timeout_s)
            await _close_quietly(ws)
            return

        bridge.peer.set_result(ws)
        log.info("call paired with a bridge (%d idle left)", len(pool))
        try:
            for text in pending:
                await bridge.ws.send_text(text)
            async for text in ws.iter_text():
                await bridge.ws.send_text(text)
        except _DISCONNECTED:
            pass
        finally:
            await _close_quietly(bridge.ws)
            await _close_quietly(ws)

    @app.websocket("/bridge")
    async def bridge_stream(ws: WebSocket) -> None:
        presented = ws.headers.get("authorization", "")
        if not hmac.compare_digest(presented.encode(), f"Bearer {settings.bridge_token}".encode()):
            await ws.close(code=1008)
            return
        await ws.accept()
        bridge = IdleBridge(ws)
        pool.add(bridge)
        try:
            async for text in ws.iter_text():
                if not bridge.peer.done():
                    log.warning("bridge sent a message before being assigned a call")
                    break
                await bridge.peer.result().send_text(text)
        except _DISCONNECTED:
            pass
        finally:
            pool.discard(bridge)
            if bridge.peer.done():
                await _close_quietly(bridge.peer.result())
            await _close_quietly(ws)

    if settings.origin_secret is not None:
        app.add_middleware(OriginSecretMiddleware, secret=settings.origin_secret)
    return app


def create_app_from_env() -> FastAPI:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    return create_app(Settings.from_env())
