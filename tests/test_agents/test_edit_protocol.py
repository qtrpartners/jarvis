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


@pytest.mark.parametrize("mode", ["edit", "kernel", "run", "repository"])
def test_cli_and_stdio_share_stable_intent_but_agent_cannot_approve(
    agents, monkeypatch, tmp_path, mode
):
    f = agents
    if mode == "repository":
        from tests.test_agents.test_repository import prepared_repository

        token, _, _, actions, effect, _ = prepared_repository(
            f, monkeypatch, tmp_path, retain=False
        )
    elif mode == "run":
        from tests.test_agents.test_runs import prepared_run

        token, _, _, actions, effect, _, _ = prepared_run(f, monkeypatch, tmp_path, retain=False)
    elif mode == "kernel":
        from tests.test_agents.test_kernel import prepared_kernel

        token, _, _, effect, actions = prepared_kernel(f)
    else:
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
    metadata = tmp_path / "repository-metadata.json"
    metadata.write_text(
        json.dumps(
            {
                "title": "Retain synthetic source",
                "description": "Synthetic only.",
                "paths": ["study.py"],
            }
        )
    )
    metadata.chmod(0o600)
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
            arguments = (
                [str(connection), str(metadata), str(draft)]
                if mode == "repository"
                else [str(connection), "synthetic_approval", str(draft)]
                if mode == "run"
                else [str(connection), "study.py", str(draft)]
                if mode == "kernel"
                else [str(connection), "study.py", str(content), str(draft)]
            )
            intent = await cli("prepare-" + mode, *arguments)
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
                assert initialized["result"]["serverInfo"]["version"] == (
                    "1.4.0"
                    if mode == "repository"
                    else "1.3.0"
                    if mode == "run"
                    else "1.2.0"
                    if mode == "kernel"
                    else "1.1.0"
                )
                await message(None, "notifications/initialized", {})
                tools = await message(2, "tools/list", {})
                names = {t["name"] for t in tools["result"]["tools"]}
                assert names == (
                    {
                        "jarvis_context",
                        "jarvis_propose_" + mode,
                        "jarvis_perform_" + mode,
                        "jarvis_" + mode + "_receipt",
                    }
                    | ({"jarvis_source"} if mode != "run" else set())
                )
                reply = await message(
                    3,
                    "tools/call",
                    {
                        "name": "jarvis_propose_" + mode,
                        "arguments": request.model_dump(mode="json"),
                    },
                )
                assert not reply["result"]["isError"]
                receipt = json.loads(reply["result"]["content"][0]["text"])
                replay = await cli("propose-" + mode, str(connection), str(draft))
                assert (
                    replay["id"] == receipt["id"]
                    and replay["request_sha256"] == receipt["request_sha256"]
                )
                denied = await message(
                    4,
                    "tools/call",
                    {"name": "jarvis_perform_" + mode, "arguments": {"id": request.id}},
                )
                assert denied["result"]["isError"] and effect.calls == 0
                review = await cli("review-action", "test_project", request.id)
                if mode == "edit":
                    assert review["proposal"]["data"]["content"] == content.read_text()
                elif mode == "kernel":
                    assert review["proposal"]["data"]["code"] == request.data.code
                elif mode == "run":
                    assert review["proposal"]["data"]["request"] == request.data.request.model_dump(
                        mode="json"
                    )
                else:
                    assert (
                        review["proposal"]["data"]["files"][0]["content"]
                        == request.data.files[0].content
                    )
                await cli(
                    "approve-action",
                    "test_project",
                    request.id,
                    "--request-sha256",
                    review["receipt"]["request_sha256"],
                )
                complete = await message(
                    5,
                    "tools/call",
                    {"name": "jarvis_perform_" + mode, "arguments": {"id": request.id}},
                )
                assert not complete["result"]["isError"] and effect.calls == (
                    4 if mode == "repository" else 1
                )
                assert json.loads(complete["result"]["content"][0]["text"])["state"] == "complete"
                retained = await cli("review-action", "test_project", request.id)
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
