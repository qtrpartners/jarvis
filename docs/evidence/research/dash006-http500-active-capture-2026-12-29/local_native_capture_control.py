"""Actual Chrome→local Tornado500→bounded collector; no GCP/TLS claim."""

import asyncio
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from playwright.async_api import async_playwright
from tornado.httpclient import AsyncHTTPClient, HTTPClientError
from tornado.httpserver import HTTPServer
from tornado.netutil import bind_sockets
from tornado.web import Application, RequestHandler

import exception_observer
from capture_contract import collect, validate_capture
from diagnostic_browser import Capture
from mac_clients import CHROME


async def run(work, result):
    original = RequestHandler.send_error

    class Failure(RequestHandler):
        def get(self):
            raise KeyError("NEVEREXPORT_local_fixture_private_message")

        def write_error(self, status_code, **kwargs):
            self.finish("Controlled failure")

    class FakeHub:
        def init_handlers(self):
            self.handlers = [(r"/hub/dashboards/demo", Failure)]

    server = None
    browser = None
    try:
        exception_observer.install_required(
            {"exception_observer": True, "diagnostic_canary": True},
            work / "controlled-exceptions.json",
            FakeHub,
        )
        hub = FakeHub()
        hub.init_handlers()
        sockets = bind_sockets(0, address="127.0.0.1")
        port = sockets[0].getsockname()[1]
        server = HTTPServer(Application(hub.handlers))
        server.add_sockets(sockets)
        origin = "http://127.0.0.1:" + str(port)
        http = AsyncHTTPClient(force_instance=True)
        try:
            try:
                await http.fetch(origin + exception_observer.CANARY_PATH)
                raise AssertionError("ExpectedSynthetic500")
            except HTTPClientError as error:
                assert error.code == 500
        finally:
            http.close()
        value = collect(work)
        digest = hashlib.sha256(
            Path(exception_observer.__file__).read_bytes()
        ).hexdigest()
        validate_capture(value, os.getpid(), digest)
        result["live_synthetic_canary_verified_before_Chrome"] = True
        home = work / "home"
        home.mkdir(mode=0o700)
        async with async_playwright() as runtime:
            browser = await runtime.chromium.launch_persistent_context(
                str(work / "profile"),
                executable_path=str(CHROME),
                headless=True,
                chromium_sandbox=True,
                ignore_https_errors=False,
                env={**os.environ, "HOME": str(home)},
            )
            try:
                report = {"stage": "initial_viewers"}
                capture = Capture(
                    {
                        "base_url": origin,
                        "origins": {
                            "alice": "http://alice.invalid",
                            "bob": "http://bob.invalid",
                        },
                    },
                    report,
                )
                page = await browser.new_page()
                page.on("response", lambda reply: capture.response(reply, "bob"))
                response = await page.goto(
                    origin + "/hub/dashboards/demo", timeout=10000
                )
                assert response.status == 500 and capture.failure.is_set()
                value = collect(work)
                validate_capture(value, os.getpid(), digest)
                real = [row for row in value["events"] if not row["canary"]]
                assert (
                    len(real) == 1
                    and real[0]["type"] == "KeyError"
                    and real[0]["method"] == "GET"
                )
                assert (
                    real[0]["handler"] == "Failure"
                    and real[0]["route"] == "managed"
                    and real[0]["frames"]
                )
                assert (
                    report["first_HTTP500"]["actor"] == "bob"
                    and report["first_HTTP500"]["navigation"] is True
                )
                assert "NEVEREXPORT" not in json.dumps(
                    {"server": value, "browser": report}
                )
                result.update(
                    passed=True,
                    browser_version=browser.browser.version,
                    custom_error_renderer_observed=True,
                    initial_navigation_HTTP500_route_method_actor_captured=True,
                    source_PID_and_canary_verified=True,
                    server_exception_class_and_frames_captured=True,
                    capture_collected_before_cleanup=True,
                    private_exception_message_excluded=True,
                    observer_source_sha256=digest,
                )
            finally:
                await browser.close()
                result["browser_closed"] = True
    finally:
        if server is not None:
            server.stop()
            await server.close_all_connections()
            result["listener_stopped"] = True
        RequestHandler.send_error = original


def main():
    os.umask(0o077)
    result = {
        "passed": False,
        "scope": "actual native Chrome local HTTP capture integration only; no GCP or TLS qualification",
        "provider_starts": 0,
        "global_trust_DNS_proxy_changed": False,
    }
    work = Path(tempfile.mkdtemp(prefix="dash006-native-capture-", dir="/private/tmp"))
    try:
        asyncio.run(run(work, result))
    finally:
        shutil.rmtree(work)
        result["task_HOME_profile_capture_removed"] = not work.exists()
        Path(__file__).with_name("local-native-capture-result.json").write_text(
            json.dumps(result, indent=2) + "\n"
        )


if __name__ == "__main__":
    main()
