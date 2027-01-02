"""Retained CLI intent, real stdio proposal and human-only exact approval."""

import asyncio
import json
import sys

import pytest
from typer.testing import CliRunner

from ctl import projects
from ctl.agent_client import load
from jobs.common.agents import hub
from jobs.common.agents.models import Connection
from tests.test_agents.http_fixture import server
from tests.test_agents.test_actions import prepared

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def test_cli_and_stdio_share_stable_intent_but_agent_cannot_approve(agents, monkeypatch, tmp_path):
    f = agents
    token, _, _, effect, actions = prepared(f)
    monkeypatch.setattr(hub, "Actions", lambda _: actions)
    grant = f["service"].context(token).grant
    human = tmp_path / "human-token"
    human.write_text("synthetic-human-edit-token")
    human.chmod(0o600)
    content = tmp_path / "proposed.py"
    content.write_text("# Synthetic notebook source edit.\nanswer = 44\n")
    content.chmod(0o600)
    connection, draft = tmp_path / "connection.json", tmp_path / "edit-intent.json"
    runner = CliRunner()

    async def cli(*args):
        result = await asyncio.to_thread(runner.invoke, projects.app, ["agents", *args])
        assert result.exit_code == 0, result.exception
        assert token not in result.output and human.read_text() not in result.output
        return json.loads(result.stdout)

    async def journey():
        async with server(f, monkeypatch, human_token=human.read_text()) as origin:
            connection.write_text(
                Connection(origin=origin, token=token, grant=grant).model_dump_json()
            )
            connection.chmod(0o600)
            monkeypatch.setenv("RP_WORKSPACE_URL", origin)
            monkeypatch.setenv("RP_WORKSPACE_TOKEN_FILE", str(human))
            intent = await cli(
                "prepare-edit", str(connection), "study.py", str(content), str(draft)
            )
            from jobs.common.agents.action_models import AgentActionPrepare

            request = load(draft, AgentActionPrepare)
            assert request.id == intent["id"] and draft.stat().st_mode & 0o077 == 0
            process = await asyncio.create_subprocess_exec(
                sys.executable,
                "-m",
                "ctl.main",
                "projects",
                "agents",
                "serve",
                str(connection),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            async def message(identifier, method, params):
                value = {"jsonrpc": "2.0", "method": method, "params": params}
                if identifier is not None:
                    value["id"] = identifier
                process.stdin.write(json.dumps(value).encode() + b"\n")
                await process.stdin.drain()
                if identifier is not None:
                    return json.loads(await asyncio.wait_for(process.stdout.readline(), 15))

            try:
                initialized = await message(
                    1,
                    "initialize",
                    {
                        "protocolVersion": "2025-06-18",
                        "clientInfo": {"name": "codex", "version": "0.180.0"},
                    },
                )
                assert initialized["result"]["serverInfo"]["version"] == "1.1.0"
                await message(None, "notifications/initialized", {})
                tools = await message(2, "tools/list", {})
                names = {t["name"] for t in tools["result"]["tools"]}
                assert names == {
                    "jarvis_context",
                    "jarvis_source",
                    "jarvis_propose_edit",
                    "jarvis_perform_edit",
                    "jarvis_edit_receipt",
                }
                reply = await message(
                    3,
                    "tools/call",
                    {"name": "jarvis_propose_edit", "arguments": request.model_dump(mode="json")},
                )
                assert not reply["result"]["isError"]
                receipt = json.loads(reply["result"]["content"][0]["text"])
                replay = await cli("propose-edit", str(connection), str(draft))
                assert (
                    replay["id"] == receipt["id"]
                    and replay["request_sha256"] == receipt["request_sha256"]
                )
                denied = await message(
                    4,
                    "tools/call",
                    {"name": "jarvis_perform_edit", "arguments": {"id": request.id}},
                )
                assert denied["result"]["isError"] and effect.calls == 0
                review = await cli("review-edit", "test_project", request.id)
                assert review["proposal"]["data"]["content"] == content.read_text()
                await cli(
                    "approve-edit",
                    "test_project",
                    request.id,
                    "--request-sha256",
                    review["receipt"]["request_sha256"],
                )
                complete = await message(
                    5,
                    "tools/call",
                    {"name": "jarvis_perform_edit", "arguments": {"id": request.id}},
                )
                assert not complete["result"]["isError"] and effect.calls == 1
                assert json.loads(complete["result"]["content"][0]["text"])["state"] == "complete"
                retained = await cli("review-edit", "test_project", request.id)
                assert retained["receipt"]["state"] == "complete"
            finally:
                process.stdin.close()
                try:
                    await asyncio.wait_for(process.wait(), 10)
                finally:
                    if process.returncode is None:
                        process.kill()
                        await process.wait()
                stderr = await process.stderr.read()
                assert token.encode() not in stderr and human.read_bytes() not in stderr
                assert process.returncode == 0, stderr.decode()

    asyncio.run(journey())
