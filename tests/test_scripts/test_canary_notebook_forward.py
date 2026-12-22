import json
import socket
import socketserver
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from compose import canary_notebook_forward as forward
from jobs.common.canaries import notebook_ready


@pytest.fixture
def tunnel(monkeypatch):
    class Backend(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            self.server.requests.append(self.path)
            self.send_response(self.server.status)
            self.send_header("Content-Length", str(len(self.server.body)))
            self.end_headers()
            self.wfile.write(self.server.body)

    with tempfile.TemporaryDirectory(prefix="jarvis-canary-", dir="/tmp") as folder:
        path = Path(folder) / "status.sock"
        monkeypatch.setattr(forward, "SOCKET_PATH", str(path))
        backend = socketserver.UnixStreamServer(str(path), Backend)
        backend.status = 200
        backend.body = json.dumps(
            {
                "connections": 0,
                "kernels": 0,
                "started": "2026-12-22T00:00:00Z",
                "last_activity": "2026-12-22T00:00:00Z",
            }
        ).encode()
        backend.requests = []
        relay = HTTPServer(("127.0.0.1", 0), forward.StatusHandler)
        threads = [threading.Thread(target=s.serve_forever, daemon=True) for s in (backend, relay)]
        for thread in threads:
            thread.start()
        try:
            yield relay.server_port, backend, path
        finally:
            for server in (relay, backend):
                server.shutdown()
                server.server_close()
            for thread in threads:
                thread.join(timeout=5)


def test_real_unix_forward_preserves_status_and_cannot_reach_other_notebook_apis(tunnel):
    port, backend, _ = tunnel
    assert notebook_ready(port)
    assert backend.requests == ["/api/status"]
    with pytest.raises(urllib.error.HTTPError) as caught:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/api/kernels", timeout=3)
    assert caught.value.code == 404
    assert backend.requests == ["/api/status"]


@pytest.mark.parametrize("failure", ["missing_forward", "redirect", "oversized", "invalid_schema"])
def test_unavailable_or_invalid_backend_never_establishes_readiness(tunnel, failure):
    port, backend, path = tunnel
    if failure == "missing_forward":
        path.unlink()
        with socket.create_connection(("127.0.0.1", port), timeout=3):
            pass  # Transport stays alive; notebook readiness must still fail.
    elif failure == "redirect":
        backend.status = 302
    elif failure == "oversized":
        backend.body = b"x" * 65537
    else:
        backend.body = b'{"unrelated":"data"}'
    assert not notebook_ready(port)
