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
