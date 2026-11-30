import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from telemetry_api.healthcheck import probe


def serve(status: int):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(status)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.mark.parametrize(("status", "expected"), [(200, 0), (503, 1), (500, 1)])
def test_probe_exit_code_follows_http_status(status, expected):
    server = serve(status)
    try:
        assert probe(f"http://127.0.0.1:{server.server_port}/health/ready") == expected
    finally:
        server.shutdown()
        server.server_close()


def test_probe_fails_when_nothing_listens():
    server = serve(200)
    port = server.server_port
    server.shutdown()
    server.server_close()
    assert probe(f"http://127.0.0.1:{port}/health/ready", timeout=0.5) == 1
