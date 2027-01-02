import base64
import hashlib
import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from jobs.common.agents import admin
from jobs.common.agents.action_models import (
    AgentActionApproval,
    AgentActionPrepare,
    AgentFileEdit,
)
from jobs.common.agents.actions import Actions
from jobs.common.data_access.contracts import canonical_json
from jobs.common.projects.models import ProjectConflict, ProjectError
from jobs.common.workspaces import archive
from jobs.common.workspaces.models import WorkspaceError
from jobs.common.workspaces.store import Registry
from tests.test_agents.test_native import connect

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


class Effect:
    def __init__(self, fixture, fail=False):
        self.fixture = fixture
        self.calls = 0
        self.fail = fail

    def preflight(self, grant, kind):
        assert kind == "source.write"

    def perform(self, grant, user, proposal, guard, *, digest):
        guard()
        self.calls += 1
        time.sleep(0.1)
        if self.fail:
            raise RuntimeError("synthetic lost provider response")
        f = self.fixture
        body = proposal.data.content.encode()
        raw = json.loads(f["source"])
        raw["files"][proposal.data.path] = {
            "sha256": hashlib.sha256(body).hexdigest(),
            "body": base64.b64encode(body).decode(),
        }
        raw = canonical_json(raw)
        with Registry(f["config"], f["controller_env"]) as native:
            checkpoint = native.checkpoint("alice", grant.binding.session, raw)
        return {
            "file_sha256": hashlib.sha256(body).hexdigest(),
            "checkpoint_id": checkpoint,
            "checkpoint_sha256": hashlib.sha256(raw).hexdigest(),
        }


def prepared(f, *, fail=False, evidence=()):
    f["owner"].execute("UPDATE workspace_session SET status='stopped'")
    policy = f["policy"].model_copy(
        update={
            "id": "synthetic_edit",
            "adapter_version": "1.1.0",
            "capabilities": ("inspect.context", "inspect.source", "source.write"),
            "retention_policy": "active_v1",
            "evidence": evidence,
        }
    )
    admin.policy(f["owner"], policy)
    f["owner"].commit()
    token, _, grant = connect(f, policy=policy)
    source = archive.decode(f["source"], "alice")["study.py"]
    request = AgentActionPrepare(
        id=uuid.uuid4().hex,
        binding_version=grant.binding.version,
        data=AgentFileEdit(
            path="study.py",
            expected_sha256=hashlib.sha256(source).hexdigest(),
            content="# Synthetic proposed edit.\nanswer = 43\n",
        ),
    )
    effect = Effect(f, fail)
    service = Actions(f["service"], executor=effect)
    try:
        receipt = service.prepare(token, request)
    except ProjectError as error:
        cause = error.__context__
        if getattr(cause, "diag", None):
            raise AssertionError(cause.diag.message_primary) from None
        raise
    return token, request, receipt, effect, service


def test_retained_exact_proposal_requires_current_human_approval_before_any_effect(agents):
    f = agents
    token, request, receipt, effect, actions = prepared(f)
    assert receipt.state == "proposed" and effect.calls == 0
    with pytest.raises(ProjectError):
        actions.perform(token, receipt.id)
    with pytest.raises(ProjectError):
        actions.human("bob", "test_project", receipt.id)
    viewed = actions.human("alice", "test_project", receipt.id)
    assert viewed.proposal.data.content == request.data.content
    with pytest.raises(ProjectConflict):
        actions.approve(
            "alice", "test_project", receipt.id, AgentActionApproval(request_sha256="a" * 64)
        )
    approved = actions.approve(
        "alice",
        "test_project",
        receipt.id,
        AgentActionApproval(request_sha256=receipt.request_sha256),
    )
    assert approved.state == "approved" and approved.approved_by == "alice"
    complete = actions.perform(token, receipt.id)
    assert complete.state == "complete" and effect.calls == 1
    with pytest.raises(ProjectError):
        actions.perform(token, receipt.id)
    assert effect.calls == 1
    assert actions.human("alice", "test_project", receipt.id).receipt == complete
    assert f["owner"].execute(
        "SELECT count(*) FROM publication_record WHERE kind='agent'"
    ).fetchone() == (1,)


def test_concurrent_effect_claims_execute_once_and_uncertain_retries_never_resubmit(agents):
    f = agents
    token, request, receipt, effect, actions = prepared(f, fail=True)
    actions.approve(
        "alice",
        "test_project",
        receipt.id,
        AgentActionApproval(request_sha256=receipt.request_sha256),
    )
    with ThreadPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(lambda _: actions.perform(token, receipt.id), range(2)))
    assert effect.calls == 1
    assert all(r.state in {"running", "uncertain"} for r in result)
    assert actions.perform(token, receipt.id).state == "uncertain" and effect.calls == 1
    # Even disabling the route flag cannot silently resume an unresolved write.
    with (
        Registry(
            f["config"].model_copy(update={"agent_bridge": False}), f["controller_env"]
        ) as native,
        pytest.raises(WorkspaceError, match="reconciliation"),
    ):
        native.claim("alice")
    raw = str(f["owner"].execute("SELECT to_jsonb(e) FROM agent_event e").fetchall())
    assert request.data.content not in raw and token not in raw


def test_proposals_cannot_change_under_an_operation_id_or_use_a_read_only_grant(agents):
    f = agents
    token, request, receipt, effect, actions = prepared(f)
    changed = request.model_copy(
        update={
            "data": request.data.model_copy(update={"content": "# Different synthetic edit\n"}),
        }
    )
    with pytest.raises(ProjectConflict):
        actions.prepare(token, changed)
    readonly, _, grant = connect(f)
    with pytest.raises(ProjectError):
        actions.prepare(readonly, request.model_copy(update={"id": uuid.uuid4().hex}))
    assert effect.calls == 0


def test_pending_proposal_hold_covers_source_and_publication_backup_cannot_omit_journal(agents):
    from jobs.common.research.models import ResearchError
    from jobs.common.research.publication_admin import snapshot

    f = agents
    token, request, receipt, effect, actions = prepared(f)
    publication = (
        f["owner"]
        .execute("SELECT publication_id FROM agent_action WHERE id=%s", (receipt.id,))
        .fetchone()[0]
    )
    assert f["owner"].execute(
        "SELECT count(*) FROM publication_hold WHERE record_id=%s AND released_at IS NULL",
        (publication,),
    ).fetchone() == (1,)
    assert f["owner"].execute(
        "SELECT count(*) FROM publication_reference WHERE parent=%s", (publication,)
    ).fetchone() == (1,)
    with pytest.raises(ResearchError, match="full environment"):
        snapshot(f["owner"], "dev", "test_project")
    rejected = actions.reject(
        "alice",
        "test_project",
        receipt.id,
        AgentActionApproval(request_sha256=receipt.request_sha256),
    )
    assert rejected.state == "failed" and effect.calls == 0
    assert f["owner"].execute(
        "SELECT count(*) FROM publication_hold WHERE record_id=%s AND released_at IS NULL",
        (publication,),
    ).fetchone() == (0,)


@pytest.mark.parametrize("change", ["revoke", "policy", "expiry", "source"])
def test_permission_or_source_changes_after_approval_never_start_an_effect(agents, change):
    f = agents
    token, request, receipt, effect, actions = prepared(f)
    actions.approve(
        "alice",
        "test_project",
        receipt.id,
        AgentActionApproval(request_sha256=receipt.request_sha256),
    )
    if change == "revoke":
        f["service"].revoke("alice", "test_project", receipt.grant)
    elif change == "policy":
        from jobs.common.agents import admin

        admin.state(f["owner"], f["config"].hub, "test_project", False)
    elif change == "expiry":
        f["owner"].execute(
            "UPDATE agent_grant SET expires_at=clock_timestamp()-interval '1 second'"
        )
    else:
        with Registry(f["config"], f["controller_env"]) as native:
            native.checkpoint("alice", f["session"]["id"], f["source"])
    f["owner"].commit()
    with pytest.raises(ProjectError):
        actions.perform(token, receipt.id)
    assert effect.calls == 0
    assert actions.human("alice", "test_project", receipt.id).receipt.state == "approved"


def test_mutation_authority_requires_exact_adapter_policy_and_never_grants_private_helpers(agents):
    from jobs.common.agents import admin

    f = agents
    bad = f["policy"].model_copy(
        update={
            "id": "bad_edit",
            "retention_policy": "active_v1",
            "capabilities": ("source.write",),
        }
    )
    with pytest.raises(ValueError):
        admin.policy(f["owner"], bad)
    for name, signature in [
        ("agent_action_approve", "text,text,text,text,text"),
        ("agent_recovery_fence", "text,text,text,text,text"),
    ]:
        assert f["owner"].execute(
            "SELECT has_function_privilege(%s,%s,'EXECUTE')",
            (f["roles"]["alice"], f"{name}({signature})"),
        ).fetchone() == (False,)
    for name, signature in [
        ("agent_source_lock", "text,text"),
        ("agent_result", "text,text,text,jsonb"),
        ("agent_authority_lock", "text,text"),
    ]:
        assert f["owner"].execute(
            "SELECT has_function_privilege(%s,%s,'EXECUTE')",
            (f["controller_login"], f"{name}({signature})"),
        ).fetchone() == (False,)


def test_disclosure_revocation_after_approval_blocks_edit_and_hides_proposal_body(agents):
    from jobs.common.projects.models import Search
    from jobs.common.studies.models import Evidence

    f = agents
    source = f["projects"].page("alice", "test_project", Search(kind="dataset")).objects[0]
    token, request, receipt, effect, actions = prepared(
        f, evidence=(Evidence(kind="dataset", id=source.id, version=source.version),)
    )
    actions.approve(
        "alice",
        "test_project",
        receipt.id,
        AgentActionApproval(request_sha256=receipt.request_sha256),
    )
    f["owner"].execute(
        "UPDATE publication_dataset SET allow_report=FALSE WHERE login=%s", (f["roles"]["alice"],)
    )
    f["owner"].commit()
    result = actions.perform(token, receipt.id)
    assert result.state == "failed" and effect.calls == 0
    view = actions.human("alice", "test_project", receipt.id)
    assert view.receipt == result and view.proposal is None


def test_disclosure_revocation_during_human_review_hides_the_materialized_proposal(
    agents, monkeypatch
):
    from jobs.common.agents import actions as module
    from jobs.common.agents.action_models import AgentActionEnvelope
    from jobs.common.projects.models import Search
    from jobs.common.studies.models import Evidence

    f = agents
    source = f["projects"].page("alice", "test_project", Search(kind="dataset")).objects[0]
    _, _, receipt, _, actions = prepared(
        f, evidence=(Evidence(kind="dataset", id=source.id, version=source.version),)
    )
    checked = module.checked

    def revoke(model, value):
        result = checked(model, value)
        if model is AgentActionEnvelope:
            f["owner"].execute(
                "UPDATE publication_dataset SET allow_report=FALSE WHERE login=%s",
                (f["roles"]["alice"],),
            )
            f["owner"].commit()
        return result

    monkeypatch.setattr(module, "checked", revoke)
    view = actions.human("alice", "test_project", receipt.id)
    assert view.receipt.id == receipt.id and view.proposal is None
