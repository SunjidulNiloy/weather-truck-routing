"""The shared HTTP helper fails fast instead of waiting out a rate limit."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from routing.services.http import UpstreamError, get_json


class _RateLimited(BaseHTTPRequestHandler):
    calls = 0

    def do_GET(self):  # noqa: N802 (http.server API)
        type(self).calls += 1
        body = json.dumps({"error": True, "reason": "Minutely API request limit exceeded."}).encode()
        self.send_response(429)
        self.send_header("Retry-After", "3600")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def server():
    srv = HTTPServer(("127.0.0.1", 0), _RateLimited)
    _RateLimited.calls = 0
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/"
    srv.shutdown()


def test_rate_limit_fails_fast_with_the_service_reason(server, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    started = time.monotonic()
    with pytest.raises(UpstreamError) as err:
        get_json("Open-Meteo", server)
    assert time.monotonic() - started < 5
    assert "Minutely API request limit exceeded" in err.value.message
    assert _RateLimited.calls == 1
