"""Human-only readback of an ambiguous submission through real Hub handlers."""

import asyncio
import json

import pytest
from tornado.httpclient import AsyncHTTPClient

from jobs.common.agents import hub
from tests.test_agents.http_fixture import server
from tests.test_agents.test_runs import approve, prepared_run

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def test_http_run_recovery_requires_current_human_scope_and_exact_digest(
    agents, monkeypatch, tmp_path
):
    f = agents
    token, _, receipt, actions, provider, execution, _ = prepared_run(
        f, monkeypatch, tmp_path, lost=True
    )
    approve(actions, receipt)
    assert actions.perform(token, receipt.id).state == "uncertain"
    monkeypatch.setattr(hub, "Actions", lambda _: actions)

    async def journey():
        async with server(f, monkeypatch) as origin:
            client = AsyncHTTPClient()
            root = "/hub/api/projects/test_project/agents/actions/" + receipt.id + "/resolve-run"
            human = {"X-Test-Actor": "alice", "X-Test-Token": "1"}
            body = {"request_sha256": receipt.request_sha256, "execution": execution}

            async def call(headers, path=root, value=body):
                return await client.fetch(
                    origin + path,
                    method="POST",
                    headers=headers,
                    body=json.dumps(value),
                    raise_error=False,
                    follow_redirects=False,
                )

            try:
                assert (await call({"Authorization": "Bearer " + token})).code == 403
                assert (await call({"X-Test-Actor": "alice"})).code == 403
                assert (await call(human | {"X-Test-Scopes": "read:users!user=alice"})).code == 403
                assert (await call(human | {"X-Test-Actor": "bob"})).code == 404
                assert (await call(human, value=body | {"request_sha256": "a" * 64})).code == 409
                assert provider.reads == 0 and provider.writes == 1
                complete = await call(human)
                assert complete.code == 200 and json.loads(complete.body)["state"] == "complete"
                assert complete.headers["Cache-Control"] == "no-store"
                assert provider.reads == 1 and provider.writes == 1
            finally:
                client.close()

    asyncio.run(journey())
