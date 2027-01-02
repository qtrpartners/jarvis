"""Real native approval/journal plus bounded synthetic GitHub REST protocol."""

import json
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from jobs.common.agents import admin, repository
from jobs.common.agents.action_models import (
    AgentActionApproval,
    AgentActionPrepare,
    AgentRepositoryFile,
    AgentRepositoryPath,
    AgentRepositoryProposal,
    AgentRepositoryReconcile,
    AgentRepositoryScope,
)
from jobs.common.agents.actions import Actions
from jobs.common.projects.models import ProjectError
from tests.test_agents.test_native import connect

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def prepared_repository(f, monkeypatch, tmp_path, *, lost=None, retain=True, notebook=False):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    key_file = tmp_path / "synthetic-app.pem"
    key_file.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    key_file.chmod(0o600)
    profile = repository.RepositoryProfile(
        classification="synthetic",
        repository="qtrpartners/jarvis",
        repository_id=17,
        app_id=31,
        installation_id=44,
        private_key_file=key_file,
        author_name="Synthetic Agent",
        author_email="synthetic-agent@example.invalid",
    )
    profile_file = tmp_path / "repository-profiles.json"
    profile_file.write_text(
        repository.Configuration(profiles={"synthetic": profile}).model_dump_json()
    )
    profile_file.chmod(0o600)
    f["service"].env["RP_AGENT_REPOSITORY_PROFILES_FILE"] = str(profile_file)
    path = "study.ipynb" if notebook else "study.py"
    old_blob = repository.blob("# Old synthetic source\n")
    scope = AgentRepositoryScope(
        repository=profile.repository,
        github_login="synthetic-alice",
        profile="synthetic",
        profile_sha256=repository.profile_hash(profile),
        base_commit="a" * 40,
        paths=(AgentRepositoryPath(path=path, source_path=path, blob_sha=old_blob),),
    )
    policy = f["policy"].model_copy(
        update={
            "id": "synthetic_repository",
            "adapter_version": "1.4.0",
            "capabilities": ("inspect.context", "inspect.source", "repo.propose"),
            "repository": scope,
            "retention_policy": "active_v1",
        }
    )
    admin.policy(f["owner"], policy)
    f["owner"].commit()
    token, _, grant = connect(f, policy=policy)
    source = f["service"].source(token, path)
    request = AgentActionPrepare(
        id=uuid.uuid4().hex,
        binding_version=grant.binding.version,
        data=AgentRepositoryProposal(
            repository=profile.repository,
            base_commit=scope.base_commit,
            title="Retain synthetic source",
            description="Synthetic fixture only.",
            files=(
                AgentRepositoryFile(
                    path=path,
                    source_path=path,
                    blob_sha=old_blob,
                    source_sha256=source.source_sha256,
                    content=source.content,
                ),
            ),
        ),
    )
    actions = Actions(f["service"])
    receipt = actions.prepare(token, request) if retain else None
    observed = SimpleNamespace(
        writes=[],
        calls=0,
        requests=[],
        branch=None,
        draft=None,
        tree=None,
        commit=None,
        permission="write",
        base=scope.base_commit,
        revoked=0,
        expanded=False,
        bad_diff=False,
        lost=lost,
        revoke_after=None,
        token="synthetic-installation-token-private",
        extra_permissions={},
        on_effect=None,
    )
    prefix = "/repos/" + profile.repository

    def respond(value=None, status=200):
        return httpx.Response(status, stream=httpx.ByteStream(json.dumps(value or {}).encode()))

    def effect(name, request, value):
        observed.writes.append(name)
        observed.calls += 1
        if observed.on_effect:
            observed.on_effect(name)
        if observed.revoke_after == name:
            observed.permission = "read"
        if observed.lost == name:
            raise httpx.ReadTimeout("synthetic response lost", request=request)
        return respond(value, 201)

    def handle(native):
        assert native.url.host == "api.github.com" and native.url.scheme == "https"
        assert native.headers["X-GitHub-Api-Version"] == repository.VERSION
        method, route = native.method, native.url.path
        observed.requests.append((method, route))
        body = json.loads(native.content) if native.content else None
        if route.startswith("/app/installations/"):
            claims = jwt.decode(
                native.headers["Authorization"].removeprefix("Bearer "),
                key.public_key(),
                algorithms=["RS256"],
            )
            assert claims["iss"] == str(profile.app_id)
            if method == "GET":
                return respond(
                    {
                        "id": 44,
                        "app_id": 31,
                        "suspended_at": None,
                        "account": {"login": "qtrpartners"},
                    }
                )
            assert route.endswith("/access_tokens")
            assert body == {"repository_ids": [17], "permissions": repository.PERMISSIONS}
            return respond(
                {
                    "token": observed.token,
                    "permissions": repository.PERMISSIONS
                    | {"metadata": "read"}
                    | observed.extra_permissions,
                    "expires_at": (datetime.now(UTC) + timedelta(minutes=55)).isoformat(),
                },
                201,
            )
        assert native.headers["Authorization"] == "Bearer " + observed.token
        if route == "/installation/token":
            assert method == "DELETE"
            observed.revoked += 1
            return respond(status=204)
        if route == "/installation/repositories":
            return respond(
                {"total_count": 2 if observed.expanded else 1, "repositories": [{"id": 17}]}
            )
        if route == prefix:
            return respond({"id": 17, "full_name": profile.repository})
        if "/collaborators/" in route:
            return respond(
                {"permission": observed.permission, "user": {"login": scope.github_login}}
            )
        if route == prefix + "/git/ref/heads/main":
            return respond({"ref": "refs/heads/main", "object": {"sha": observed.base}})
        if route.startswith(prefix + "/git/ref/heads/jarvis-agent/"):
            return respond(
                {
                    "ref": "refs/heads/" + route.split("/heads/", 1)[1],
                    "object": {"sha": observed.branch},
                },
                200 if observed.branch else 404,
            )
        if route == prefix + "/git/commits/" + "a" * 40:
            return respond({"sha": "a" * 40, "tree": {"sha": "b" * 40}})
        if route == prefix + "/git/trees/" + "b" * 40:
            return respond(
                {
                    "sha": "b" * 40,
                    "truncated": False,
                    "tree": [{"path": path, "type": "blob", "mode": "100644", "sha": old_blob}],
                }
            )
        if method == "POST" and route == prefix + "/git/trees":
            assert body["base_tree"] == "b" * 40 and len(body["tree"]) == 1
            assert body["tree"][0]["mode"] == "100644" and body["tree"][0]["type"] == "blob"
            assert body["tree"][0]["content"] == source.content
            observed.tree = body
            return effect("tree", native, {"sha": "c" * 40})
        if method == "POST" and route == prefix + "/git/commits":
            assert body["parents"] == [scope.base_commit] and body["tree"] == "c" * 40
            observed.commit = body
            return effect("commit", native, {"sha": "d" * 40})
        if route == prefix + "/git/commits/" + "d" * 40:
            return respond(
                {
                    "sha": "d" * 40,
                    "tree": {"sha": "c" * 40},
                    "parents": [{"sha": scope.base_commit}],
                    "message": observed.commit["message"],
                    "author": observed.commit["author"],
                }
            )
        if route == prefix + "/git/trees/" + "c" * 40:
            return respond(
                {
                    "sha": "c" * 40,
                    "truncated": False,
                    "tree": [
                        {
                            "path": path,
                            "type": "blob",
                            "mode": "100644",
                            "sha": repository.blob(source.content),
                        }
                    ],
                }
            )
        if "/compare/" in route:
            return respond(
                {
                    "total_commits": 1,
                    "files": [
                        {
                            "filename": path,
                            "status": "modified",
                            "sha": "f" * 40
                            if observed.bad_diff
                            else repository.blob(source.content),
                        }
                    ],
                }
            )
        if method == "POST" and route == prefix + "/git/refs":
            assert re.fullmatch(r"refs/heads/jarvis-agent/[0-9a-f]{32}", body["ref"])
            assert body["sha"] == "d" * 40
            observed.branch = body["sha"]
            return effect("branch", native, {"ref": body["ref"], "object": {"sha": body["sha"]}})
        if method == "POST" and route == prefix + "/pulls":
            assert body["draft"] is True and body["maintainer_can_modify"] is False
            assert body["head"].startswith("jarvis-agent/") and body["base"] == "main"
            observed.draft = {
                "number": 101,
                "state": "open",
                "draft": True,
                "title": body["title"],
                "body": body["body"],
                "base": {"ref": "main", "sha": scope.base_commit, "repo": {"id": 17}},
                "head": {"ref": body["head"], "sha": "d" * 40, "repo": {"id": 17}},
            }
            return effect("draft", native, observed.draft)
        if method == "GET" and route == prefix + "/pulls/101":
            return respond(observed.draft, 200 if observed.draft else 404)
        raise AssertionError("unapproved synthetic API path or method")

    import re

    monkeypatch.setattr(
        repository,
        "transport",
        lambda: httpx.Client(
            transport=httpx.MockTransport(handle),
            trust_env=False,
            follow_redirects=False,
            headers={"X-GitHub-Api-Version": repository.VERSION},
        ),
    )
    return token, request, receipt, actions, observed, profile_file


def approve(actions, receipt):
    return actions.approve(
        "alice",
        "test_project",
        receipt.id,
        AgentActionApproval(request_sha256=receipt.request_sha256),
    )


@pytest.mark.parametrize("notebook", [False, True])
def test_exact_source_only_draft_requires_human_approval_and_never_updates_refs(
    agents, monkeypatch, tmp_path, notebook
):
    token, _, receipt, actions, provider, _ = prepared_repository(
        agents, monkeypatch, tmp_path, notebook=notebook
    )
    with pytest.raises(ProjectError):
        actions.perform(token, receipt.id)
    assert provider.writes == []
    approve(actions, receipt)
    complete = actions.perform(token, receipt.id)
    assert complete.state == "complete", complete.result
    assert complete.result["pull_request"] == 101 and complete.result["token_revoked"] is True
    assert provider.writes == ["tree", "commit", "branch", "draft"] and provider.revoked == 1
    assert actions.perform(token, receipt.id) == complete and provider.calls == 4
    assert "private_output_canary" not in json.dumps(provider.tree)
    assert all(method not in {"PATCH", "PUT"} for method, _ in provider.requests)


@pytest.mark.parametrize("lost", ["tree", "commit", "branch", "draft"])
def test_partial_unknown_repository_effect_never_replays(agents, monkeypatch, tmp_path, lost):
    token, _, receipt, actions, provider, _ = prepared_repository(
        agents, monkeypatch, tmp_path, lost=lost
    )
    approve(actions, receipt)
    result = actions.perform(token, receipt.id)
    assert result.state == "uncertain" and result.result["phase"] == lost
    writes = list(provider.writes)
    assert actions.perform(token, receipt.id) == result and provider.writes == writes
    assert provider.revoked == 1
    resolve = AgentRepositoryReconcile(request_sha256=receipt.request_sha256, pull_request=101)
    with pytest.raises(ProjectError):
        actions.resolve_repository("bob", "test_project", receipt.id, resolve)
    if lost == "draft":
        provider.bad_diff = True
        with pytest.raises(ProjectError):
            actions.resolve_repository("alice", "test_project", receipt.id, resolve)
        provider.bad_diff = False
        agents["service"].revoke("alice", "test_project", receipt.grant)
        confirmed = actions.resolve_repository("alice", "test_project", receipt.id, resolve)
        assert confirmed.state == "complete" and confirmed.result["pull_request"] == 101
    else:
        with pytest.raises(ProjectError):
            actions.resolve_repository("alice", "test_project", receipt.id, resolve)
        assert actions.human("alice", "test_project", receipt.id).receipt.state == "uncertain"
    assert provider.writes == writes


@pytest.mark.parametrize(
    "change", ["profile", "base", "collaborator", "token_scope", "grant", "source"]
)
def test_wrong_scope_permissions_or_source_denies_repository_effect(
    agents, monkeypatch, tmp_path, change
):
    f = agents
    token, request, receipt, actions, provider, profile = prepared_repository(
        f, monkeypatch, tmp_path
    )
    if change == "source":
        changed = request.model_copy(
            update={
                "id": uuid.uuid4().hex,
                "data": request.data.model_copy(
                    update={
                        "files": (
                            request.data.files[0].model_copy(
                                update={"content": "unapproved source"}
                            ),
                        )
                    }
                ),
            }
        )
        with pytest.raises(ProjectError):
            actions.prepare(token, changed)
        return
    approve(actions, receipt)
    if change == "profile":
        value = json.loads(profile.read_text())
        value["profiles"]["synthetic"]["repository_id"] = 999
        profile.write_text(json.dumps(value))
    elif change == "base":
        provider.base = "e" * 40
    elif change == "collaborator":
        provider.permission = "read"
    elif change == "token_scope":
        provider.expanded = True
    else:
        f["service"].revoke("alice", "test_project", receipt.grant)
    try:
        value = actions.perform(token, receipt.id)
    except ProjectError:
        pass
    else:
        assert value.state == "failed"
    assert provider.writes == []


def test_collaborator_revocation_between_mutations_stops_without_rollback_or_replay(
    agents, monkeypatch, tmp_path
):
    token, _, receipt, actions, provider, _ = prepared_repository(agents, monkeypatch, tmp_path)
    approve(actions, receipt)
    provider.revoke_after = "tree"
    assert actions.perform(token, receipt.id).state == "uncertain"
    assert provider.writes == ["tree"]
    assert actions.perform(token, receipt.id).state == "uncertain" and provider.writes == ["tree"]


def test_unconfigured_broker_ignores_ambient_git_credentials(agents, monkeypatch, tmp_path):
    token, _, receipt, actions, provider, _ = prepared_repository(agents, monkeypatch, tmp_path)
    approve(actions, receipt)
    monkeypatch.setenv("GH_TOKEN", "SYNTHETIC_AMBIENT_TOKEN_CANARY")
    monkeypatch.setenv("GITHUB_TOKEN", "SYNTHETIC_AMBIENT_TOKEN_CANARY")
    agents["service"].env.pop("RP_AGENT_REPOSITORY_PROFILES_FILE")
    with pytest.raises(ProjectError):
        actions.perform(token, receipt.id)
    assert provider.writes == [] and provider.requests == []


def test_expanded_token_is_revoked_before_repository_access(agents, monkeypatch, tmp_path):
    token, _, receipt, actions, provider, _ = prepared_repository(agents, monkeypatch, tmp_path)
    approve(actions, receipt)
    provider.extra_permissions = {"administration": "write"}
    assert actions.perform(token, receipt.id).state == "failed"
    assert provider.writes == [] and provider.revoked == 1
    assert ("GET", "/installation/repositories") not in provider.requests


def test_native_grant_revocation_between_mutations_stops_publication(agents, monkeypatch, tmp_path):
    f = agents
    token, _, receipt, actions, provider, _ = prepared_repository(f, monkeypatch, tmp_path)
    approve(actions, receipt)

    def revoked(stage):
        if stage == "tree":
            f["service"].revoke("alice", "test_project", receipt.grant)

    provider.on_effect = revoked
    with pytest.raises(ProjectError):
        # Current grant revocation may suppress the in-flight response; the
        # human's retained journal remains the authority for its outcome.
        actions.perform(token, receipt.id)
        actions.inspect(token, receipt.id)
    assert provider.writes == ["tree"] and provider.revoked == 1
    assert actions.human("alice", "test_project", receipt.id).receipt.state == "uncertain"
