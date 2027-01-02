import asyncio
import hashlib
import json
import logging
import secrets
import uuid

import pytest
from tornado import httpclient

from jobs.common.agents.models import Mint
from tests.test_agents.http_fixture import server

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def test_native_http_separates_human_and_agent_scopes_and_rechecks_revoke(
    agents, monkeypatch, caplog
):
    caplog.set_level(logging.DEBUG)
    f = agents

    async def journey():
        async with server(f, monkeypatch) as origin:
            client = httpclient.AsyncHTTPClient(force_instance=True)
            identifier = uuid.uuid4().hex
            token = "jarvis-agent-v1." + identifier + "." + secrets.token_urlsafe(32)
            human = {"X-Test-Actor": "alice", "X-Test-Token": "1"}
            bearer = {"Authorization": "Bearer " + token}

            async def call(path, *, headers=human, data=None, raw=None):
                return await client.fetch(
                    origin + path,
                    method="POST" if data is not None or raw is not None else "GET",
                    headers=headers,
                    body=raw if raw is not None else json.dumps(data) if data is not None else None,
                    raise_error=False,
                    follow_redirects=False,
                )

            root = "/hub/api/projects/test_project/agents"
            endpoint = root + "/grants/" + identifier
            try:
                assert (await call(root + "/options", headers={})).code == 403
                options = json.loads((await call(root + "/options")).body)
                request = Mint(
                    id=identifier,
                    policy=f["policy"].id,
                    token_sha256=hashlib.sha256(token.encode()).hexdigest(),
                    binding_version=options["binding"]["version"],
                ).model_dump(mode="json")
                assert (
                    await call(
                        endpoint,
                        data=request,
                        headers=human | {"X-Test-Scopes": "read:users!user=alice"},
                    )
                ).code == 403
                # A cookie/session without signed XSRF cannot issue a grant.
                assert (
                    await call(endpoint, data=request, headers={"X-Test-Actor": "alice"})
                ).code == 403
                issued = await call(endpoint, data=request)
                assert issued.code == 201 and token.encode() not in issued.body
                assert (await call(endpoint, data=request, headers=bearer)).code == 403
                context = await call("/hub/api/agent/v1/context", headers=bearer)
                assert context.code == 200 and context.headers["Cache-Control"] == "no-store"
                assert (await call("/hub/api/agent/v1/context", headers=human)).code == 401
                source = await call(
                    "/hub/api/agent/v1/source", headers=bearer, data={"path": "study.ipynb"}
                )
                assert source.code == 200 and b"answer = 42" in source.body
                assert b"private_output_canary" not in source.body
                assert (
                    await call(
                        "/hub/api/agent/v1/source",
                        headers=bearer,
                        data={"path": "study.py", "actor": "bob"},
                    )
                ).code == 400
                assert (
                    await call(
                        "/hub/api/agent/v1/source",
                        headers=bearer,
                        data={"path": "../study.py"},
                    )
                ).code == 400
                assert (
                    await call(
                        "/hub/api/agent/v1/source",
                        headers=bearer,
                        raw=b'{"malformed_agent_body_canary":',
                    )
                ).code == 400
                assert (await call(endpoint + "/revoke", data={})).code == 200
                assert (await call("/hub/api/agent/v1/context", headers=bearer)).code == 404
                assert (
                    await call(
                        "/hub/api/agent/v1/source", headers=bearer, data={"path": "study.py"}
                    )
                ).code == 404
                assert token not in caplog.text and "malformed_agent_body_canary" not in caplog.text
                assert "private_output_canary" not in caplog.text
            finally:
                client.close()

    asyncio.run(journey())
