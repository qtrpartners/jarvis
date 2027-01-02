"""Qualify the built inspection adapter outside the source checkout."""

import asyncio
import json
import os
import sys
import zipfile
from pathlib import Path

import pytest

from jobs.common.agents.models import Connection
from tests.test_agents.http_fixture import server
from tests.test_agents.test_native import connect

DIRECTORY = os.environ.get("JARVIS_TEST_AGENT_WHEEL_DIRECTORY")
pytestmark = [
    pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True),
    pytest.mark.skipif(not DIRECTORY, reason="explicit built wheel directory required"),
]


def test_packaged_adapter_reads_exact_source_and_loses_access_after_revoke(
    agents, monkeypatch, tmp_path
):
    assert DIRECTORY
    wheels = tuple(Path(DIRECTORY).resolve().glob("*.whl"))
    assert len(wheels) == 1
    extracted = tmp_path / "wheel"
    with zipfile.ZipFile(wheels[0]) as archive:
        assert "jobs/common/agents/schema.sql" in archive.namelist()
        assert "ctl/agent_mcp.py" in archive.namelist()
        assert "jobs/common/agents/actions.sql" in archive.namelist()
        assert "jobs/common/agents/kernel.sql" in archive.namelist()
        assert "jobs/common/agents/runs.sql" in archive.namelist()
        assert "jobs/common/agents/repository.sql" in archive.namelist()
        assert "jobs/common/agents/kernel_worker.py" in archive.namelist()
        archive.extractall(extracted)
    empty = tmp_path / "empty"
    empty.mkdir()
    token, _, grant = connect(agents)
    credential = tmp_path / "connection.json"
    script = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv.pop(1))
import ctl
assert Path(ctl.__file__).resolve().is_relative_to(Path(sys.path[0]).resolve())
from ctl.main import main
main()
"""

    async def journey():
        async with server(agents, monkeypatch) as origin:
            credential.write_text(
                Connection(origin=origin, token=token, grant=grant).model_dump_json()
            )
            credential.chmod(0o600)
            process = await asyncio.create_subprocess_exec(
                sys.executable,
                "-I",
                "-c",
                script,
                str(extracted),
                "projects",
                "agents",
                "serve",
                str(credential),
                cwd=empty,
                env=dict(os.environ) | {"RP_WORKSPACE_TOKEN_FILE": "/absent/human-token"},
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            async def message(identifier, method, params):
                request = {"jsonrpc": "2.0", "method": method, "params": params}
                if identifier is not None:
                    request["id"] = identifier
                process.stdin.write(json.dumps(request).encode() + b"\n")
                await process.stdin.drain()
                if identifier is not None:
                    return json.loads(await asyncio.wait_for(process.stdout.readline(), 20))

            try:
                initialized = await message(
                    1,
                    "initialize",
                    {
                        "protocolVersion": "2025-06-18",
                        "clientInfo": {"name": "codex", "version": "0.180.0"},
                    },
                )
                assert initialized["result"]["serverInfo"]["version"] == "1.0.0"
                await message(None, "notifications/initialized", {})
                reply = await message(
                    2,
                    "tools/call",
                    {
                        "name": "jarvis_source",
                        "arguments": {"path": "study.ipynb"},
                    },
                )
                assert not reply["result"]["isError"]
                payload = json.loads(reply["result"]["content"][0]["text"])
                assert "answer = 42" in payload["content"]
                assert "private_output_canary" not in payload["content"]
                agents["service"].revoke("alice", "test_project", grant.id)
                denied = await message(3, "tools/call", {"name": "jarvis_context", "arguments": {}})
                assert denied["result"]["isError"]
                assert token not in json.dumps(reply) + json.dumps(denied)
            finally:
                process.stdin.close()
                try:
                    await asyncio.wait_for(process.wait(), 10)
                finally:
                    if process.returncode is None:
                        process.kill()
                        await process.wait()
                stderr = await process.stderr.read()
                assert token.encode() not in stderr
                assert process.returncode == 0, stderr.decode()

    asyncio.run(journey())
