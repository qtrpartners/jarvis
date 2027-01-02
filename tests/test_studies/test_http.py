import asyncio
import json
import logging
import uuid
from html.parser import HTMLParser
from http.cookies import SimpleCookie
from urllib.parse import urlencode

import pytest
from tornado import httpclient

from jobs.common.studies.models import Body, Save
from tests.test_studies.http_fixture import server

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


class Form(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = {}
        self.action = None

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag == "form" and data.get("method") == "post":
            self.action = data["action"]
        if tag == "input" and data.get("type") == "hidden":
            self.values[data["name"]] = data.get("value", "")


def test_actual_hub_api_scope_idempotency_exact_history_and_private_errors(
    studies, monkeypatch, caplog
):
    f = studies
    caplog.set_level(logging.DEBUG)

    async def journey():
        async with server(f, monkeypatch) as origin:
            client = httpclient.AsyncHTTPClient(force_instance=True)

            async def call(path, actor="alice", data=None, scopes=None, raw=None):
                headers = {"X-Test-Actor": actor, "X-Test-Token": "1"} if actor else {}
                if scopes:
                    headers["X-Test-Scopes"] = scopes
                if data is not None or raw is not None:
                    headers["Content-Type"] = "application/json"
                return await client.fetch(
                    origin + path,
                    method="POST" if data is not None or raw is not None else "GET",
                    body=raw if raw is not None else json.dumps(data) if data is not None else None,
                    headers=headers,
                    raise_error=False,
                    follow_redirects=False,
                )

            try:
                base = "/hub/api/projects/test_project/records"
                identifier = uuid.uuid4().hex
                request = Save(
                    operation=uuid.uuid4().hex,
                    expected_revision=0,
                    policy=f["study_policy"].id,
                    template=f["pin"],
                    content=Body(
                        title="Synthetic API record", findings="<script>not_executed()</script>"
                    ),
                ).model_dump(mode="json")
                assert (await call(base + "/" + identifier, data=request, actor=None)).code == 403
                assert (
                    await call(
                        base + "/" + identifier, data=request, scopes="read:users!user=alice"
                    )
                ).code == 403
                first = await call(base + "/" + identifier, data=request)
                assert first.code == 200
                receipt = json.loads(first.body)
                assert receipt["revision"] == 1 and receipt["replayed"] is False
                assert (
                    json.loads((await call(base + "/" + identifier, data=request)).body)["replayed"]
                    is True
                )
                exact = base + "/" + identifier + "/revisions/1?version=" + receipt["sha256"]
                value = await call(exact)
                assert (
                    value.code == 200
                    and json.loads(value.body)["revision"]["content"] == request["content"]
                )
                assert value.headers["Cache-Control"] == "no-store"
                assert value.headers["X-Content-Type-Options"] == "nosniff"
                assert (await call(exact, actor="bob")).code == 404
                assert json.loads((await call(base, actor="bob")).body)["records"] == []
                assert (await call(base + "/" + identifier + "/revisions/1")).code == 400
                assert (
                    await call(base + "/" + identifier, raw=b'{"malformed_body_canary":')
                ).code == 400
                assert (await call(base + "/" + identifier, raw=b"x" * 128001)).code == 413
                assert (await call(base + "?q=private_query_canary")).code == 200
                f["owner"].execute(
                    "UPDATE team_project SET body=jsonb_set(body,'{enabled}','false')"
                )
                f["owner"].commit()
                assert (await call(exact)).code == 404
            finally:
                client.close()

    asyncio.run(journey())
    assert "malformed_body_canary" not in caplog.text and "private_query_canary" not in caplog.text


def test_unexpected_handler_failure_redacts_query_from_error_and_access_logs(
    studies, monkeypatch, caplog
):
    def unavailable(*args):
        raise RuntimeError("synthetic handler failure")

    monkeypatch.setattr(studies["service"], "list", unavailable)

    async def journey():
        async with server(studies, monkeypatch) as origin:
            client = httpclient.AsyncHTTPClient(force_instance=True)
            try:
                response = await client.fetch(
                    origin + "/hub/api/projects/test_project/records?q=error_query_canary",
                    headers={"X-Test-Actor": "alice", "X-Test-Token": "1"},
                    raise_error=False,
                )
                assert response.code == 500
            finally:
                client.close()

    asyncio.run(journey())
    assert "error_query_canary" not in caplog.text
    assert "synthetic handler failure" in caplog.text


def test_browser_form_real_xsrf_and_inert_exact_revision(studies, monkeypatch):
    f = studies

    async def journey():
        async with server(f, monkeypatch) as origin:
            client = httpclient.AsyncHTTPClient(force_instance=True)
            headers = {"X-Test-Actor": "alice"}
            try:
                response = await client.fetch(
                    origin + "/hub/projects/test_project/records/new", headers=headers
                )
                parser = Form()
                parser.feed(response.body.decode())
                assert parser.action and "_xsrf" in parser.values
                jar = SimpleCookie()
                for cookie in response.headers.get_list("Set-Cookie"):
                    jar.load(cookie)
                cookie = "; ".join(key + "=" + value.value for key, value in jar.items())
                values = parser.values | {
                    "title": "Synthetic browser record",
                    "question": "<script>private_markup_canary()</script>",
                    "hypothesis": "",
                    "protocol": "",
                    "findings": "",
                    "decisions": "",
                    "status": "",
                    "evidence": "",
                }
                bad = await client.fetch(
                    origin + parser.action,
                    method="POST",
                    body=urlencode({k: v for k, v in values.items() if k != "_xsrf"}),
                    headers=headers | {"Cookie": cookie},
                    raise_error=False,
                    follow_redirects=False,
                )
                assert bad.code == 403
                saved = await client.fetch(
                    origin + parser.action,
                    method="POST",
                    body=urlencode(values),
                    headers=headers | {"Cookie": cookie},
                    raise_error=False,
                    follow_redirects=False,
                )
                assert saved.code == 303
                rendered = await client.fetch(
                    origin + saved.headers["Location"], headers=headers | {"Cookie": cookie}
                )
                assert b"&lt;script&gt;private_markup_canary()" in rendered.body
                assert b"<script>" not in rendered.body
                assert "form-action 'self'" in rendered.headers["Content-Security-Policy"]
                assert rendered.headers["Cache-Control"] == "no-store"
                assert f["owner"].execute("SELECT count(*) FROM study_revision").fetchone()[0] == 1
            finally:
                client.close()

    asyncio.run(journey())
