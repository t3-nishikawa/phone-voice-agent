import http.server
import json
import socket
import threading

import pytest

import ops


@pytest.fixture
def relay_answering():
    """A local stand-in for the CloudFront URL: /healthz answers with the given status and body."""
    servers = []

    def start(status: int, body: bytes) -> str:
        class Healthz(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(status if self.path == "/healthz" else 404)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Healthz)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return f"http://127.0.0.1:{server.server_port}"

    yield start
    for server in servers:
        server.shutdown()


def test_bridges_count_while_the_relay_reports_them(relay_answering):
    assert ops.bridges_up(relay_answering(200, b'{"status": "ok", "idle_bridges": 2}'))
    assert not ops.bridges_up(relay_answering(200, b'{"status": "ok", "idle_bridges": 0}'))


def test_up_fails_fast_when_aws_is_stopped(relay_answering, monkeypatch, capsys):
    # With the relay stopped, CloudFront serves the S3 origin, which answers 403.
    relay = relay_answering(403, b"<Error><Code>AccessDenied</Code></Error>")
    monkeypatch.setattr(ops, "COLAB", "/nonexistent/colab")  # up must not get as far as Colab
    assert ops.up(relay, ttl_s=60) == 1
    assert "infra/ops/stack.sh up" in capsys.readouterr().err


def test_nothing_listening_is_no_relay():
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    assert not ops.relay_answers(f"http://127.0.0.1:{port}")


def test_relay_url_is_the_terraform_output(tmp_path, monkeypatch):
    state = tmp_path / "terraform.tfstate"
    state.write_text(json.dumps({"outputs": {"public_url": {"value": "https://d111.cloudfront.net", "type": "string"}}}))
    monkeypatch.setattr(ops, "TFSTATE", state)
    assert ops.relay_url() == "https://d111.cloudfront.net"
    monkeypatch.setattr(ops, "TFSTATE", tmp_path / "missing.tfstate")
    with pytest.raises(SystemExit, match="public_url"):
        ops.relay_url()
