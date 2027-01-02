"""Scoped trusted Hub controller; owner facts are never writable by a notebook."""

from __future__ import annotations

import hashlib
import uuid
from datetime import timedelta
from threading import get_ident

from jobs.common.data_access import deadline
from jobs.common.data_access.contracts import canonical_json
from jobs.common.data_access.incremental import StateStore
from jobs.common.workspaces.models import (
    HubConfig,
    WorkspaceConcurrencyError,
    WorkspaceError,
    WorkspacePolicy,
    WorkspaceUser,
)

TABLES = (
    "workspace_controller",
    "workspace_policy",
    "workspace_user",
    "workspace_operator",
    "workspace_session",
    "workspace_checkpoint",
    "workspace_share",
    "workspace_share_grant",
    "workspace_event",
)
LIVE = ("starting", "running", "stopping")


class Registry:
    def __init__(self, config: HubConfig, env: dict[str, str]):
        self.config, self.env = config, env

    def __enter__(self):
        self._owner_thread = get_ident()
        self.state = StateStore(self.config.authority, self.env)
        self._db = self.state.connection
        try:
            self.db.execute(
                "SET search_path=pg_catalog,public; SET statement_timeout='30s'; "
                "SET lock_timeout='5s'; SET idle_in_transaction_session_timeout='60s'",
                prepare=False,
            )
            row = self.db.execute(
                "SELECT count(*)=%s AND coalesce(bool_and(c.relrowsecurity "
                "AND c.relforcerowsecurity "
                "AND NOT pg_has_role(session_user,c.relowner,'MEMBER')),false) "
                "AND workspace_controlled(%s) FROM pg_class c "
                "JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' "
                "AND c.relname=ANY(%s)",
                (len(TABLES), self.config.hub, list(TABLES)),
            ).fetchone()
            if row != (True,):
                raise WorkspaceError("workspace controller unavailable or unsafe")
            self.db.commit()
            return self
        except Exception:
            self.state.close()
            raise WorkspaceError("workspace controller unavailable or unsafe") from None

    def __exit__(self, *args):
        connection = self.db
        budget = deadline.current()
        if budget is not None and budget.interrupted():
            with deadline.cleanup():
                try:
                    connection.rollback()
                finally:
                    self.state.close()
        else:
            # An intermediate successful registry close is ordinary work. It
            # must not start the operation's fixed finalization reserve early.
            try:
                connection.rollback()
            finally:
                self.state.close()

    @property
    def db(self):
        if get_ident() != self._owner_thread:
            raise WorkspaceError("registry connections cannot cross threads")
        return self._db

    def user(
        self, username: str, *, require_live: bool = True, commit: bool = True
    ) -> tuple[WorkspaceUser, WorkspacePolicy]:
        row = self.db.execute(
            "SELECT u.binding_exact,p.policy,u.username,u.hub,u.issuer,u.subject,u.uid,"
            "u.research_login,u.policy_id FROM workspace_user u JOIN workspace_policy p "
            "ON p.id=u.policy_id WHERE u.username=%s AND u.hub=%s"
            + (" AND workspace_live(u.username,u.hub)" if require_live else ""),
            (username, self.config.hub),
        ).fetchone()
        if row is None:
            raise WorkspaceError(
                "workspace identity unavailable or revoked"
                if require_live
                else "workspace identity unavailable"
            )
        user, policy = (
            WorkspaceUser.model_validate_json(row[0]),
            WorkspacePolicy.model_validate(row[1]),
        )
        assert user.analysis.governance is not None
        if (
            tuple(row[2:])
            != (
                user.username,
                user.hub,
                user.issuer,
                user.subject,
                user.uid,
                user.analysis.governance.authority.user,
                user.policy_id,
            )
            or policy.id != user.policy_id
        ):
            raise WorkspaceError("workspace native identity binding drift")
        if (policy.hub, policy.environment, policy.project) != (
            self.config.hub,
            self.config.environment,
            self.config.project,
        ):
            raise WorkspaceError("workspace environment/project mismatch")
        if (user.analysis.environment, user.analysis.project) != (
            policy.environment,
            policy.project,
        ):
            raise WorkspaceError("workspace individual policy mismatch")
        if commit:
            self.db.commit()
        return user, policy

    def users(self):
        rows = self.db.execute(
            "SELECT username FROM workspace_user WHERE hub=%s ORDER BY username", (self.config.hub,)
        ).fetchall()
        self.db.commit()
        return [x[0] for x in rows]

    def claim(self, username: str) -> dict:
        self.db.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
            ("workspace/" + self.config.environment + "/" + self.config.project,),
        )
        user, policy = self.user(username, commit=False)
        # Recheck under the admission lock; a disabled identity never consumes a server.
        if self.db.execute("SELECT workspace_live(%s,%s)", (username, policy.hub)).fetchone() != (
            True,
        ):
            raise WorkspaceError("workspace identity revoked")
        installed = self.db.execute(
            "SELECT to_regprocedure('public.agent_workspace_quiescent(text,text)')"
        ).fetchone()[0]
        if installed and self.db.execute(
            "SELECT agent_workspace_quiescent(%s,%s)", (policy.hub, username)
        ).fetchone() != (True,):
            raise WorkspaceError("agent source reconciliation required before workspace restart")
        self.before_claim(user, policy)
        active = self.db.execute(
            "SELECT username,policy_id FROM workspace_session WHERE hub=%s AND status=ANY(%s)",
            (policy.hub, list(LIVE)),
        ).fetchall()
        if self.config.collaboration:
            active += self.db.execute(
                "SELECT username,policy_id FROM collaboration_session "
                "WHERE hub=%s AND status=ANY(%s)",
                (policy.hub, list(LIVE)),
            ).fetchall()
        same_account = any(x[0] == username for x in active)
        if same_account or len(active) >= policy.max_sessions:
            raise WorkspaceConcurrencyError(same_account=same_account)
        from jobs.common.resources import resource_class

        used_cpu = used_memory = 0
        for _, p in active:
            other = WorkspacePolicy.model_validate(
                self.db.execute("SELECT policy FROM workspace_policy WHERE id=%s", (p,)).fetchone()[
                    0
                ]
            )
            shape = resource_class(other.resource)
            used_cpu += shape["cpu"]
            used_memory += shape["memory_gib"]
        shape = resource_class(policy.resource)
        if (
            used_cpu + shape["cpu"] > policy.max_cpu
            or used_memory + shape["memory_gib"] > policy.max_memory_gib
        ):
            raise WorkspaceError("workspace aggregate quota exceeded")
        identifier = uuid.uuid4().hex
        now = self.db.execute("SELECT clock_timestamp()").fetchone()[0]
        deadline = now + timedelta(seconds=policy.ttl_seconds)
        self.db.execute(
            (
                "INSERT INTO workspace_session VALUES (%s,%s,%s,%s,%s,%s,'starting',NUL"
                "L,NULL,NULL,NULL)"
            ),
            (identifier, username, policy.hub, policy.id, now, deadline),
        )
        self.event(username, username, "claim", identifier)
        self.db.commit()
        return {
            "id": identifier,
            "username": username,
            "created_at": now,
            "deadline": deadline,
            "policy_id": policy.id,
            "status": "starting",
        }

    def before_claim(self, user, policy):
        """Specialized services may add constraints under the native project lock."""

    def event(self, actor, target, operation, session=None, digest=None):
        self.db.execute(
            "INSERT INTO workspace_event VALUES (%s,%s,%s,%s,%s,%s,%s,clock_timestamp())",
            (uuid.uuid4().hex, self.config.hub, actor, target, operation, session, digest),
        )

    def update(
        self,
        identifier: str,
        *,
        status: str | None = None,
        container: str | None = None,
        attempt: str | None = None,
    ):
        self.db.execute(
            "UPDATE workspace_session SET status=coalesce(%s,status),"
            "container_id=coalesce(%s,container_id),attempt_id=coalesce(%s,attempt_id),"
            "stopped_at=CASE WHEN %s=ANY(%s) THEN clock_timestamp() ELSE stopped_at END "
            "WHERE id=%s AND hub=%s AND status=ANY(%s)",
            (
                status,
                container,
                attempt,
                status,
                ["stopped", "revoked", "failed", "ttl", "idle"],
                identifier,
                self.config.hub,
                list(LIVE),
            ),
        )
        self.db.commit()

    def sessions(self):
        cursor = self.db.execute(
            "SELECT * FROM workspace_session s WHERE hub=%s AND status=ANY(%s)"
            + (
                " AND NOT EXISTS(SELECT 1 FROM dashboard_viewer d WHERE d.account=s.username)"
                if self.config.dashboards
                else ""
            ),
            (self.config.hub, list(LIVE)),
        )
        columns = [x.name for x in cursor.description]
        rows = [dict(zip(columns, x, strict=True)) for x in cursor.fetchall()]
        self.db.commit()
        return rows

    def latest(self, username: str):
        row = self.db.execute(
            "SELECT id,sha256 FROM workspace_checkpoint WHERE username=%s AND hub=%s "
            "ORDER BY created_at DESC,id DESC LIMIT 1",
            (username, self.config.hub),
        ).fetchone()
        self.db.commit()
        return {"id": row[0], "sha256": row[1]} if row else None

    def checkpoint(self, username: str, session: str, body: bytes):
        if len(body) > 16_000_000:
            raise WorkspaceError("checkpoint exceeds retained byte ceiling")
        row = self.db.execute(
            "SELECT workspace_checkpoint_put(%s,%s,%s,%s)",
            (self.config.hub, username, session, body),
        ).fetchone()
        self.db.commit()
        return row[0]

    def payload(self, username: str, identifier: str) -> bytes:
        row = self.db.execute(
            "SELECT c.sha256,workspace_checkpoint_get(%s,%s,c.id) FROM workspace_checkpoint c "
            "WHERE c.id=%s AND c.username=%s AND c.hub=%s",
            (self.config.hub, username, identifier, username, self.config.hub),
        ).fetchone()
        self.db.commit()
        if not row or row[1] is None:
            raise WorkspaceError("checkpoint unavailable")
        raw = bytes(row[1])
        if hashlib.sha256(raw).hexdigest() != row[0]:
            raise WorkspaceError("checkpoint identity mismatch")
        return raw

    def revoke(self, actor: str, target: str):
        self.db.execute("SELECT workspace_revoke(%s,%s,%s)", (self.config.hub, actor, target))
        self.db.commit()

    def operator(self, username: str) -> bool:
        result = self.db.execute(
            "SELECT EXISTS(SELECT 1 FROM workspace_operator o JOIN workspace_user u "
            "ON u.username=o.username "
            "WHERE o.username=%s AND u.hub=%s AND workspace_live(u.username,u.hub))",
            (username, self.config.hub),
        ).fetchone()[0]
        self.db.commit()
        return result


def policy_hash(policy: WorkspacePolicy) -> str:
    return hashlib.sha256(canonical_json(policy.model_dump(mode="json"))).hexdigest()
