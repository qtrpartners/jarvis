"""Replay the packaged CLI outside the checkout against real scoped HTTP/SQL."""

import asyncio
import json
import os
import sys
import zipfile
from pathlib import Path

import pytest

from tests.test_studies.http_fixture import server

DIRECTORY = os.environ.get("JARVIS_TEST_STUDY_WHEEL_DIRECTORY")
pytestmark = [
    pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True),
    pytest.mark.skipif(not DIRECTORY, reason="explicit built wheel directory required"),
]


def test_packaged_record_create_retry_and_exact_read_from_empty_directory(
    studies, monkeypatch, tmp_path
):
    assert DIRECTORY
    wheels = tuple(Path(DIRECTORY).resolve().glob("*.whl"))
    assert len(wheels) == 1
    extracted = tmp_path / "wheel"
    with zipfile.ZipFile(wheels[0]) as archive:
        assert "jobs/common/studies/schema.sql" in archive.namelist()
        archive.extractall(extracted)
    empty = tmp_path / "empty"
    empty.mkdir()
    token = tmp_path / "token"
    token.write_text("synthetic-packaged-study-token")
    token.chmod(0o600)
    body = tmp_path / "content.json"
    body.write_text('{"title":"Packaged CLI record","protocol":"Synthetic protocol"}')
    body.chmod(0o600)
    draft = tmp_path / "draft.json"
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
        async with server(studies, monkeypatch, cli_token=token.read_text()) as origin:
            env = dict(os.environ) | {
                "RP_WORKSPACE_URL": origin,
                "RP_WORKSPACE_TOKEN_FILE": str(token),
            }

            async def invoke(*args):
                process = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-I",
                    "-c",
                    script,
                    str(extracted),
                    "projects",
                    "records",
                    *args,
                    cwd=empty,
                    env=env,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                try:
                    stdout, stderr = await asyncio.wait_for(process.communicate(), 30)
                finally:
                    if process.returncode is None:
                        process.kill()
                        await process.wait()
                assert process.returncode == 0, stderr.decode()
                assert token.read_bytes() not in stdout + stderr
                return json.loads(stdout)

            prepared = await invoke(
                "prepare",
                "test_project",
                str(draft),
                "--content",
                str(body),
                "--policy",
                "study_internal_v1",
            )
            first = await invoke("save", "test_project", str(draft))
            assert (await invoke("save", "test_project", str(draft)))["replayed"]
            exact = await invoke(
                "show",
                "test_project",
                prepared["id"],
                "--revision",
                "1",
                "--version",
                first["sha256"],
            )
            assert exact["revision"]["content"]["protocol"] == "Synthetic protocol"

    asyncio.run(journey())
