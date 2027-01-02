"""Native exact kernel approval/receipts; synthetic provider only in this file."""

import hashlib
import uuid

import pytest

from jobs.common.agents import admin
from jobs.common.agents.action_models import (
    AgentActionApproval,
    AgentActionPrepare,
    AgentKernelExecution,
    AgentKernelScope,
)
from jobs.common.agents.actions import Actions
from jobs.common.agents.executor import EffectResult
from jobs.common.projects.models import ProjectError
from tests.test_agents.test_native import connect

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


class KernelEffect:
    calls = 0

    def preflight(self, grant, kind):
        assert kind == "kernel.execute"

    def perform(self, grant, user, proposal, guard, *, digest):
        guard()
        self.calls += 1
        return EffectResult(
            "complete",
            {
                "kernel": proposal.data.kernel,
                "execution_id": "synthetic_execution_1",
                "output_sha256": hashlib.sha256(b"synthetic").hexdigest(),
            },
        )


def prepared_kernel(f):
    scope = AgentKernelScope(
        id=str(uuid.uuid4()), dedicated_workspace=True, stop_on_unconfirmed_cancel=True
    )
    policy = f["policy"].model_copy(
        update={
            "id": "synthetic_kernel",
            "adapter_version": "1.2.0",
            "kernel": scope,
            "retention_policy": "active_v1",
            "capabilities": ("inspect.context", "inspect.source", "kernel.execute"),
        }
    )
    admin.policy(f["owner"], policy)
    f["owner"].commit()
    token, _, grant = connect(f, policy=policy)
    source = f["service"].source(token, "study.py")
    request = AgentActionPrepare(
        id=uuid.uuid4().hex,
        binding_version=grant.binding.version,
        data=AgentKernelExecution(
            path="study.py",
            source_sha256=source.source_sha256,
            code=source.content,
            kernel=scope.id,
            seconds=1,
        ),
    )
    effect = KernelEffect()
    actions = Actions(f["service"], executor=effect)
    receipt = actions.prepare(token, request)
    return token, request, receipt, effect, actions


def test_kernel_requires_exact_current_human_approval_and_claims_once(agents):
    f = agents
    token, request, receipt, effect, actions = prepared_kernel(f)
    with pytest.raises(ProjectError):
        actions.perform(token, receipt.id)
    actions.approve(
        "alice",
        "test_project",
        receipt.id,
        AgentActionApproval(request_sha256=receipt.request_sha256),
    )
    complete = actions.perform(token, receipt.id)
    assert complete.state == "complete" and effect.calls == 1
    assert complete.result["kernel"] == request.data.kernel
    assert actions.perform(token, receipt.id) == complete and effect.calls == 1
    assert actions.inspect(token, receipt.id) == complete


@pytest.mark.parametrize(
    "field,value",
    [
        ("code", "# Unapproved synthetic code\n"),
        ("kernel", "00000000-0000-0000-0000-000000000000"),
        ("source_sha256", "a" * 64),
    ],
)
def test_wrong_code_kernel_or_source_cannot_be_proposed(agents, field, value):
    token, request, receipt, effect, actions = prepared_kernel(agents)
    changed = request.model_copy(
        update={"id": uuid.uuid4().hex, "data": request.data.model_copy(update={field: value})}
    )
    with pytest.raises((ProjectError, ValueError)):
        actions.prepare(token, changed)
    assert effect.calls == 0


def test_kernel_grant_revocation_after_approval_prevents_execution(agents):
    f = agents
    token, request, receipt, effect, actions = prepared_kernel(f)
    actions.approve(
        "alice",
        "test_project",
        receipt.id,
        AgentActionApproval(request_sha256=receipt.request_sha256),
    )
    f["service"].revoke("alice", "test_project", receipt.grant)
    with pytest.raises(ProjectError):
        actions.perform(token, receipt.id)
    assert effect.calls == 0


def test_unknown_kernel_never_replays_and_requires_stopped_human_resolution(agents):
    from jobs.common.agents.action_models import AgentKernelReconcile

    f = agents
    token, request, receipt, effect, actions = prepared_kernel(f)

    def unknown(*_args, **_kwargs):
        effect.calls += 1
        return EffectResult("uncertain", {"code": "synthetic_response_lost"})

    effect.perform = unknown
    approval = AgentActionApproval(request_sha256=receipt.request_sha256)
    actions.approve("alice", "test_project", receipt.id, approval)
    result = actions.perform(token, receipt.id)
    assert result.state == "uncertain"
    assert actions.perform(token, receipt.id) == result and effect.calls == 1
    confirmation = AgentKernelReconcile(
        request_sha256=receipt.request_sha256, confirm_stopped_session=True
    )
    with pytest.raises(ProjectError):
        actions.resolve_kernel("alice", "test_project", receipt.id, confirmation)
    assert f["owner"].execute(
        "SELECT count(*) FROM publication_hold WHERE ticket=%s AND released_at IS NULL",
        ("agent_pending_" + receipt.id,),
    ).fetchone() == (1,)
    f["owner"].commit()
    second = actions.prepare(token, request.model_copy(update={"id": uuid.uuid4().hex}))
    actions.approve(
        "alice",
        "test_project",
        second.id,
        AgentActionApproval(request_sha256=second.request_sha256),
    )
    with pytest.raises(ProjectError):
        actions.perform(token, second.id)
    assert effect.calls == 1
    with f["service"].registry() as native:
        native.update(f["session"]["id"], status="stopped")
    with pytest.raises(ProjectError):
        actions.resolve_kernel("bob", "test_project", receipt.id, confirmation)
    resolved = actions.resolve_kernel("alice", "test_project", receipt.id, confirmation)
    assert resolved.state == "failed" and effect.calls == 1
    assert f["owner"].execute(
        "SELECT count(*) FROM publication_hold WHERE ticket=%s AND released_at IS NULL",
        ("agent_pending_" + receipt.id,),
    ).fetchone() == (0,)
    f["owner"].commit()


def test_editing_policy_wire_shape_and_upgrade_precondition(agents):
    f = agents
    policy = f["policy"].model_copy(
        update={
            "adapter_version": "1.1.0",
            "id": "editing_compatibility",
            "capabilities": ("inspect.context", "source.write"),
            "retention_policy": "active_v1",
        }
    )
    assert "kernel" not in policy.model_dump(mode="json")
    f["owner"].execute("DROP FUNCTION agent_kernel_resolve(text,text,text,text,text)")
    admin.controller(f["owner"], f["controller_login"])
    admin.policy(f["owner"], policy)
    f["owner"].commit()
    with pytest.raises(ProjectError, match="migration required"):
        prepared_kernel(f)
