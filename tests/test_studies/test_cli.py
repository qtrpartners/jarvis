"""Native HTTP writes through the same CLI transport as installed clients."""

import asyncio
import json
import uuid

import httpx
import pytest
from typer.testing import CliRunner

from ctl import projects, workspace
from ctl.project_context import Selection
from ctl.startup import context
from tests.test_host.test_startup import authorized, configured, target
from tests.test_host.test_startup import settings_home as settings_home
from tests.test_projects.test_clients import example
from tests.test_studies.http_fixture import server


@pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)
def test_native_cli_private_draft_retry_history_and_context_binding(studies, monkeypatch, tmp_path):
    token = "synthetic-study-cli-token"
    token_path = tmp_path / "token"
    token_path.write_text(token)
    token_path.chmod(0o600)
    body = tmp_path / "content.json"
    body.write_text(json.dumps({"title": "Synthetic CLI record", "findings": "Optional findings"}))
    body.chmod(0o600)
    draft = tmp_path / "draft.json"
    runner = CliRunner()

    async def invoke(*args, success=True):
        result = await asyncio.to_thread(runner.invoke, projects.app, ["records", *args])
        if success:
            assert result.exit_code == 0, result.exception
            assert token not in result.output
            return json.loads(result.stdout)
        assert result.exit_code != 0
        return result

    async def journey():
        async with server(studies, monkeypatch, cli_token=token) as origin:
            monkeypatch.setenv("RP_WORKSPACE_URL", origin)
            monkeypatch.setenv("RP_WORKSPACE_TOKEN_FILE", str(token_path))
            prepared = await invoke(
                "prepare",
                "test_project",
                str(draft),
                "--content",
                str(body),
                "--policy",
                "study_internal_v1",
            )
            assert draft.stat().st_mode & 0o077 == 0
            assert token not in draft.read_text()
            identifier = prepared["id"]
            first = await invoke("save", "test_project", str(draft))
            replay = await invoke("save", "test_project", str(draft))
            assert first["revision"] == replay["revision"] == 1 and replay["replayed"]
            assert first["sha256"] == replay["sha256"]
            history = await invoke("history", "test_project", identifier)
            assert len(history["revisions"]) == 1
            exact = await invoke(
                "show",
                "test_project",
                identifier,
                "--revision",
                "1",
                "--version",
                first["sha256"],
            )
            assert exact["revision"]["content"]["findings"] == "Optional findings"
            # A draft copied from another origin must be rejected before a POST.
            value = json.loads(draft.read_text())
            value["origin"] = "https://different.example.invalid"
            draft.write_text(json.dumps(value))
            await invoke("save", "test_project", str(draft), success=False)
            assert len((await invoke("history", "test_project", identifier))["revisions"]) == 1
            # Existing files and unsafe source permissions cannot be overwritten/read.
            before = draft.read_bytes()
            await invoke(
                "prepare",
                "test_project",
                str(draft),
                "--content",
                str(body),
                "--policy",
                "study_internal_v1",
                success=False,
            )
            assert draft.read_bytes() == before
            body.chmod(0o644)
            await invoke(
                "prepare",
                "test_project",
                str(tmp_path / "unsafe"),
                "--content",
                str(body),
                "--policy",
                "study_internal_v1",
                success=False,
            )
            assert not (tmp_path / "unsafe").exists()

    asyncio.run(journey())


def test_installed_record_transport_stays_bound_and_limits_mutations(settings_home, monkeypatch):
    selected = target("stage", origin="https://stage.example.invalid")
    configured(settings_home, selected)
    token = "synthetic-bound-record-token"
    context.atomic_write(settings_home / "credentials" / selected.credential_key, token.encode())
    monkeypatch.setenv("RP_WORKSPACE_URL", "https://ambient.example.invalid")
    monkeypatch.setenv("RP_WORKSPACE_TOKEN_FILE", "/absent/ambient-token")
    seen = []
    project = (
        example()
        .model_copy(
            update={
                "id": selected.project,
                "hub": selected.hub,
                "environment": selected.environment,
            }
        )
        .model_dump(mode="json")
    )

    def request(method, url, **kwargs):
        seen.append((method, url))
        assert url.startswith(selected.origin + "/hub/api/")
        assert kwargs["headers"]["Authorization"] == "token " + token
        assert kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
        value = (
            authorized(selected, ready=False)
            if url.endswith("workspaces?startup=1")
            else {"project": project}
        )
        return httpx.Response(200, json=value)

    monkeypatch.setattr(workspace.httpx, "request", request)
    client = Selection(installed=True, environment="stage")
    path = "projects/alpha/records/" + uuid.uuid4().hex
    client.mutate_record(path, {"synthetic": "payload"})
    assert [m for m, _ in seen] == ["GET", "GET", "POST"]
    count = len(seen)
    for endpoint in ("projects/other/records/" + uuid.uuid4().hex, "projects/alpha/delete"):
        with pytest.raises((ValueError, context.StartupError)):
            client.mutate_record(endpoint, {})
    assert len(seen) == count
    with pytest.raises(ValueError, match="read-only"):
        client.request("POST", path)
