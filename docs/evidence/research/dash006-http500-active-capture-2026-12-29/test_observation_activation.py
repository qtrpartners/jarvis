"""Real local Tornado 500s, activation failures and privacy bounds."""

import json
import tempfile
from pathlib import Path
from unittest import mock

import pytest
from tornado.testing import AsyncHTTPTestCase
from tornado.web import Application, HTTPError, RequestHandler

import exception_observer


@pytest.mark.parametrize("value", [None, False, 1, "true"])
def test_disabled_or_malformed_manifest_cannot_install(tmp_path, value):
    manifest = {} if value is None else {"exception_observer": value}
    with mock.patch.object(exception_observer, "install") as install:
        with pytest.raises(RuntimeError, match="RequiredExceptionObserverDisabled"):
            exception_observer.install_required(manifest, tmp_path / "events.json")
        install.assert_not_called()


class Failure(RequestHandler):
    def write_error(self, status_code, **kwargs):
        self.finish("custom error renderer")

    def get(self):
        raise KeyError("NEVEREXPORT_private_message_or_URL")

    def post(self):
        raise RuntimeError("NEVEREXPORT_private_message_or_URL")


class Denied(RequestHandler):
    def get(self):
        raise HTTPError(503, "NEVEREXPORT")


class TestActualTornadoObservation(AsyncHTTPTestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory(prefix="dash006-observation-control-")
        self.directory = Path(self.work.name)
        self.original = RequestHandler.send_error

        class FakeHub:
            def init_handlers(hub):
                hub.handlers = [(r"/failure", Failure), (r"/denied", Denied)]

        exception_observer.install_required(
            {"exception_observer": True, "diagnostic_canary": True},
            self.directory / "controlled-exceptions.json",
            FakeHub,
        )
        hub = FakeHub()
        hub.init_handlers()
        self.handlers = hub.handlers
        super().setUp()

    def tearDown(self):
        RequestHandler.send_error = self.original
        super().tearDown()
        self.work.cleanup()

    def get_app(self):
        return Application(self.handlers)

    def test_actual_get_and_post_500_rethrow_preserve_response_and_exclude_private_data(
        self,
    ):
        ready = json.loads(
            (self.directory / "exception-observer-ready.json").read_text()
        )
        assert ready["installed"] is True
        assert self.fetch("/failure").code == 500
        assert self.fetch("/failure", method="POST", body="synthetic").code == 500
        assert self.fetch("/denied").code == 503
        text = (self.directory / "controlled-exceptions.json").read_text()
        assert "NEVEREXPORT" not in text and "/failure" not in text
        events = json.loads(text)
        assert [x["type"] for x in events] == ["KeyError", "RuntimeError"]
        assert [x["method"] for x in events] == ["GET", "POST"]
        assert all(x["http_status"] == 500 and x["frames"] for x in events)
        for _ in range(10):
            self.fetch("/failure")
        assert (
            len(json.loads((self.directory / "controlled-exceptions.json").read_text()))
            == 8
        )

    def test_live_canary_uses_hook_before_custom_renderer_and_collector_binds_source_pid(
        self,
    ):
        import hashlib
        import os

        from capture_contract import collect, validate_capture

        assert self.fetch(exception_observer.CANARY_PATH).code == 500
        assert self.fetch(exception_observer.CANARY_PATH).code == 503
        result = collect(self.directory)
        validate_capture(
            result,
            os.getpid(),
            hashlib.sha256(Path(exception_observer.__file__).read_bytes()).hexdigest(),
        )
        assert result["events"][0]["canary"] is True
        assert result["events"][0]["type"] == "CaptureCanaryError"
        assert result["ready"]["hub_dispatch_inherited"] is True
        assert self.handlers[0][0] == exception_observer.CANARY_PATH + "$"

    def test_actual_canary_receipt_cannot_substitute_wrong_source_pid_or_missing_canary(
        self,
    ):
        import copy
        import os

        from capture_contract import collect, validate_capture

        assert self.fetch(exception_observer.CANARY_PATH).code == 500
        actual = collect(self.directory)
        for fault in [
            "pid",
            "source",
            "missing_canary",
            "canary_type",
            "private_frame",
            "extra_message",
            "unbounded_events",
        ]:
            value = copy.deepcopy(actual)
            pid = os.getpid()
            source = value["ready"]["observer_source_sha256"]
            if fault == "pid":
                pid += 1
            elif fault == "source":
                source = "0" * 64
            elif fault == "missing_canary":
                value["events"] = []
            elif fault == "canary_type":
                value["events"][0]["canary"] = False
            elif fault == "private_frame":
                value["events"][0]["frames"][0]["file"] = "/private/NEVEREXPORT.py"
            elif fault == "extra_message":
                value["events"][0]["message"] = "NEVEREXPORT"
            else:
                value["events"] = value["events"] * 9
            with pytest.raises(ValueError):
                validate_capture(value, pid, source)
