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
        self.original = RequestHandler.write_error
        super().setUp()
        exception_observer.install_required(
            {"exception_observer": True}, self.directory / "events.json"
        )

    def tearDown(self):
        RequestHandler.write_error = self.original
        super().tearDown()
        self.work.cleanup()

    def get_app(self):
        return Application([(r"/failure", Failure), (r"/denied", Denied)])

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
        text = (self.directory / "events.json").read_text()
        assert "NEVEREXPORT" not in text and "/failure" not in text
        events = json.loads(text)
        assert [x["type"] for x in events] == ["KeyError", "RuntimeError"]
        assert [x["method"] for x in events] == ["GET", "POST"]
        assert all(x["http_status"] == 500 and x["frames"] for x in events)
        for _ in range(10):
            self.fetch("/failure")
        assert len(json.loads((self.directory / "events.json").read_text())) == 8
