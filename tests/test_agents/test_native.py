import hashlib
import secrets
import uuid
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from jobs.common.agents import admin
from jobs.common.agents.models import Mint
from jobs.common.agents.store import Registry
from jobs.common.projects import admin as projects_admin
from jobs.common.projects.models import ProjectCapacity, ProjectConflict, ProjectError

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def connect(f, *, policy=None):
    identifier = uuid.uuid4().hex
    token = "jarvis-agent-v1." + identifier + "." + secrets.token_urlsafe(32)
    options = f["service"].options("alice", "test_project")
    request = Mint(
        id=identifier,
        policy=(policy or f["policy"]).id,
        binding_version=options.binding.version,
        token_sha256=hashlib.sha256(token.encode()).hexdigest(),
    )
    grant = f["service"].grant("alice", "test_project", request)
    return token, request, grant


def test_native_private_source_exact_context_and_output_stripping(agents):
    f = agents
    token, request, grant = connect(f)
    context = f["service"].context(token)
    assert context.grant.binding == grant.binding
    assert context.source == ("study.py", "study.ipynb")
    source = f["service"].source(token, "study.py")
    assert "answer = 42" in source.content
    assert source.source_sha256 == source.view_sha256
    notebook = f["service"].source(token, "study.ipynb")
    assert "answer = 42" in notebook.content and notebook.view == "notebook_source"
    assert "private_output_canary" not in notebook.content
    assert "private_metadata_canary" not in notebook.content
    assert "private_cell_canary" not in notebook.content
    assert notebook.source_sha256 != notebook.view_sha256
    assert f["service"].grant("alice", "test_project", request).id == grant.id
    with pytest.raises(ProjectError):
        f["service"].options("bob", "test_project")
    with pytest.raises(ProjectError):
        f["service"].revoke("bob", "test_project", grant.id)
    assert token not in context.model_dump_json()


@pytest.mark.parametrize(
    "change",
    [
        "project",
        "user",
        "identity",
        "policy",
        "epoch",
        "session",
        "source",
        "expiry",
        "revoke",
    ],
)
def test_current_authority_changes_deny_old_agent_on_every_read(agents, change):
    f = agents
    token, request, grant = connect(f)
    assert f["service"].context(token)
    if change == "project":
        projects_admin.define(
            f["owner"],
            f["definition"].model_copy(update={"enabled": False}),
            2,
        )
    elif change == "user":
        f["owner"].execute(
            "UPDATE workspace_user SET enabled=FALSE,revoked_at=clock_timestamp() "
            "WHERE username='alice'"
        )
    elif change == "identity":
        f["owner"].execute(
            "UPDATE research_identity SET enabled=FALSE WHERE login=%s", (f["roles"]["alice"],)
        )
    elif change == "policy":
        admin.state(f["owner"], f["config"].hub, "test_project", False, f["policy"].id)
    elif change == "epoch":
        admin.state(f["owner"], f["config"].hub, "test_project", True)
    elif change == "session":
        f["owner"].execute("UPDATE workspace_session SET status='revoked'")
    elif change == "source":
        f["owner"].execute(
            "UPDATE publication_record SET payload=NULL,purged_at=clock_timestamp() "
            "WHERE id=(SELECT publication_id FROM workspace_checkpoint WHERE id=%s)",
            (f["checkpoint"],),
        )
    elif change == "expiry":
        f["owner"].execute(
            "UPDATE agent_grant SET expires_at=clock_timestamp()-interval '1 second'"
        )
    else:
        f["service"].revoke("alice", "test_project", grant.id)
    f["owner"].commit()
    for operation in (
        lambda: f["service"].context(token),
        lambda: f["service"].source(token, "study.py"),
        lambda: f["service"].grant("alice", "test_project", request),
    ):
        with pytest.raises(ProjectError):
            operation()


def test_disable_reenable_never_revives_a_previous_token(agents):
    f = agents
    token, _, _ = connect(f)
    admin.state(f["owner"], f["config"].hub, "test_project", False, f["policy"].id)
    admin.state(f["owner"], f["config"].hub, "test_project", True, f["policy"].id)
    f["owner"].commit()
    with pytest.raises(ProjectError):
        f["service"].context(token)
    replacement, _, _ = connect(f)
    assert f["service"].context(replacement)


def test_native_call_budget_is_atomic_and_tokens_do_not_grant_hub_or_sql_authority(agents):
    f = agents
    policy = f["policy"].model_copy(update={"id": "one_call", "max_calls": 1})
    admin.policy(f["owner"], policy)
    f["owner"].commit()
    token, _, _ = connect(f, policy=policy)

    def read(_):
        try:
            f["service"].context(token)
            return "allowed"
        except ProjectCapacity:
            return "bounded"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(read, range(2))) == ["allowed", "bounded"]
    with Registry(f["config"], f["controller_env"]) as native:
        for statement in ("SELECT * FROM agent_grant", "UPDATE agent_grant SET revoked=FALSE"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                native.db.execute(statement)
            native.db.rollback()
    assert f["owner"].execute(
        "SELECT has_function_privilege(%s,'agent_current(text,text,text)','EXECUTE')",
        (f["roles"]["alice"],),
    ).fetchone() == (False,)


def test_changed_retry_conflicts_and_policy_tampering_fails_closed(agents):
    f = agents
    token, request, _ = connect(f)
    with pytest.raises(ProjectConflict):
        f["service"].grant(
            "alice",
            "test_project",
            request.model_copy(update={"seconds": 60}),
        )
    f["owner"].execute("UPDATE agent_policy SET body=jsonb_set(body,'{paths}','[\"other.py\"]')")
    f["owner"].commit()
    with pytest.raises(ProjectError):
        f["service"].source(token, "study.py")


def test_concurrent_human_issuance_cannot_exceed_the_active_grant_bound(agents):
    f = agents

    def mint(_):
        try:
            return connect(f)[2].id
        except ProjectCapacity:
            return None

    with ThreadPoolExecutor(max_workers=6) as pool:
        issued = list(pool.map(mint, range(6)))
    assert sum(value is not None for value in issued) == 4
    assert f["owner"].execute(
        "SELECT count(*) FROM agent_grant WHERE NOT revoked AND expires_at>clock_timestamp()"
    ).fetchone() == (4,)


@pytest.mark.parametrize("workspace", ["full_inventory"], indirect=True)
def test_inspection_accepts_bounded_full_runtime_profile_inventory(agents):
    f = agents
    token, _, grant = connect(f)
    assert len(grant.binding.model_dump_json().encode()) > 8000
    assert grant.binding.profile == f["workspace_policy"].profile
    assert f["service"].context(token).grant.binding == grant.binding


def test_case_variant_notebooks_are_also_source_only(agents):
    import json

    from jobs.common.agents.models import Checkpoint
    from jobs.common.data_access.contracts import canonical_json
    from jobs.common.workspaces.store import Registry as WorkspaceRegistry

    f = agents
    value = json.loads(f["source"])
    value["files"]["study.IPYNB"] = value["files"].pop("study.ipynb")
    raw = canonical_json(value)
    with WorkspaceRegistry(f["config"], f["controller_env"]) as native:
        checkpoint = native.checkpoint("alice", f["session"]["id"], raw)
    policy = f["policy"].model_copy(
        update={
            "id": "synthetic_case_notebook",
            "checkpoints": (Checkpoint(id=checkpoint, version=hashlib.sha256(raw).hexdigest()),),
            "paths": ("study.py", "study.IPYNB"),
        }
    )
    admin.policy(f["owner"], policy)
    f["owner"].commit()
    token, _, _ = connect(f, policy=policy)
    source = f["service"].source(token, "study.IPYNB")
    assert source.view == "notebook_source"
    assert "private_output_canary" not in source.content
    assert "private_metadata_canary" not in source.content
    assert "private_cell_canary" not in source.content
