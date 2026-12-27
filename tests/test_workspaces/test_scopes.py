"""Maintained Hub scopes govern mutations independently of server access tokens."""

from types import SimpleNamespace

import pytest


@pytest.mark.parametrize(
    "scopes,allowed",
    [
        (["self"], True),
        (["users:activity!user=alice", "access:servers!server=alice/"], False),
        (["servers!user=bob"], False),
    ],
)
def test_workspace_mutation_requires_management_of_the_authenticated_users_server(
    monkeypatch, scopes, allowed
):
    pytest.importorskip("dockerspawner")
    from jupyterhub.scopes import _expand_self_scope, parse_scopes
    from jupyterhub.user import User
    from tornado.web import HTTPError

    from jobs.common.workspaces import hub

    class Individual(User):
        name = "alice"

    current = Individual.__new__(Individual)
    expanded = _expand_self_scope("alice") if scopes == ["self"] else scopes
    handler = SimpleNamespace(
        current_user=current,
        request=SimpleNamespace(method="POST"),
        parsed_scopes=parse_scopes(expanded),
        db=None,
    )
    monkeypatch.setattr(
        hub, "BROKER", SimpleNamespace(allowed=lambda username: username == "alice")
    )
    if allowed:
        assert hub.WorkspaceHandler.actor(handler) == "alice"
    else:
        with pytest.raises(HTTPError) as error:
            hub.WorkspaceHandler.actor(handler)
        assert error.value.status_code == 403


@pytest.mark.parametrize(
    "handler_name,method,args",
    [
        ("WorkspaceHandler", "get", ()),
        ("WorkspaceHandler", "post", ()),
        ("ShareHandler", "get", ("team_notes",)),
        ("ShareHandler", "post", ("team_notes",)),
    ],
)
def test_missing_or_revoked_api_identity_is_denied_without_browser_redirect(
    handler_name, method, args
):
    pytest.importorskip("dockerspawner")
    from tornado.web import HTTPError

    from jobs.common.workspaces import hub

    handler = SimpleNamespace(current_user=None)
    with pytest.raises(HTTPError) as error:
        getattr(getattr(hub, handler_name), method)(handler, *args)
    assert error.value.status_code == 403
