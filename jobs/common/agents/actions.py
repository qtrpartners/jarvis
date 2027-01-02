"""Retained proposals with exact human approval, claim-once effects and safe receipts."""

import hashlib
import json

from psycopg.types.json import Jsonb

from jobs.common.agents.action_models import (
    AgentActionApproval,
    AgentActionEnvelope,
    AgentActionPrepare,
    AgentActionReceipt,
    AgentActionView,
    AgentFileEdit,
    AgentKernelExecution,
    AgentRepositoryProposal,
    AgentRunSubmission,
)
from jobs.common.agents.models import Policy, credential, source_path
from jobs.common.agents.service import checked, policy_hash
from jobs.common.data_access.contracts import canonical_json
from jobs.common.projects.models import (
    ProjectConflict,
    ProjectError,
    ProjectForbidden,
    ProjectUnavailable,
)


class Actions:
    def __init__(self, service, executor=None):
        self.service = service
        self.executor = executor
        self.config, self.env = service.config, service.env

    def validate(self, native, grant, user, data):
        binding, policy = grant.binding, grant.policy
        self.service._evidence(binding.human, binding.project, policy, user)
        if isinstance(data, AgentRepositoryProposal):
            from jobs.common.agents.repository import validate as validate_repository

            validate_repository(self.service, native, grant, user, data)
            return
        if isinstance(data, AgentRunSubmission):
            from jobs.common.agents.runs import validate

            validate(self.service, grant, user, data)
            return
        files = self.service._files(native, binding.human, binding, policy)
        if isinstance(data, AgentKernelExecution):
            from jobs.common.agents.kernel import approved_code

            scope = policy.kernel
            if binding.state != "running" or scope is None or data.kernel != scope.id:
                raise ProjectUnavailable("approved dedicated kernel unavailable")
            if (
                data.path not in files
                or hashlib.sha256(files[data.path]).hexdigest() != data.source_sha256
            ):
                raise ProjectConflict("approved kernel source changed")
            if approved_code(files[data.path], data.path, data.cell) != data.code:
                raise ProjectConflict("proposed code differs from the exact approved source")
            return
        if not isinstance(data, AgentFileEdit) or data.kind != "source.write":
            raise ValueError("unsupported source proposal")
        source_path(data.path)
        if data.path not in files:
            raise ProjectUnavailable("approved source unavailable")
        if hashlib.sha256(files[data.path]).hexdigest() != data.expected_sha256:
            raise ProjectConflict("observed source changed")
        if binding.state != "stopped":
            raise ProjectConflict("stop the owned workspace before proposing source edits")
        if len(data.content.encode()) > policy.max_source_bytes:
            raise ValueError("source edit exceeds its approved bound")
        if data.path.lower().endswith(".ipynb"):
            from jobs.common.collaboration.models import notebook

            normalized = notebook(data.content.encode())
            # The exact approved bytes are the bytes applied. Source-only notebook
            # proposals cannot smuggle outputs/trust flags through normalization.
            if json.loads(normalized) != json.loads(data.content):
                raise ValueError("propose a source-only notebook without outputs or trust flags")

    def prepare(self, token, request):
        request = AgentActionPrepare.model_validate(request)
        digest = hashlib.sha256(credential(token).encode()).hexdigest()
        with self.service.registry() as native:
            grant, user = self.service._guard(native, digest, request.data.kind, enter=True)
            if grant.binding.version != request.binding_version:
                raise ProjectConflict("agent binding changed")
            self.validate(native, grant, user, request.data)
            proposal = AgentActionEnvelope(
                id=request.id,
                grant=grant.id,
                hub=grant.binding.hub,
                project=grant.binding.project,
                human=grant.binding.human,
                binding_version=grant.binding.version,
                data=request.data,
            )
            raw = canonical_json(proposal.model_dump(mode="json"))
            if len(raw) > 128000:
                raise ValueError("retained proposal byte bound")
            row = native.call(
                "SELECT agent_action_prepare(%s,%s,%s,%s,%s)",
                (self.config.hub, digest, request.id, request.data.kind, raw),
            )
            return checked(AgentActionReceipt, row)

    def human(self, actor, project, identifier):
        from pydantic import TypeAdapter

        from jobs.common.agents.models import ID

        TypeAdapter(ID).validate_python(identifier)
        with self.service.registry() as native:
            _, user = self.service.projects._project(native, actor, project)
            row = native.call(
                "SELECT jsonb_build_object('receipt',receipt,'payload',encode(payload,'hex'),"
                "'policy',policy,'policy_sha256',policy_sha256) "
                "FROM agent_action_human(%s,%s,%s,%s)",
                (self.config.hub, actor, project, identifier),
            )
            policy = checked(Policy, row["policy"])
            if policy_hash(policy) != row["policy_sha256"]:
                raise ProjectError("action policy integrity unavailable")
            permitted = True
            try:
                self.service._evidence(actor, project, policy, user)
            except ProjectError:
                permitted = False
            receipt = checked(AgentActionReceipt, row["receipt"])
            proposal = None
            if permitted and row["payload"] is not None:
                raw = bytes.fromhex(row["payload"])
                if len(raw) > 128000 or hashlib.sha256(raw).hexdigest() != receipt.request_sha256:
                    raise ProjectError("action proposal integrity unavailable")
                proposal = checked(AgentActionEnvelope, json.loads(raw))
                if (proposal.id, proposal.human, proposal.project, proposal.hub) != (
                    identifier,
                    actor,
                    project,
                    self.config.hub,
                ):
                    raise ProjectError("action context integrity unavailable")
            if proposal is not None:
                try:
                    self.service._evidence(actor, project, policy, user)
                except ProjectError:
                    proposal = None
            self.service.projects._project(native, actor, project)
            return AgentActionView(receipt=receipt, proposal=proposal)

    def approve(self, actor, project, identifier, request):
        request = AgentActionApproval.model_validate(request)
        viewed = self.human(actor, project, identifier)
        if viewed.proposal is None or viewed.receipt.request_sha256 != request.request_sha256:
            raise ProjectConflict("review the exact current retained proposal before approval")
        with self.service.registry() as native:
            self.service.projects._project(native, actor, project)
            return checked(
                AgentActionReceipt,
                native.call(
                    "SELECT agent_action_approve(%s,%s,%s,%s,%s)",
                    (self.config.hub, actor, project, identifier, request.request_sha256),
                ),
            )

    def perform(self, token, identifier):
        from pydantic import TypeAdapter

        from jobs.common.agents.executor import Executor
        from jobs.common.agents.models import ID

        TypeAdapter(ID).validate_python(identifier)
        digest = hashlib.sha256(credential(token).encode()).hexdigest()
        executor = self.executor or Executor(self.service)
        with self.service.registry() as native:
            grant, user = self.service._guard(native, digest)
            observed = checked(
                AgentActionReceipt,
                native.call(
                    "SELECT agent_action_inspect(%s,%s,%s)",
                    (self.config.hub, digest, identifier),
                ),
            )
            grant, user = self.service._guard(native, digest, observed.kind, enter=True)
            if observed.state in {"running", "complete", "failed", "uncertain"}:
                return observed
            if observed.state != "approved":
                raise ProjectForbidden("current human approval required")
            # An unconfigured backend cannot consume a claim or prompt a broad
            # credential/environment fallback. Concrete side effects remain scoped.
            executor.preflight(grant, observed.kind)
            row = native.call(
                "SELECT jsonb_build_object('receipt',receipt,'payload',encode(payload,'hex'),"
                "'started',started) FROM agent_action_begin(%s,%s,%s)",
                (self.config.hub, digest, identifier),
            )
            receipt = checked(AgentActionReceipt, row["receipt"])
            if not row["started"]:
                return receipt
            raw = bytes.fromhex(row["payload"])
            if hashlib.sha256(raw).hexdigest() != receipt.request_sha256:
                raise ProjectError("action proposal integrity unavailable")
            proposal = checked(AgentActionEnvelope, json.loads(raw))
            try:
                grant, user = self.service._guard(native, digest, proposal.data.kind)
                self.validate(native, grant, user, proposal.data)
            except Exception:
                state, result = "failed", {"code": "precondition_changed"}
            else:
                from jobs.common.agents.executor import EffectNotStarted, EffectResult

                try:
                    result = executor.perform(
                        grant,
                        user,
                        proposal,
                        lambda: self.service._guard(native, digest, proposal.data.kind),
                        digest=digest,
                    )
                    if isinstance(result, EffectResult):
                        state, result = result.state, result.result
                        if state not in {"complete", "failed", "uncertain"}:
                            raise ProjectError("invalid execution outcome")
                    else:
                        state = "complete"
                except EffectNotStarted:
                    state, result = "failed", {"code": "precondition_changed"}
                except Exception:
                    state, result = "uncertain", {"code": "effect_unconfirmed"}
            row = native.call(
                "SELECT agent_action_finish(%s,%s,%s,%s,%s)",
                (self.config.hub, digest, identifier, state, Jsonb(result)),
            )
            self.service.projects._project(native, grant.binding.human, grant.binding.project)
            return checked(AgentActionReceipt, row)

    def inspect(self, token, identifier):
        from pydantic import TypeAdapter

        from jobs.common.agents.models import ID

        TypeAdapter(ID).validate_python(identifier)
        digest = hashlib.sha256(credential(token).encode()).hexdigest()
        with self.service.registry() as native:
            self.service._guard(native, digest)
            result = checked(
                AgentActionReceipt,
                native.call(
                    "SELECT agent_action_inspect(%s,%s,%s)",
                    (self.config.hub, digest, identifier),
                ),
            )
            self.service._guard(native, digest, result.kind, enter=True)
            return result

    def reject(self, actor, project, identifier, request):
        request = AgentActionApproval.model_validate(request)
        viewed = self.human(actor, project, identifier)
        if viewed.receipt.request_sha256 != request.request_sha256:
            raise ProjectConflict("source proposal changed")
        with self.service.registry() as native:
            self.service.projects._project(native, actor, project)
            return checked(
                AgentActionReceipt,
                native.call(
                    "SELECT agent_action_reject(%s,%s,%s,%s,%s)",
                    (self.config.hub, actor, project, identifier, request.request_sha256),
                ),
            )

    def observe(self, actor, project, identifier):
        from jobs.common.agents.executor import Executor

        viewed = self.human(actor, project, identifier)
        if viewed.receipt.kind != "source.write":
            raise ProjectConflict("kernel recovery requires a confirmed stopped session")
        executor = self.executor or Executor(self.service)
        return executor.recover(actor, project, identifier, viewed.receipt.request_sha256)

    def reconcile(self, actor, project, identifier, request):
        from jobs.common.agents.action_models import AgentActionReconcile
        from jobs.common.agents.executor import Executor

        request = AgentActionReconcile.model_validate(request)
        viewed = self.human(actor, project, identifier)
        if (
            viewed.receipt.kind != "source.write"
            or viewed.receipt.request_sha256 != request.request_sha256
        ):
            raise ProjectConflict("source proposal changed")
        executor = self.executor or Executor(self.service)
        return executor.recover(
            actor, project, identifier, request.request_sha256, observed=request.observed_sha256
        )

    def resolve_kernel(self, actor, project, identifier, request):
        from jobs.common.agents.action_models import AgentKernelReconcile

        request = AgentKernelReconcile.model_validate(request)
        viewed = self.human(actor, project, identifier)
        if (
            viewed.receipt.kind != "kernel.execute"
            or viewed.receipt.request_sha256 != request.request_sha256
        ):
            raise ProjectConflict("kernel operation changed")
        with self.service.registry() as native:
            self.service.projects._project(native, actor, project)
            return checked(
                AgentActionReceipt,
                native.call(
                    "SELECT agent_kernel_resolve(%s,%s,%s,%s,%s)",
                    (self.config.hub, actor, project, identifier, request.request_sha256),
                ),
            )

    def resolve_run(self, actor, project, identifier, request):
        from types import SimpleNamespace

        from jobs.common.agents.action_models import AgentRunReconcile
        from jobs.common.agents.runs import readback

        request = AgentRunReconcile.model_validate(request)
        viewed = self.human(actor, project, identifier)
        if (
            viewed.proposal is None
            or viewed.receipt.kind != "run.submit"
            or viewed.receipt.request_sha256 != request.request_sha256
        ):
            raise ProjectConflict("exact retained run proposal unavailable")
        with self.service.registry() as native:
            _, user = self.service.projects._project(native, actor, project)
            row = native.call(
                "SELECT jsonb_build_object('policy',policy,'sha256',policy_sha256) "
                "FROM agent_action_human(%s,%s,%s,%s)",
                (self.config.hub, actor, project, identifier),
            )
            policy = checked(Policy, row["policy"])
            if policy_hash(policy) != row["sha256"]:
                raise ProjectError("retained run policy integrity unavailable")
            # Human reconciliation survives expiry/workspace replacement. It
            # uses current native human rights, never an old agent credential.
            scope = SimpleNamespace(
                policy=policy,
                binding=SimpleNamespace(
                    environment=policy.environment,
                    project=policy.project,
                ),
            )
            details = readback(self.service, scope, user, viewed.proposal, request.execution)
            self.service._evidence(actor, project, policy, user)
            self.service.projects._project(native, actor, project)
            return checked(
                AgentActionReceipt,
                native.call(
                    "SELECT agent_run_resolve(%s,%s,%s,%s,%s,%s)",
                    (
                        self.config.hub,
                        actor,
                        project,
                        identifier,
                        request.request_sha256,
                        Jsonb(details),
                    ),
                ),
            )

    def resolve_repository(self, actor, project, identifier, request):
        from types import SimpleNamespace

        from jobs.common.agents.action_models import AgentRepositoryReconcile
        from jobs.common.agents.models import Binding
        from jobs.common.agents.repository import readback, validate

        request = AgentRepositoryReconcile.model_validate(request)
        viewed = self.human(actor, project, identifier)
        if (
            viewed.proposal is None
            or viewed.receipt.kind != "repo.propose"
            or viewed.receipt.request_sha256 != request.request_sha256
        ):
            raise ProjectConflict("exact retained repository proposal unavailable")
        with self.service.registry() as native:
            _, user = self.service.projects._project(native, actor, project)
            row = native.call(
                "SELECT agent_repository_recovery(%s,%s,%s,%s,%s)",
                (self.config.hub, actor, project, identifier, request.request_sha256),
            )
            policy = checked(Policy, row["policy"])
            if policy_hash(policy) != row["policy_sha256"]:
                raise ProjectError("retained repository policy integrity unavailable")
            scope = SimpleNamespace(policy=policy, binding=checked(Binding, row["binding"]))
            validate(self.service, native, scope, user, viewed.proposal.data)
            details = readback(self.service, scope, user, viewed.proposal, request.pull_request)
            self.service._evidence(actor, project, policy, user)
            self.service.projects._project(native, actor, project)
            return checked(
                AgentActionReceipt,
                native.call(
                    "SELECT agent_repository_resolve(%s,%s,%s,%s,%s,%s)",
                    (
                        self.config.hub,
                        actor,
                        project,
                        identifier,
                        request.request_sha256,
                        Jsonb(details),
                    ),
                ),
            )
