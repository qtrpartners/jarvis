"""Actual HTTP transport, bounded app readiness and private diagnostic events."""

from __future__ import annotations

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from ctl.startup import notebook
from tests.test_host.test_startup import authenticated, authorized, invoke, target
from tests.test_host.test_startup import settings_home as settings_home


@pytest.mark.parametrize("client", ["jupyter", "marimo"])
def test_real_http_probe_preserves_request_and_redacts_cookie_diagnostics(
    settings_home, monkeypatch, caplog, client
):
    requests = []
    bearer, cookie, private_body = (
        "private-token-canary",
        "notebook-cookie-private-canary",
        "notebook-body-private-canary",
    )

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            requests.append((self.path, self.headers.get("Authorization")))
            assert self.headers.get("Authorization") == "token " + bearer
            if self.path == "/hub/api/workspaces?startup=1":
                value = authorized(selected)
                value["server"]["url"] = origin + "/user/alice/"
                body, kind = json.dumps(value).encode(), "application/json"
            else:
                assert self.path == "/user/alice/" + ("lab" if client == "jupyter" else "marimo/")
                marker = (
                    '<script id="jupyter-config-data">{}</script>'
                    if client == "jupyter"
                    else '<marimo-version></marimo-version><div id="root"></div>'
                )
                body, kind = (marker + private_body).encode(), "text/html"
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            if kind == "text/html":
                self.send_header("Set-Cookie", "fixture=" + cookie + "; HttpOnly; SameSite=Strict")
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        origin = "http://127.0.0.1:" + str(server.server_address[1])
        selected = target(origin=origin)
        authenticated(settings_home, selected)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        monkeypatch.setattr(notebook, "open_browser", lambda url: pytest.fail("JSON browser"))
        try:
            with caplog.at_level(logging.DEBUG):
                result, value = invoke("start", "--open", client, "--json")
            assert result.exit_code == 0, value
            assert value["result"]["state"] == "client_ready"
            assert value["result"]["url"].startswith(origin + "/hub/user/alice/")
            assert len(requests) == 4  # ensure, authority, actual app, final authority
            assert "receive_response_headers.complete" in caplog.text
            for secret in (bearer, cookie, private_body):
                assert secret not in result.output + caplog.text
        finally:
            server.shutdown()
            thread.join(timeout=5)
