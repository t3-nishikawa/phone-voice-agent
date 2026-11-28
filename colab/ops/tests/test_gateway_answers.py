import http.server
import socket
import threading

import pytest

import ops


@pytest.fixture
def gateway_of():
    """A local stand-in for the ngrok URL: /healthz answers ok, tagged with the given endpoint."""
    servers = []

    def start(endpoint: str) -> str:
        class Healthz(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200 if self.path == "/healthz" else 404)
                self.send_header(ops.ENDPOINT_HEADER, endpoint)
                self.end_headers()
                self.wfile.write(b'{"status": "ok"}')

            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Healthz)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return f"http://127.0.0.1:{server.server_port}"

    yield start
    for server in servers:
        server.shutdown()


def test_our_vm_answers(gateway_of):
    assert ops.gateway_answers(gateway_of("gpu-t4-s-new"), "gpu-t4-s-new")


def test_a_stopped_vm_still_serving_the_domain_is_not_ours(gateway_of):
    assert not ops.gateway_answers(gateway_of("gpu-t4-s-old"), "gpu-t4-s-new")


def test_nothing_listening_does_not_answer():
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    assert not ops.gateway_answers(f"http://127.0.0.1:{port}", "gpu-t4-s-new")
