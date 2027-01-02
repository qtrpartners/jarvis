"""Human issuance plus credential-limited packaged stdio calls against native HTTP."""

import asyncio
import json
import os
import sys

import pytest
from typer.testing import CliRunner

from ctl import projects
from ctl.agent_client import Client, load
from tests.test_agents.http_fixture import server

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def test_cli_issuance_real_stdio_inspection_revoke_and_credential_privacy(
    agents, monkeypatch, tmp_path
):
    human_token = tmp_path / "human-token"
    human_token.write_text("synthetic-human-only-token")
    human_token.chmod(0o600)
    intent, connection = tmp_path / "intent.json", tmp_path / "connection.json"
    runner = CliRunner()

    async def cli(*args):
        result = await asyncio.to_thread(runner.invoke, projects.app, ["agents", *args])
        assert result.exit_code == 0, result.exception
        assert human_token.read_text() not in result.output
        return json.loads(result.stdout)

    async def journey():
        async with server(agents, monkeypatch, human_token=human_token.read_text()) as origin:
            monkeypatch.setenv("RP_WORKSPACE_URL", origin)
            monkeypatch.setenv("RP_WORKSPACE_TOKEN_FILE", str(human_token))
            await cli("prepare", "test_project", str(intent), "--policy", agents["policy"].id)
            issued = await cli("connect", "test_project", str(intent), str(connection))
            assert issued["state"] == "connected"
            assert intent.stat().st_mode & 0o077 == connection.stat().st_mode & 0o077 == 0
            private = load(connection)
            assert human_token.read_text() not in connection.read_text()
            assert "answer = 42" in (await cli("source", str(connection), "study.py"))["content"]
            # The MCP process gets only its delegated credential. Invalid ambient
            # human login/proxy settings cannot become a fallback or a new realm.
            environment = dict(os.environ) | {
                "RP_WORKSPACE_URL": "https://unapproved.example.invalid",
                "RP_WORKSPACE_TOKEN_FILE": "/absent/ambient-human-token",
                "HTTPS_PROXY": "http://127.0.0.1:1",
            }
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
                env=environment,
            )

            async def message(value):
                process.stdin.write(json.dumps(value).encode() + b"\n")
                await process.stdin.drain()
                if "id" not in value:
                    return None
                return json.loads(await asyncio.wait_for(process.stdout.readline(), 15))

            try:
                reply = await message(
                    {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "initialize",
                        "params": {
                            "protocolVersion": "2025-06-18",
                            "clientInfo": {"name": "codex", "version": "0.180.0"},
                        },
                    }
                )
                assert reply["result"]["serverInfo"]["version"] == "1.0.0"
                await message({"jsonrpc": "2.0", "method": "notifications/initialized"})
                tools = await message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
                assert {t["name"] for t in tools["result"]["tools"]} == {
                    "jarvis_context",
                    "jarvis_source",
                    "jarvis_evidence",
                }
                reply = await message(
                    {
                        "jsonrpc": "2.0",
                        "id": 3,
                        "method": "tools/call",
                        "params": {"name": "jarvis_source", "arguments": {"path": "study.ipynb"}},
                    }
                )
                assert not reply["result"]["isError"]
                data = json.loads(reply["result"]["content"][0]["text"])
                assert "answer = 42" in data["content"]
                assert "private_output_canary" not in data["content"]
                assert private.token not in json.dumps(reply)
                denied = await message(
                    {
                        "jsonrpc": "2.0",
                        "id": 4,
                        "method": "tools/call",
                        "params": {
                            "name": "jarvis_source",
                            "arguments": {
                                "path": "study.py",
                                "actor": "bob",
                                "url": "https://unapproved.invalid",
                            },
                        },
                    }
                )
                assert denied["result"]["isError"]
                await cli("revoke", "test_project", str(connection))
                denied = await message(
                    {
                        "jsonrpc": "2.0",
                        "id": 5,
                        "method": "tools/call",
                        "params": {"name": "jarvis_context", "arguments": {}},
                    }
                )
                assert denied["result"]["isError"]
            finally:
                process.stdin.close()
                await asyncio.wait_for(process.wait(), 10)
                stderr = await process.stderr.read()
                assert private.token.encode() not in stderr
                assert human_token.read_bytes() not in stderr
                assert process.returncode == 0, stderr.decode()

    asyncio.run(journey())


def test_reference_codex_cli_accepts_generated_configuration_without_global_writes(
    agents, tmp_path
):
    import shutil
    import subprocess

    from jobs.common.agents.models import Connection
    from tests.test_agents.test_native import connect

    executable = shutil.which("codex")
    if not executable:
        pytest.skip("reference Codex CLI is not installed")
    version = subprocess.run([executable, "--version"], capture_output=True, text=True, timeout=10)
    if version.stdout.strip() != "codex-cli 0.180.0":
        pytest.skip("only Codex CLI 0.180.0 is the declared local reference")
    token, _, grant = connect(agents)
    path = tmp_path / "synthetic-connection.json"
    path.write_text(
        Connection(
            origin="http://127.0.0.1:1",
            token=token,
            grant=grant,
        ).model_dump_json()
    )
    path.chmod(0o600)
    result = CliRunner().invoke(projects.app, ["agents", "config", str(path)])
    assert result.exit_code == 0 and token not in result.output
    name = "jarvis_team003_qualification_fixture"
    # Command-local overrides read only this controlled server entry; never
    # change global configuration, enumerate unrelated servers or call a model.
    arguments = ["-m", "ctl.main", "projects", "agents", "serve", str(path)]
    command = [
        executable,
        "-c",
        f"mcp_servers.{name}.command={json.dumps(sys.executable)}",
        "-c",
        f"mcp_servers.{name}.args={json.dumps(arguments)}",
        "mcp",
        "get",
        name,
        "--json",
    ]
    inspected = subprocess.run(command, capture_output=True, text=True, timeout=10)
    assert inspected.returncode == 0, inspected.stderr
    value = json.loads(inspected.stdout)
    assert value["name"] == name and value["transport"]["command"] == sys.executable
    assert token not in inspected.stdout + inspected.stderr


def test_active_client_cannot_follow_a_changed_credential_file_to_another_realm(agents, tmp_path):
    from jobs.common.agents.models import Connection
    from tests.test_agents.test_native import connect

    token, _, grant = connect(agents)
    path = tmp_path / "credential.json"
    value = Connection(origin="http://127.0.0.1:1", token=token, grant=grant)
    path.write_text(value.model_dump_json())
    path.chmod(0o600)
    client = Client(path)
    path.write_text(
        value.model_copy(update={"origin": "https://different.example.invalid"}).model_dump_json()
    )
    with pytest.raises(ValueError, match="changed"):
        client.context()
    path.chmod(0o644)
    with pytest.raises(ValueError):
        Client(path)


def test_linked_private_credentials_are_rejected(agents, tmp_path):
    from jobs.common.agents.models import Connection
    from tests.test_agents.test_native import connect

    token, _, grant = connect(agents)
    path = tmp_path / "owned.json"
    path.write_text(
        Connection(origin="http://127.0.0.1:1", token=token, grant=grant).model_dump_json()
    )
    path.chmod(0o600)
    link = tmp_path / "linked.json"
    link.symlink_to(path)
    with pytest.raises(ValueError):
        load(link)
    link.unlink()
    os.link(path, link)
    with pytest.raises(ValueError):
        load(path)


def test_human_can_revoke_after_agent_policy_has_been_disabled(agents, monkeypatch, tmp_path):
    from jobs.common.agents import admin
    from jobs.common.agents.models import Connection
    from tests.test_agents.test_native import connect

    token, _, grant = connect(agents)
    human = tmp_path / "human.json"
    human.write_text("synthetic-human-only-token")
    human.chmod(0o600)
    connection = tmp_path / "connection.json"
    admin.state(agents["owner"], agents["config"].hub, "test_project", False)
    agents["owner"].commit()

    async def journey():
        async with server(agents, monkeypatch, human_token=human.read_text()) as origin:
            connection.write_text(
                Connection(origin=origin, token=token, grant=grant).model_dump_json()
            )
            connection.chmod(0o600)
            monkeypatch.setenv("RP_WORKSPACE_URL", origin)
            monkeypatch.setenv("RP_WORKSPACE_TOKEN_FILE", str(human))
            result = await asyncio.to_thread(
                CliRunner().invoke,
                projects.app,
                ["agents", "revoke", "test_project", str(connection)],
            )
            assert result.exit_code == 0, result.exception
            assert json.loads(result.stdout)["state"] == "revoked"
            assert token not in result.output

    asyncio.run(journey())


def test_credential_parent_must_be_private_before_read_or_creation(agents, tmp_path):
    from ctl.agents import write_private
    from jobs.common.agents.models import Connection
    from tests.test_agents.test_native import connect

    token, _, grant = connect(agents)
    value = Connection(origin="http://127.0.0.1:1", token=token, grant=grant)
    directory = tmp_path / "shared"
    directory.mkdir(mode=0o755)
    path = directory / "credential.json"
    path.write_text(value.model_dump_json())
    path.chmod(0o600)
    with pytest.raises(ValueError, match="directory"):
        load(path)
    with pytest.raises(ValueError, match="directory"):
        write_private(directory / "new.json", value)
    assert not (directory / "new.json").exists()
