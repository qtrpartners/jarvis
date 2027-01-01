"""Portable client credential origin and private token boundary."""

import pytest

from ctl import workspace
from jobs.common.workspaces.models import WorkspaceError


@pytest.mark.parametrize(
    "origin",
    [
        "http://example.com",
        "https://user:pass@example.com",
        "https://example.com?token=bad",
        "https://example.com/path",
        "https://example.com#bad",
    ],
)
def test_reject_ambiguous_or_insecure_origin_before_reading_credentials(monkeypatch, origin):
    monkeypatch.setenv("RP_WORKSPACE_URL", origin)
    with pytest.raises(WorkspaceError):
        workspace.request("GET", "workspaces")


def test_private_bearer_is_sent_only_to_selected_origin_and_never_followed(monkeypatch, tmp_path):
    token = tmp_path / "token"
    token.write_text("synthetic-user-token")
    from jobs.common.private_files import secure_file

    secure_file(token)
    monkeypatch.setenv("RP_WORKSPACE_URL", "https://hub.example.com")
    monkeypatch.setenv("RP_WORKSPACE_TOKEN_FILE", str(token))
    seen = []

    def request(method, url, **kwargs):
        seen.append((method, url, kwargs))
        import httpx

        return httpx.Response(302, headers={"location": "https://unrelated.example"})

    monkeypatch.setattr(workspace.httpx, "request", request)
    with pytest.raises(WorkspaceError, match="denied"):
        workspace.request("GET", "workspaces")
    assert len(seen) == 1 and seen[0][1] == "https://hub.example.com/hub/api/workspaces"
    assert seen[0][2]["follow_redirects"] is False
    assert seen[0][2]["trust_env"] is True  # Existing environment-configured client behavior.
    assert seen[0][2]["headers"] == {"Authorization": "token synthetic-user-token"}
    linked = tmp_path / "linked"
    try:
        linked.symlink_to(token)
    except OSError:
        # Non-admin Windows may disallow creation; native ACL tests still apply.
        return
    monkeypatch.setenv("RP_WORKSPACE_TOKEN_FILE", str(linked))
    with pytest.raises(WorkspaceError, match="unsafe"):
        workspace.request("GET", "workspaces")


def test_published_workspace_schemas_match_strict_runtime_models():
    import json
    from pathlib import Path

    from jobs.common.workspaces.models import HubConfig, WorkspacePolicy, WorkspaceUser

    for name, model in [("hub", HubConfig), ("policy", WorkspacePolicy), ("user", WorkspaceUser)]:
        assert (
            json.loads(Path(f"schemas/workspace-{name}.v1.json").read_text())
            == model.model_json_schema()
        )
