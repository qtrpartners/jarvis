"""Installed target selection and per-Hub credential/authority isolation."""

import json
from urllib.parse import urlsplit

import httpx
import pytest
from typer.testing import CliRunner

from ctl import projects, workspace
from ctl.project_context import Selection
from ctl.startup import context
from ctl.startup.context import StartupError
from jobs.common.projects.models import Page, Projects, Reference
from tests.test_host.test_startup import (
    authorized,
    configured,
    target,
)
from tests.test_host.test_startup import (
    settings_home as settings_home,
)
from tests.test_projects.test_clients import dashboard_handoff, example, workspace_handoff


def page(selected):
    project = example().model_copy(
        update={"id": selected.project, "environment": selected.environment, "hub": selected.hub}
    )
    return Page(
        project=project,
        objects=(
            Reference(
                kind="dataset",
                id="prices",
                version="a" * 64,
                title="Synthetic prices",
                state="registered",
            ),
        ),
    ).model_dump(mode="json")


def transport(monkeypatch, settings_home, targets, *, damage=None):
    tokens, seen = {}, []
    for selected in targets:
        token = "owned-test-token-" + selected.environment
        tokens[selected.origin] = token
        context.atomic_write(
            settings_home / "credentials" / selected.credential_key, token.encode()
        )

    def request(method, url, **kwargs):
        seen.append((method, url, kwargs))
        origin = urlsplit(url).scheme + "://" + urlsplit(url).netloc
        selected = next(t for t in targets if t.origin == origin)
        assert method == "GET" and kwargs["headers"]["Authorization"] == "token " + tokens[origin]
        assert kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
        assert kwargs["timeout"] == 15
        if urlsplit(url).path == "/hub/api/workspaces":
            value = authorized(selected, ready=False)
            if damage == "context":
                value["context"]["hub"] = "wrong"
            return httpx.Response(200, json=value)
        if damage == "denied":
            return httpx.Response(403, json={})
        if damage == "redirect":
            return httpx.Response(302, headers={"Location": "https://other.example/"})
        value = page(selected)
        if damage == "project":
            value["project"]["environment"] = "prod"
        if urlsplit(url).path == "/hub/api/projects":
            value = Projects(items=(value["project"],)).model_dump(mode="json")
        return httpx.Response(200, json=value)

    monkeypatch.setattr(workspace.httpx, "request", request)
    return seen, tokens


def test_installed_stage_target_and_bound_login_override_ambient_legacy(settings_home, monkeypatch):
    dev = target()
    stage = target("stage", origin="https://stage.example.invalid")
    configured(settings_home, dev, stage)
    seen, tokens = transport(monkeypatch, settings_home, [dev, stage])
    monkeypatch.setenv("RP_WORKSPACE_URL", "https://legacy.example.invalid")
    monkeypatch.setenv("RP_WORKSPACE_TOKEN_FILE", "/absent/legacy-token")
    result = CliRunner().invoke(
        projects.app,
        ["--installed", "--env", "stage", "search", "alpha", "prices", "--kind", "dataset"],
    )
    assert result.exit_code == 0, result.exception
    assert len(seen) == 2 and all(url.startswith(stage.origin) for _, url, _ in seen)
    assert json.loads(result.stdout)["project"]["environment"] == "stage"
    assert all(token not in result.output for token in tokens.values())
    assert seen[0][1].endswith("/hub/api/workspaces?startup=1")
    assert seen[1][1].endswith("/hub/api/projects/alpha?q=prices&limit=50&kind=dataset")


def test_default_context_uses_remote_without_starting_local_workspace(settings_home, monkeypatch):
    remote = target()
    configured(settings_home, target(local=True), remote)
    seen, _ = transport(monkeypatch, settings_home, [remote])
    monkeypatch.delenv("RP_WORKSPACE_URL", raising=False)
    opened = []
    monkeypatch.setattr(projects.webbrowser, "open", lambda url: opened.append(url))
    result = CliRunner().invoke(projects.app, ["open", "alpha"])
    assert result.exit_code == 0, result.exception
    assert opened == [remote.origin + "/hub/projects/alpha"]
    assert len(seen) == 2


@pytest.mark.parametrize("damage", ["context", "project", "denied", "redirect"])
def test_context_or_access_failure_never_falls_back_or_opens_browser(
    settings_home, monkeypatch, damage
):
    remote = target()
    configured(settings_home, remote)
    seen, tokens = transport(monkeypatch, settings_home, [remote], damage=damage)
    monkeypatch.setenv("RP_WORKSPACE_URL", "https://legacy.example.invalid")
    opened = []
    monkeypatch.setattr(projects.webbrowser, "open", lambda url: opened.append(url))
    result = CliRunner().invoke(projects.app, ["--installed", "open", "alpha"])
    assert result.exit_code != 0 and not opened
    assert len(seen) == (1 if damage == "context" else 2)
    assert "https://legacy.example.invalid" not in result.output
    assert all(token not in result.output for token in tokens.values())


def test_failed_context_read_is_not_cached_as_valid_on_retry(settings_home, monkeypatch):
    remote = target()
    configured(settings_home, remote)
    seen, _ = transport(monkeypatch, settings_home, [remote], damage="context")
    client = Selection(installed=True)
    for _ in range(2):
        with pytest.raises(StartupError):
            client.request("GET", "projects/alpha")
    assert len(seen) == 2 and client.remote is None
    assert all("workspaces?startup=1" in url for _, url, _ in seen)


def test_explicit_mismatched_project_and_missing_target_fail_before_network(
    settings_home, monkeypatch
):
    configured(settings_home, target(local=True))
    seen = []
    monkeypatch.setattr(workspace.httpx, "request", lambda *args, **kwargs: seen.append(args))
    for arguments in (
        ["--installed", "list"],
        ["--env", "invalid", "list"],
        ["--project", "alpha", "show", "other"],
    ):
        assert CliRunner().invoke(projects.app, arguments).exit_code != 0
    assert not seen


def test_cross_hub_available_denied_and_unavailable_are_separate(settings_home, monkeypatch):
    dev = target()
    stage = target("stage", origin="https://stage.example.invalid")
    prod = target("prod", origin="https://prod.example.invalid")
    configured(settings_home, dev, stage, prod, target(local=True))
    seen, tokens = transport(monkeypatch, settings_home, [dev, stage, prod])
    original = workspace.httpx.request

    def varied(method, url, **kwargs):
        if url.startswith(prod.origin):
            raise httpx.ConnectError("synthetic unavailable")
        if url.startswith(stage.origin) and "/hub/api/projects/" in url:
            return httpx.Response(403, json={})
        return original(method, url, **kwargs)

    monkeypatch.setattr(workspace.httpx, "request", varied)
    result = CliRunner().invoke(
        projects.app, ["search-hubs", "alpha", "prices", "--kind", "dataset"]
    )
    assert result.exit_code == 1
    value = json.loads(result.stdout)
    assert value["complete"] is False
    by_env = {r["environment"]: r for r in value["results"]}
    assert len(by_env) == 3
    assert by_env["dev"]["state"] == "available" and by_env["dev"]["actor"] == "alice"
    assert by_env["stage"]["state"] == "denied" and by_env["stage"]["page"] is None
    assert by_env["prod"]["state"] == "unavailable" and by_env["prod"]["actor"] is None
    assert by_env["dev"]["links"] == [
        dev.origin + "/hub/projects/alpha/objects/dataset/prices?version=" + "a" * 64
    ]
    assert not by_env["stage"]["links"] and not by_env["prod"]["links"]
    assert all(token not in result.output for token in tokens.values())
    assert all(method == "GET" for method, _, _ in seen)


def test_cross_hub_rejects_wrong_scope_and_environment_filter_is_explicit(
    settings_home, monkeypatch
):
    dev, stage = target(), target("stage", origin="https://stage.example.invalid")
    configured(settings_home, dev, stage)
    seen, _ = transport(monkeypatch, settings_home, [dev, stage], damage="project")
    result = CliRunner().invoke(
        projects.app, ["--env", "staging", "search-hubs", "alpha", "prices"]
    )
    value = json.loads(result.stdout)
    assert result.exit_code == 1 and len(value["results"]) == 1
    assert (
        value["results"][0]["page"] is None and value["results"][0]["error"] == "context_mismatch"
    )
    assert all(url.startswith(stage.origin) for _, url, _ in seen)


@pytest.mark.parametrize(
    "command", ["open", "open-workspace", "open-dashboard", "open-report", "open-document"]
)
def test_all_browser_opens_use_the_selected_installed_origin(settings_home, monkeypatch, command):
    selected = target("stage", origin="https://stage.example.invalid")
    configured(settings_home, selected)
    seen, _ = transport(monkeypatch, settings_home, [selected])
    original = workspace.httpx.request
    payload = page(selected)
    arguments = [command, "alpha"]
    if command == "open-workspace":
        payload = workspace_handoff()
        arguments += ["alice", "a" * 64]
    elif command == "open-dashboard":
        payload = dashboard_handoff()
        arguments += ["a" * 32, "b" * 64]
    elif command in {"open-report", "open-document"}:
        arguments += ["a" * 32, "b" * 64]
        payload = {
            "project": page(selected)["project"],
            "object": {
                "kind": "document",
                "id": "a" * 32,
                "version": "b" * 64,
                "title": "study.ipynb",
                "state": "registered",
            },
            "document": {
                "document": "study",
                "snapshot": "a" * 32,
                "sha256": "d" * 64,
                "epoch": 1,
                "filename": "study.ipynb",
                "mode": "view",
            },
        }
    payload["project"] = page(selected)["project"]

    def request(method, url, **kwargs):
        if "/hub/api/workspaces?" in url:
            return original(method, url, **kwargs)
        return httpx.Response(200, json=payload)

    monkeypatch.setattr(workspace.httpx, "request", request)
    monkeypatch.setenv("RP_WORKSPACE_URL", "https://legacy.example.invalid")
    opened = []
    monkeypatch.setattr(projects.webbrowser, "open", lambda url: opened.append(url))
    result = CliRunner().invoke(projects.app, ["--installed", "--env", "stage", *arguments])
    assert result.exit_code == 0, result.exception
    assert len(opened) == 1 and opened[0].startswith(selected.origin + "/hub/projects/alpha")
    assert json.loads(result.stdout) == {"url": opened[0]}
    assert seen[0][0] == "GET"


def test_cross_hub_queries_are_parallel_bounded_and_return_all_targets(settings_home, monkeypatch):
    from threading import Barrier

    targets = [
        target(),
        target("stage", origin="https://stage.example.invalid"),
        target("prod", origin="https://prod.example.invalid"),
    ]
    configured(settings_home, *targets)
    seen, _ = transport(monkeypatch, settings_home, targets)
    original = workspace.httpx.request
    barrier = Barrier(3, timeout=3)

    def request(method, url, **kwargs):
        if "/hub/api/workspaces?" in url:
            barrier.wait()
        return original(method, url, **kwargs)

    monkeypatch.setattr(workspace.httpx, "request", request)
    result = CliRunner().invoke(projects.app, ["search-hubs", "alpha", "prices"])
    assert result.exit_code == 0, result.exception
    value = json.loads(result.stdout)
    assert value["complete"] is True and len(value["results"]) == 3 and len(seen) == 6
