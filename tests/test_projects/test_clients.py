"""Strict portable contract, safe rendered metadata and credential-free CLI links."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from ctl import projects
from jobs.common.projects.models import Definition, Page, Project, Reference, Search
from jobs.common.projects.schema import contract


def example():
    return Project(
        id="test_project",
        hub="hub",
        environment="dev",
        title='<script>alert("x")</script>',
        description="Synthetic <metadata>",
        team="research",
        owner="alice",
        version=1,
    )


@pytest.mark.parametrize("values", [{"q": "x" * 201}, {"q": "\n"}, {"limit": 0}, {"limit": 101}])
def test_reject_unbounded_or_control_search(values):
    with pytest.raises(ValidationError):
        Search.model_validate(values)


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", "../other"),
        ("repository", "https://user:secret@example.com"),
        ("environment", "other"),
        ("extra", "ignored"),
    ],
)
def test_reject_ambiguous_definition(field, value):
    data = example().model_dump(exclude={"version"}) | {field: value}
    with pytest.raises(ValidationError):
        Definition.model_validate(data)


def test_generated_api_and_hub_schemas_match_published_artifacts():
    from jobs.common.workspaces.models import HubConfig

    assert json.loads(Path("config/projects/api.v1.json").read_text()) == contract()
    assert (
        json.loads(Path("schemas/workspace-hub.v1.json").read_text())
        == HubConfig.model_json_schema()
    )


def test_cli_uses_shared_transport_bounded_queries_and_exact_version(monkeypatch):
    seen = []
    monkeypatch.setattr(projects, "request", lambda *args: seen.append(args) or {"items": []})
    runner = CliRunner()
    assert runner.invoke(projects.app, ["list"]).exit_code == 0
    assert runner.invoke(projects.app, ["search", "test_project", "x&actor=bob"]).exit_code == 0
    digest = "a" * 64
    assert (
        runner.invoke(
            projects.app, ["inspect", "test_project", "dataset", "prices", digest]
        ).exit_code
        == 0
    )
    assert seen == [
        ("GET", "projects"),
        ("GET", "projects/test_project?q=x%26actor%3Dbob&limit=50"),
        ("GET", "projects/test_project/objects/dataset/prices?version=" + digest),
    ]
    assert runner.invoke(projects.app, ["show", "../bob"]).exit_code != 0
    assert len(seen) == 3


def test_cli_open_authorizes_before_showing_credential_free_url(monkeypatch):
    seen = []
    monkeypatch.setattr(projects, "request", lambda *args: seen.append(args) or {})
    monkeypatch.setenv("RP_WORKSPACE_URL", "https://hub.example.com")
    monkeypatch.setattr(projects.webbrowser, "open", lambda url: seen.append(url))
    result = CliRunner().invoke(projects.app, ["open", "test_project"])
    assert result.exit_code == 0
    assert seen == [
        ("GET", "projects/test_project"),
        "https://hub.example.com/hub/projects/test_project",
    ]
    assert json.loads(result.stdout) == {"url": seen[1]}


def test_metadata_and_query_are_escaped_with_exact_internal_links():
    pytest.importorskip("jupyterhub")
    from jobs.common.projects.hub import page_html

    reference = Reference(
        kind="dataset",
        id="prices",
        version="a" * 64,
        title="<img src=x>",
        state="registered",
    )
    value = Page(project=example(), objects=(reference,))
    rendered = page_html(value, "synthetic_nonce", '"><script>alert(1)</script>')
    assert "<script>" not in rendered and "<img src=x>" not in rendered
    assert "&lt;script&gt;" in rendered and "&quot;&gt;" in rendered
    assert "/hub/projects/test_project/objects/dataset/prices?version=" + "a" * 64 in rendered
    assert '<style nonce="synthetic_nonce">' in rendered


@pytest.mark.parametrize("format", ["html", "pdf"])
def test_cli_report_link_is_exact_authorized_and_credential_free(monkeypatch, format):
    seen = []
    monkeypatch.setattr(projects, "request", lambda *args: seen.append(args) or {})
    monkeypatch.setenv("RP_WORKSPACE_URL", "https://hub.example.com")
    monkeypatch.setattr(projects.webbrowser, "open", lambda url: seen.append(url))
    identifier, version = "a" * 32, "b" * 64
    result = CliRunner().invoke(
        projects.app,
        [
            "open-report",
            "test_project",
            identifier,
            version,
            "--format",
            format,
        ],
    )
    assert result.exit_code == 0
    assert seen[0] == (
        "GET",
        "projects/test_project/objects/report/" + identifier + "?version=" + version,
    )
    url = json.loads(result.stdout)["url"]
    assert seen[1] == url
    assert url == (
        "https://hub.example.com/hub/projects/test_project/reports/"
        + identifier
        + "/"
        + format
        + "?version="
        + version
    )


def test_cli_denied_report_never_opens_or_prints_a_url(monkeypatch):
    from jobs.common.workspaces.models import WorkspaceError

    seen = []

    def denied(*args):
        raise WorkspaceError("request denied")

    monkeypatch.setattr(projects, "request", denied)
    monkeypatch.setattr(projects.webbrowser, "open", lambda url: seen.append(url))
    result = CliRunner().invoke(projects.app, ["open-report", "test_project", "a" * 32, "b" * 64])
    assert result.exit_code != 0 and not seen and "https://" not in result.stdout


def workspace_handoff():
    from jobs.common.projects.models import WorkspaceHandoff, WorkspaceSnapshot

    return WorkspaceHandoff(
        project=example(),
        object=Reference(
            kind="workspace",
            id="alice",
            version="a" * 64,
            title="alice workspace",
            state="stopped",
        ),
        workspace=WorkspaceSnapshot(
            username="alice",
            policy_id="workspace_v1",
            profile="core",
            resource="small",
            checkpoint_state="none",
            can_open=True,
        ),
        url="/hub/user/alice/lab",
    ).model_dump(mode="json")


def test_cli_workspace_handoff_authorizes_then_uses_a_guarded_credential_free_link(monkeypatch):
    calls = []
    monkeypatch.setenv("RP_WORKSPACE_URL", "https://hub.example.com")
    monkeypatch.setattr(
        projects, "request", lambda *args: calls.append(args) or workspace_handoff()
    )
    monkeypatch.setattr(projects.webbrowser, "open", lambda url: calls.append(url))
    result = CliRunner().invoke(projects.app, ["open-workspace", "test_project", "alice", "a" * 64])
    assert result.exit_code == 0
    endpoint = "projects/test_project/workspaces/alice/open?version=" + "a" * 64
    assert calls == [("GET", endpoint), "https://hub.example.com/hub/" + endpoint]
    assert json.loads(result.stdout) == {"url": calls[1]}


@pytest.mark.parametrize(
    "field,value",
    [
        ("url", "https://unrelated.example/token=bad"),
        ("url", "/hub/user/bob/lab"),
        ("url", "/hub/user/alice/lab?token=bad"),
        ("object.id", "bob"),
        ("object.kind", "dataset"),
        ("object.version", "b" * 64),
        ("workspace.username", "bob"),
        ("workspace.can_open", False),
        ("project.id", "other"),
        ("project.environment", "prod"),
    ],
)
def test_cli_rejects_mismatched_workspace_targets_without_opening(monkeypatch, field, value):
    response = workspace_handoff()
    target = response
    parts = field.split(".")
    for part in parts[:-1]:
        target = target[part]
    target[parts[-1]] = value
    calls = []
    monkeypatch.setenv("RP_WORKSPACE_URL", "https://hub.example.com")
    monkeypatch.setattr(projects, "request", lambda *_: response)
    monkeypatch.setattr(projects.webbrowser, "open", lambda url: calls.append(url))
    result = CliRunner().invoke(projects.app, ["open-workspace", "test_project", "alice", "a" * 64])
    assert result.exit_code != 0 and not calls and "https://" not in result.stdout


def dashboard_handoff():
    from jobs.common.projects.dashboards import viewer_path
    from jobs.common.projects.models import DashboardHandoff, DashboardSnapshot

    snapshot = DashboardSnapshot(
        app="demo",
        release="a" * 32,
        release_sha256="c" * 64,
        generation=1,
        viewer_state="stopped",
        data_disclosure="Approved synthetic data",
        state_notice="Session state resets on reconnect or deployment.",
    )
    return DashboardHandoff(
        project=example(),
        object=Reference(
            kind="dashboard", id="a" * 32, version="b" * 64, title="demo", state="active"
        ),
        dashboard=snapshot,
        url=viewer_path(snapshot),
    ).model_dump(mode="json")


def test_cli_dashboard_handoff_and_independent_kind_filter(monkeypatch):
    calls = []
    monkeypatch.setenv("RP_WORKSPACE_URL", "https://hub.example.com")
    monkeypatch.setattr(
        projects, "request", lambda *args: calls.append(args) or dashboard_handoff()
    )
    monkeypatch.setattr(projects.webbrowser, "open", lambda url: calls.append(url))
    runner = CliRunner()
    result = runner.invoke(projects.app, ["open-dashboard", "test_project", "a" * 32, "b" * 64])
    assert result.exit_code == 0, result.exception
    endpoint = "projects/test_project/dashboards/" + "a" * 32 + "/open?version=" + "b" * 64
    assert calls == [("GET", endpoint), "https://hub.example.com/hub/" + endpoint]
    result = runner.invoke(projects.app, ["search", "test_project", "demo", "--kind", "dashboard"])
    assert result.exit_code == 0
    assert calls[-1] == ("GET", "projects/test_project?q=demo&limit=50&kind=dashboard")


@pytest.mark.parametrize(
    "field,value",
    [
        ("url", "https://other.example/"),
        ("url", "/hub/dashboards/demo"),
        ("object.id", "c" * 32),
        ("object.kind", "dataset"),
        ("object.version", "c" * 64),
        ("dashboard.release", "c" * 32),
        ("dashboard.generation", 2),
        ("dashboard.release_sha256", "d" * 64),
        ("project.id", "other"),
    ],
)
def test_cli_rejects_dashboard_handoff_substitution(monkeypatch, field, value):
    response = dashboard_handoff()
    target = response
    parts = field.split(".")
    for part in parts[:-1]:
        target = target[part]
    target[parts[-1]] = value
    calls = []
    monkeypatch.setattr(projects, "request", lambda *_: response)
    monkeypatch.setattr(projects.webbrowser, "open", lambda url: calls.append(url))
    result = CliRunner().invoke(
        projects.app, ["open-dashboard", "test_project", "a" * 32, "b" * 64]
    )
    assert result.exit_code != 0 and not calls and "https://" not in result.stdout


@pytest.mark.parametrize("mismatch", [False, True])
def test_cli_document_opens_only_a_matching_guarded_source_link(monkeypatch, mismatch):
    from jobs.common.projects.models import DocumentSnapshot, ObjectPage

    calls = []
    reference = Reference(
        kind="document", id="a" * 32, version="b" * 64, title="study.ipynb", state="registered"
    )
    response = ObjectPage(
        project=example(),
        object=reference,
        document=DocumentSnapshot(
            document="study",
            snapshot=("c" if mismatch else "a") * 32,
            sha256="d" * 64,
            epoch=1,
            filename="study.ipynb",
            mode="view",
        ),
    ).model_dump(mode="json")
    monkeypatch.setenv("RP_WORKSPACE_URL", "https://hub.example.com")
    monkeypatch.setattr(projects, "request", lambda *args: calls.append(args) or response)
    monkeypatch.setattr(projects.webbrowser, "open", lambda url: calls.append(url))
    result = CliRunner().invoke(projects.app, ["open-document", "test_project", "a" * 32, "b" * 64])
    if mismatch:
        assert result.exit_code != 0 and len(calls) == 1
    else:
        assert result.exit_code == 0
        url = (
            "https://hub.example.com/hub/projects/test_project/documents/"
            + "a" * 32
            + "/source?version="
            + "b" * 64
        )
        assert calls[1] == url and json.loads(result.stdout) == {"url": url}
