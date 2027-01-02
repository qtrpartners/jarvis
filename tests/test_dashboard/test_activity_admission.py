"""Retry only proven rejected admission; never repeat an uncertain native effect."""

import asyncio
import json
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from tornado import web
from tornado.httpclient import HTTPClientError, HTTPResponse
from tornado.httputil import HTTPHeaders
from tornado.testing import AsyncHTTPTestCase, gen_test

from jobs.common.dashboard import hub, server
from jobs.common.workspaces import execution


@pytest.fixture
def activity(monkeypatch):
    body = {"binding": {"app": "demo", "viewer": "alice"}, "account": "app_alice"}
    claims = {"session_id": "a" * 32}
    clock = [0.0]
    monkeypatch.setenv("JUPYTERHUB_API_URL", "http://owned-hub.test/hub/api")
    monkeypatch.setenv("JUPYTERHUB_API_TOKEN", "synthetic-private-backend-token")
    monkeypatch.setattr(server, "time", SimpleNamespace(monotonic=lambda: clock[0]))

    async def sleep(seconds):
        clock[0] += seconds

    monkeypatch.setattr(server, "asyncio", SimpleNamespace(sleep=sleep))
    return body, claims, clock


@pytest.mark.parametrize(
    "responses,success",
    [
        ([(503, "rejected")] * 4 + [(200, None)], True),
        ([(503, "rejected"), (403, None)], False),
        ([(503, None)], False),
        ([(503, "unknown")], False),
        ([(599, "rejected")], False),
        ([(403, "rejected")], False),
        ([(503, "rejected")] * 6, False),
        ([(0, None)], False),
    ],
)
def test_widget_admission_retries_only_explicit_pre_effect_rejection(
    activity, monkeypatch, responses, success
):
    body, claims, _ = activity
    calls = []

    class Client:
        async def fetch(self, request):
            calls.append(request)
            code, marker = responses[len(calls) - 1]
            if code == 0:
                raise OSError("synthetic lost transport response")
            headers = HTTPHeaders()
            if marker:
                headers["X-Jarvis-Registry-Admission"] = marker
            response = HTTPResponse(
                request,
                code,
                headers=headers,
                buffer=BytesIO(json.dumps(body["binding"] | {"account": body["account"]}).encode()),
            )
            if code != 200:
                raise HTTPClientError(code, response=response)
            return response

    monkeypatch.setattr(server, "AsyncHTTPClient", Client)
    if success:
        asyncio.run(server.record_activity(body, claims))
    else:
        with pytest.raises((HTTPClientError, OSError)):
            asyncio.run(server.record_activity(body, claims))
    assert len(calls) == len(responses)
    assert all(request.method == "POST" for request in calls)
    assert all(request.body == b'{"event":"widget"}' for request in calls)
    assert all(not request.follow_redirects for request in calls)
    assert all(0 < request.request_timeout <= 5 for request in calls)
    assert [request.request_timeout for request in calls] == sorted(
        [request.request_timeout for request in calls], reverse=True
    )


def test_widget_rejected_admission_retains_original_deadline(activity, monkeypatch):
    body, claims, clock = activity
    calls = []

    class Client:
        async def fetch(self, request):
            calls.append(request.request_timeout)
            clock[0] += 3
            response = HTTPResponse(
                request, 503, headers=HTTPHeaders({"X-Jarvis-Registry-Admission": "rejected"})
            )
            raise HTTPClientError(503, response=response)

    monkeypatch.setattr(server, "AsyncHTTPClient", Client)
    with pytest.raises(HTTPClientError):
        asyncio.run(server.record_activity(body, claims))
    assert calls == [5, pytest.approx(1.9)]


def test_widget_activity_success_requires_exact_native_binding(activity, monkeypatch):
    body, claims, _ = activity
    calls = []

    class Client:
        async def fetch(self, request):
            calls.append(request)
            return SimpleNamespace(body=b'{"viewer":"someone_else"}')

    monkeypatch.setattr(server, "AsyncHTTPClient", Client)
    with pytest.raises(ValueError):
        asyncio.run(server.record_activity(body, claims))
    assert len(calls) == 1


@pytest.mark.parametrize("outcome", ["not-admitted", "uncertain", "denied", "revoked", "ok"])
def test_native_widget_marker_cannot_describe_an_admitted_or_uncertain_operation(
    monkeypatch, outcome
):
    class Backend:
        name = "app_alice"

    monkeypatch.setattr(hub, "User", Backend)
    permitted = [True]
    monkeypatch.setattr(hub, "has_scope", lambda *args, **kwargs: permitted[0])
    headers, outputs, calls, statuses = {}, [], [], []
    handler = SimpleNamespace(
        current_user=Backend(),
        parsed_scopes={},
        db=None,
        request=SimpleNamespace(body=b'{"event":"widget"}'),
        get_query_argument=lambda *_: "a" * 32,
        get_json_body=lambda: {"event": "widget"},
        set_status=statuses.append,
        set_header=lambda key, value: headers.__setitem__(key, value),
        finish=outputs.append,
    )

    async def run(function, *args):
        assert function is hub.backend_event
        calls.append(args)
        if outcome == "not-admitted":
            raise execution.NotAdmitted()
        if outcome == "uncertain":
            raise web.HTTPError(503)
        if outcome == "denied":
            raise web.HTTPError(403)
        if outcome == "revoked":
            permitted[0] = False
        return {"account": "app_alice"}

    monkeypatch.setattr(hub, "run", run)
    if outcome in {"ok", "not-admitted"}:
        asyncio.run(hub.AuthorizationHandler.post.__wrapped__(handler, "demo"))
        if outcome == "ok":
            assert outputs == [{"account": "app_alice"}]
            assert statuses == []
        else:
            assert outputs == [{"status": 503, "message": "Registry operation not admitted"}]
            assert statuses == [503]
    else:
        with pytest.raises(web.HTTPError) as error:
            asyncio.run(hub.AuthorizationHandler.post.__wrapped__(handler, "demo"))
        assert error.value.status_code == (503 if outcome == "uncertain" else 403)
        assert outputs == []
    assert len(calls) == 1
    assert (headers.get("X-Jarvis-Registry-Admission") == "rejected") == (outcome == "not-admitted")


class TestNativeAdmissionHTTP(AsyncHTTPTestCase):
    def get_app(self):
        class Handler(web.RequestHandler):
            async def post(self):
                self.current_user = SimpleNamespace(name="app_alice")
                self.parsed_scopes, self.db = {}, None
                self.get_json_body = lambda: json.loads(self.request.body)
                await hub.AuthorizationHandler.post.__wrapped__(self, "demo")

        return web.Application([(r"/authorize", Handler)])

    @gen_test
    async def test_only_rejected_admission_marker_survives_real_http_error_handling(self):
        for rejected in (True, False):

            async def native(*args, rejected=rejected):
                if rejected:
                    raise execution.NotAdmitted()
                raise web.HTTPError(503)

            with (
                patch.object(hub, "User", SimpleNamespace),
                patch.object(hub, "has_scope", return_value=True),
                patch.object(hub, "run", native),
            ):
                response = await self.http_client.fetch(
                    self.get_url("/authorize?session=" + "a" * 32),
                    method="POST",
                    body=b'{"event":"widget"}',
                    raise_error=False,
                )
            assert response.code == 503
            assert (response.headers.get("X-Jarvis-Registry-Admission") == "rejected") == rejected
            if rejected:
                assert response.headers["Cache-Control"] == "no-store"
