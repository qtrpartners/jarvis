"""Local matched Marimo frontend routing; not deployed Hub qualification."""

import os
import secrets
import socket
import subprocess
import sys
import time
from urllib.parse import urlsplit

import httpx
import pytest

from tests.test_dashboard.test_run_mode import APP

pytestmark = pytest.mark.skipif(
    os.environ.get("JARVIS_TEST_PROJECT_DASHBOARD_BROWSER") != "1",
    reason="explicit local runtime/browser test required",
)


def test_actual_run_mode_assets_widget_api_and_socket_stay_on_exact_session(tmp_path):
    from playwright.sync_api import sync_playwright

    source = tmp_path / "app.py"
    source.write_text(APP)
    token = secrets.token_urlsafe(32)
    password = tmp_path / "token"
    password.write_text(token)
    password.chmod(0o600)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    origin = "http://127.0.0.1:" + str(port)
    prefix = "/user/synthetic/dashboard/sessions/" + "a" * 32
    output = tmp_path / "runtime.log"
    with output.open("wb") as log:
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "marimo",
                "-q",
                "run",
                str(source),
                "--headless",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--token",
                "--token-password-file",
                str(password),
                "--no-sandbox",
                "--base-url",
                prefix,
                "--session-ttl",
                "30",
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            with httpx.Client(trust_env=False, timeout=1, follow_redirects=False) as client:
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    assert process.poll() is None, "local run-mode backend exited"
                    try:
                        if client.get(origin + prefix + "/").status_code in {200, 302, 303, 307}:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(0.1)
                else:
                    raise AssertionError("local run-mode readiness exceeded 30 seconds")
                assert (
                    client.get(origin + prefix.replace("a" * 32, "b" * 32) + "/").status_code == 404
                )
            with sync_playwright() as runtime:
                browser = runtime.chromium.launch(args=["--no-proxy-server"])
                try:
                    page = browser.new_page()
                    paths, sockets, frames = [], [], []
                    page.on("request", lambda request: paths.append(urlsplit(request.url).path))

                    def connected(connection):
                        sockets.append(urlsplit(connection.url).path)
                        connection.on("framereceived", lambda _: frames.append(True))

                    page.on("websocket", connected)
                    url = origin + prefix + "/"
                    page.goto(url)
                    page.locator('input[type="password"]').fill(token)
                    page.locator('button[type="submit"]').click()
                    page.wait_for_url(url)
                    page.get_by_role("slider").wait_for(timeout=30000)
                    page.get_by_text("Result: 4", exact=False).wait_for()
                    page.get_by_role("slider").focus()
                    page.keyboard.press("ArrowRight")
                    page.get_by_text("Result: 9", exact=False).wait_for()
                    assert frames and sockets == [prefix + "/ws"]
                    assert any("/assets/" in path for path in paths)
                    assert prefix + "/api/kernel/set_ui_element_value" in paths
                    assert all(path.startswith(prefix + "/") for path in paths)
                    assert page.locator(".cm-content").count() == 0
                finally:
                    browser.close()
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
            assert token not in output.read_text()
