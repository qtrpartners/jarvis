"""Conditional editing and non-replaying recovery in the trusted Linux controller."""

import hashlib
import json
import os
import platform
from contextlib import contextmanager
from dataclasses import dataclass

from psycopg.types.json import Jsonb

from jobs.common.agents.action_models import (
    AgentActionEnvelope,
    AgentActionObservation,
    AgentActionReceipt,
)
from jobs.common.agents.files import replace
from jobs.common.agents.models import Binding
from jobs.common.agents.service import checked
from jobs.common.projects.models import ProjectConflict, ProjectUnavailable
from jobs.common.workspaces import archive
from jobs.common.workspaces.storage import Homes
from jobs.common.workspaces.store import policy_hash


@dataclass(frozen=True)
class EffectResult:
    state: str
    result: dict


class EffectNotStarted(ProjectConflict):
    """A known precondition failure before any source mutation."""


class Executor:
    def __init__(self, service):
        self.service = service
        self.config, self.env = service.config, service.env

    def preflight(self, grant, kind):
        if kind == "repo.propose":
            from jobs.common.agents.repository import configuration

            configuration(self.env)
            return
        if kind == "run.submit":
            from jobs.common.agents.runs import configuration

            configuration(self.env)
            return
        if kind not in {"source.write", "kernel.execute"}:
            raise ValueError("unsupported source action")
        self.qualified()

    @staticmethod
    def qualified():
        if platform.system() != "Linux" or os.geteuid() != 0:
            raise ProjectUnavailable("source editing requires its trusted Linux controller")

    @contextmanager
    def home(self, native, binding):
        user, policy = native.user(binding.human, commit=False)
        if (user.uid, user.policy_id) != (binding.uid, binding.workspace_policy):
            raise ProjectConflict("workspace source ownership or policy changed")
        homes = Homes(self.config.root)
        with homes.locked(user, timeout=5):
            homes.inspect(user, policy.home_bytes)
            yield user, policy, homes.path(user)

    def checkpoint(self, native, binding, user, policy, home, file_path, expected):
        raw = archive.capture(home, user.username, binding.session, policy_hash(policy))
        if hashlib.sha256(archive.decode(raw, user.username)[file_path]).hexdigest() != expected:
            raise ProjectConflict("source changed before checkpoint retention")
        identifier = native.db.execute(
            "SELECT workspace_checkpoint_put(%s,%s,%s,%s)",
            (self.config.hub, user.username, binding.session, raw),
        ).fetchone()[0]
        return {
            "file_sha256": expected,
            "checkpoint_id": identifier,
            "checkpoint_sha256": hashlib.sha256(raw).hexdigest(),
        }

    def perform(self, grant, user, proposal, guard, *, digest):
        self.preflight(grant, proposal.data.kind)
        if proposal.data.kind == "kernel.execute":
            from jobs.common.agents.kernel import execute

            return execute(self.service, grant, user, proposal, guard, digest)
        if proposal.data.kind == "run.submit":
            from jobs.common.agents.runs import submit

            return submit(self.service, grant, user, proposal, guard)
        if proposal.data.kind == "repo.propose":
            from jobs.common.agents.repository import propose

            return propose(self.service, grant, user, proposal, guard)
        started = False
        try:
            with self.service.registry() as native:
                current = checked(
                    type(grant),
                    native.db.execute(
                        "SELECT agent_edit_fence(%s,%s,%s)",
                        (self.config.hub, digest, proposal.id),
                    ).fetchone()[0],
                )
                if current.binding != grant.binding:
                    raise ProjectConflict("source binding changed")
                with self.home(native, grant.binding) as (owner, policy, home):
                    guard()
                    started = True
                    try:
                        changed = replace(
                            home,
                            proposal.data.path,
                            proposal.data.expected_sha256,
                            proposal.data.content.encode(),
                            owner.uid,
                        )
                    except (ProjectConflict, ProjectUnavailable) as error:
                        raise EffectNotStarted("observed source precondition changed") from error
                    result = self.checkpoint(
                        native, grant.binding, owner, policy, home, proposal.data.path, changed
                    )
                    native.db.execute(
                        "SELECT agent_action_finish(%s,%s,%s,'complete',%s)",
                        (self.config.hub, digest, proposal.id, Jsonb(result)),
                    ).fetchone()
                    native.db.commit()
                    return result
        except EffectNotStarted:
            raise
        except Exception as error:
            if not started:
                raise EffectNotStarted("source effect preconditions unavailable") from error
            raise

    def recover(self, actor, project, identifier, request_sha256, *, observed=None):
        self.qualified()
        with self.service.registry() as native:
            self.service.projects._project(native, actor, project)
            row = native.db.execute(
                "SELECT agent_recovery_fence(%s,%s,%s,%s,%s)",
                (self.config.hub, actor, project, identifier, request_sha256),
            ).fetchone()[0]
            binding = checked(Binding, row["binding"])
            raw = bytes.fromhex(row["payload"]) if row["payload"] else b""
            if not raw or len(raw) > 128000 or hashlib.sha256(raw).hexdigest() != request_sha256:
                raise ProjectUnavailable("retained source intent unavailable for recovery")
            proposal = checked(AgentActionEnvelope, json.loads(raw))
            if (proposal.id, proposal.hub, proposal.project, proposal.human) != (
                identifier,
                self.config.hub,
                project,
                actor,
            ):
                raise ProjectUnavailable("retained source intent context changed")
            with self.home(native, binding) as (user, policy, home):
                current = archive.capture(home, user.username, binding.session, policy_hash(policy))
                actual = hashlib.sha256(
                    archive.decode(current, user.username)[proposal.data.path]
                ).hexdigest()
                latest = native.db.execute(
                    "SELECT c.id,c.sha256 FROM workspace_checkpoint c "
                    "WHERE c.hub=%s AND c.username=%s "
                    "ORDER BY c.created_at DESC,c.id DESC LIMIT 1",
                    (self.config.hub, actor),
                ).fetchone()
                if observed is None:
                    return AgentActionObservation(
                        receipt=checked(AgentActionReceipt, row["receipt"]),
                        observed_sha256=actual,
                        checkpoint_id=latest[0] if latest else None,
                        checkpoint_sha256=latest[1] if latest else None,
                    )
                if observed != actual:
                    raise ProjectConflict("observed recovery source changed; inspect again")
                # Checkpoint the actual state; never replay or reverse the proposed write.
                result = self.checkpoint(
                    native, binding, user, policy, home, proposal.data.path, actual
                )
                completed = actual == hashlib.sha256(proposal.data.content.encode()).hexdigest()
                result["code"] = (
                    "human_confirmed_edit" if completed else "human_confirmed_other_source"
                )
                result_row = native.db.execute(
                    "SELECT agent_action_resolve(%s,%s,%s,%s,%s,%s,%s)",
                    (
                        self.config.hub,
                        actor,
                        project,
                        identifier,
                        request_sha256,
                        "complete" if completed else "failed",
                        Jsonb(result),
                    ),
                ).fetchone()[0]
                native.db.commit()
                return checked(AgentActionReceipt, result_row)
