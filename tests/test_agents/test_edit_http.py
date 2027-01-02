"""Native exact human approval and agent write separation through real HTTP."""

import asyncio
import json
import logging

import pytest
from tornado import httpclient

from jobs.common.agents import hub
from tests.test_agents.http_fixture import server
from tests.test_agents.test_actions import prepared

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def test_only_current_human_can_approve_exact_retained_edit(agents, monkeypatch, caplog):
    f = agents
    token, request, receipt, effect, actions = prepared(f)
    monkeypatch.setattr(hub, "Actions", lambda _: actions)
    caplog.set_level(logging.DEBUG)

    async def journey():
        async with server(f, monkeypatch) as origin:
            client = httpclient.AsyncHTTPClient(force_instance=True)
            human = {"X-Test-Actor": "alice", "X-Test-Token": "1"}
            bearer = {"Authorization": "Bearer " + token}
            root = "/hub/api/projects/test_project/agents/actions/" + receipt.id

            async def call(path, headers=human, data=None):
                return await client.fetch(
                    origin + path,
                    method="POST" if data is not None else "GET",
                    headers=headers,
                    body=json.dumps(data) if data is not None else None,
                    raise_error=False,
                    follow_redirects=False,
                )

            try:
                assert (
                    await call("/hub/api/agent/v1/propose", bearer, request.model_dump(mode="json"))
                ).code == 200
                assert (
                    await call("/hub/api/agent/v1/perform", bearer, {"id": receipt.id})
                ).code == 403
                approval = {"request_sha256": receipt.request_sha256}
                assert (await call(root + "/approve", bearer, approval)).code == 403
                assert (
                    await call(root + "/approve", {"X-Test-Actor": "alice"}, approval)
                ).code == 403
                assert (
                    await call(
                        root + "/approve",
                        human | {"X-Test-Scopes": "read:users!user=alice"},
                        approval,
                    )
                ).code == 403
                assert (await call(root, {"X-Test-Actor": "bob", "X-Test-Token": "1"})).code == 404
                viewed = await call(root)
                assert (
                    json.loads(viewed.body)["proposal"]["data"]["content"] == request.data.content
                )
                assert viewed.headers["Cache-Control"] == "no-store"
                assert (
                    await call(root + "/approve", data={"request_sha256": "a" * 64})
                ).code == 409
                assert effect.calls == 0
                assert (await call(root + "/approve", data=approval)).code == 200
                assert (await call("/hub/api/agent/v1/approve", bearer, approval)).code in {
                    404,
                    405,
                }
                complete = await call("/hub/api/agent/v1/perform", bearer, {"id": receipt.id})
                assert complete.code == 200 and json.loads(complete.body)["state"] == "complete"
                assert effect.calls == 1
                assert (
                    await call("/hub/api/agent/v1/perform", bearer, {"id": receipt.id})
                ).code == 404
                retained = json.loads((await call(root)).body)
                assert retained["receipt"]["state"] == "complete"
                assert token not in caplog.text and request.data.content not in caplog.text
            finally:
                client.close()

    asyncio.run(journey())
