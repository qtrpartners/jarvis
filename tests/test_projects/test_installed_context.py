"""Checkout-independent wheel uses a private saved login against a local fixture."""

import json
import os
import subprocess
import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from ctl.startup import context
from tests.test_host.test_startup import (
    authorized,
    configured,
    target,
)
from tests.test_host.test_startup import (
    settings_home as settings_home,
)
from tests.test_projects.test_context import page

WHEEL = os.environ.get("JARVIS_TEST_PROJECT_CLIENT_WHEEL")
pytestmark = pytest.mark.skipif(not WHEEL, reason="explicit built wheel required")


def test_wheel_context_discovery_from_an_empty_directory(settings_home, tmp_path):
    assert WHEEL
    selected = None
    calls = []
    token = "owned-installed-client-test-token"

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            assert self.headers["Authorization"] == "token " + token
            calls.append(self.path)
            value = (
                authorized(selected, ready=False)
                if self.path.startswith("/hub/api/workspaces?")
                else page(selected)
            )
            body = json.dumps(value).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    selected = target(origin="http://127.0.0.1:" + str(server.server_port))
    configured(settings_home, selected)
    context.atomic_write(settings_home / "credentials" / selected.credential_key, token.encode())
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    wheel_root = tmp_path / "wheel"
    with zipfile.ZipFile(Path(WHEEL).resolve()) as archive:
        archive.extractall(wheel_root)
    empty = tmp_path / "empty"
    empty.mkdir()
    script = """
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import ctl
assert Path(ctl.__file__).resolve().is_relative_to(Path(sys.argv[1]).resolve())
from ctl.projects import app
from typer.testing import CliRunner
result = CliRunner().invoke(app, ["--installed", "search", "alpha", "prices", "--kind", "dataset"])
assert result.exit_code == 0, type(result.exception).__name__
print(result.stdout, end="")
"""
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-c", script, str(wheel_root)],
            cwd=empty,
            capture_output=True,
            text=True,
            timeout=30,
            env=dict(os.environ) | {"JARVIS_HOME": str(settings_home)},
        )
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["project"]["id"] == "alpha"
        assert token not in result.stdout + result.stderr
        assert calls == [
            "/hub/api/workspaces?startup=1",
            "/hub/api/projects/alpha?q=prices&limit=50&kind=dataset",
        ]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
