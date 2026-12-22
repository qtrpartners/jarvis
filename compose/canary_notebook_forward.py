"""Expose only Jupyter status from an operator-owned SSH Unix socket.

The process shares the scheduler's network namespace and binds loopback only.
SSH keys remain on the operator machine. A missing forward returns failure;
this adapter never fabricates notebook status or follows redirects.
"""

from __future__ import annotations

import http.client
import os
import socket
from http.server import BaseHTTPRequestHandler, HTTPServer

SOCKET_PATH = "/run/jarvis-canary/notebook.sock"
MAX_BYTES = 65536


class UnixHTTPConnection(http.client.HTTPConnection):
    def connect(self) -> None:
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connection.settimeout(3)
        try:
            connection.connect(SOCKET_PATH)
        except Exception:
            connection.close()
            raise
        self.sock = connection


class StatusHandler(BaseHTTPRequestHandler):
    def setup(self) -> None:
        super().setup()
        self.connection.settimeout(3)

    def log_message(self, *_args) -> None:
        pass  # No notebook responses or request headers in logs.

    def do_GET(self) -> None:
        if self.path != "/api/status":
            self.send_error(404)
            return
        connection = UnixHTTPConnection("localhost", timeout=3)
        try:
            connection.request("GET", "/api/status", headers={"Connection": "close"})
            response = connection.getresponse()
            body = response.read(MAX_BYTES + 1)
            if response.status != 200 or len(body) > MAX_BYTES:
                raise ValueError("unavailable or oversized notebook status")
        except Exception:
            self.send_error(502, "Notebook status unavailable")
            return
        finally:
            connection.close()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    port = int(os.environ["RP_CANARY_NOTEBOOK_TUNNEL_PORT"])
    if not 1024 <= port <= 65535:
        raise SystemExit("Canary status port must be unprivileged")
    HTTPServer(("127.0.0.1", port), StatusHandler).serve_forever()
