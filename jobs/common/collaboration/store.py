"""Native protected grants, immutable retained snapshots and generation barriers."""

from __future__ import annotations

import hashlib
import uuid
from datetime import timedelta

from jobs.common.collaboration.models import Document, notebook
from jobs.common.workspaces.models import WorkspaceError, WorkspacePolicy
from jobs.common.workspaces.store import LIVE, Registry

TABLES = (
    "collaboration_document",
    "collaboration_grant",
    "collaboration_session",
    "collaboration_snapshot",
)


class CollaborationRegistry(Registry):
    def __enter__(self):
        super().__enter__()
        try:
            if self.db.execute(
                "SELECT count(*)=%s AND coalesce(bool_and(relrowsecurity AND relforcerowsecurity "
                "AND NOT pg_has_role(session_user,relowner,'MEMBER')),false) FROM pg_class "
                "WHERE relnamespace='public'::regnamespace AND relname=ANY(%s)",
                (len(TABLES), list(TABLES)),
            ).fetchone() != (True,):
                raise WorkspaceError("collaboration authority unavailable or unsafe")
            self.db.commit()
            return self
        except Exception:
            self.state.close()
            raise WorkspaceError("collaboration authority unavailable or unsafe") from None

    def document(self, identifier, *, ready=True, commit=True):
        row = self.db.execute(
            "SELECT id,hub,owner,uid,policy_id,filename,epoch,state,account "
            "FROM collaboration_document WHERE id=%s AND hub=%s",
            (identifier, self.config.hub),
        ).fetchone()
        if not row or (ready and row[7] != "ready"):
            raise WorkspaceError("collaboration document unavailable")
        doc = Document(**dict(zip(Document.model_fields, row[:7], strict=True)))
        owner, _ = super().user(doc.owner, require_live=ready, commit=False)
        policy = WorkspacePolicy.model_validate(
            self.db.execute(
                "SELECT policy FROM workspace_policy WHERE id=%s", (doc.policy_id,)
            ).fetchone()[0]
        )
        if (
            row[8] != doc.username
            or (policy.hub, policy.environment, policy.project)
            != (self.config.hub, self.config.environment, self.config.project)
            or owner.hub != doc.hub
        ):
            raise WorkspaceError("collaboration native identity drift")
        if commit:
            self.db.commit()
        return doc, policy

    def user(self, username, *, require_live=True, commit=True):
        row = self.db.execute(
            "SELECT id FROM collaboration_document WHERE account=%s AND hub=%s",
            (username, self.config.hub),
        ).fetchone()
        if not row:
            raise WorkspaceError("unregistered collaboration account")
        return self.document(row[0], ready=require_live, commit=commit)

    def documents(self):
        rows = self.db.execute(
            "SELECT id FROM collaboration_document WHERE hub=%s ORDER BY id", (self.config.hub,)
        ).fetchall()
        self.db.commit()
        return [x[0] for x in rows]

    def allowed(self, actor, identifier, epoch, *, editing=False):
        result = self.db.execute(
            "SELECT collaboration_allowed(%s,%s,%s,%s,%s)",
            (self.config.hub, actor, identifier, epoch, editing),
        ).fetchone()[0]
        self.db.commit()
        return result

    def grant(self, actor, identifier, target, mode):
        self.db.execute(
            "SELECT collaboration_grant_set(%s,%s,%s,%s,%s)",
            (self.config.hub, actor, identifier, target, mode),
        )
        self.db.commit()

    def editors(self, identifier):
        doc, _ = self.document(identifier)
        rows = self.db.execute(
            "SELECT username FROM collaboration_grant WHERE document_id=%s AND mode='edit'",
            (identifier,),
        ).fetchall()
        self.db.commit()
        return [
            u
            for u in [doc.owner, *(r[0] for r in rows)]
            if self.allowed(u, doc.id, doc.epoch, editing=True)
        ]

    def claim(self, username):
        self.db.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
            ("workspace/" + self.config.environment + "/" + self.config.project,),
        )
        doc, policy = self.user(username, commit=False)
        # Lock against restore/grant operations and recheck owner liveness.
        self.db.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
            ("collaboration/" + doc.hub + "/" + doc.id,),
        )
        doc, policy = self.user(username, commit=False)
        active = self.db.execute(
            "SELECT username,policy_id FROM workspace_session WHERE hub=%s AND status=ANY(%s) "
            "UNION ALL SELECT username,policy_id FROM collaboration_session "
            "WHERE hub=%s AND status=ANY(%s)",
            (doc.hub, list(LIVE), doc.hub, list(LIVE)),
        ).fetchall()
        from jobs.common.resources import resource_class

        shapes = [
            resource_class(
                self.db.execute(
                    "SELECT policy->>'resource' FROM workspace_policy WHERE id=%s", (p,)
                ).fetchone()[0]
            )
            for _, p in active
        ]
        shape = resource_class(policy.resource)
        if (
            any(x[0] == username for x in active)
            or len(active) >= policy.max_sessions
            or sum(s["cpu"] for s in shapes) + shape["cpu"] > policy.max_cpu
            or sum(s["memory_gib"] for s in shapes) + shape["memory_gib"] > policy.max_memory_gib
        ):
            raise WorkspaceError("collaboration aggregate quota exceeded")
        identifier = uuid.uuid4().hex
        now = self.db.execute("SELECT clock_timestamp()").fetchone()[0]
        deadline = now + timedelta(seconds=policy.ttl_seconds)
        self.db.execute(
            "INSERT INTO collaboration_session VALUES "
            "(%s,%s,%s,%s,%s,%s,%s,%s,'starting',NULL,NULL,NULL)",
            (identifier, doc.id, username, doc.hub, policy.id, doc.epoch, now, deadline),
        )
        self.event("platform", doc.id, "collaboration_claim", identifier)
        self.db.commit()
        return {
            "id": identifier,
            "document_id": doc.id,
            "username": username,
            "epoch": doc.epoch,
            "policy_id": policy.id,
            "created_at": now,
            "deadline": deadline,
            "status": "starting",
        }

    def sessions(self):
        cursor = self.db.execute(
            "SELECT * FROM collaboration_session WHERE hub=%s AND status=ANY(%s)",
            (self.config.hub, list(LIVE)),
        )
        rows = [
            dict(zip([x.name for x in cursor.description], row, strict=True))
            for row in cursor.fetchall()
        ]
        self.db.commit()
        return rows

    def update(self, identifier, *, status=None, container=None, attempt=None):
        self.db.execute(
            "UPDATE collaboration_session SET status=coalesce(%s,status),"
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

    def snapshot(self, actor, doc, session, raw, *, platform=False):
        body = notebook(raw)
        identifier = self.db.execute(
            "SELECT collaboration_snapshot_put(%s,%s,%s,%s,%s,%s,%s)",
            (self.config.hub, actor, doc.id, doc.epoch, session, body, platform),
        ).fetchone()[0]
        self.db.commit()
        return identifier

    def latest(self, identifier):
        row = self.db.execute(
            "SELECT latest_snapshot FROM collaboration_document WHERE id=%s AND hub=%s",
            (identifier, self.config.hub),
        ).fetchone()
        self.db.commit()
        return row[0] if row else None

    def snapshot_body(self, actor, identifier, snapshot):
        row = self.db.execute(
            "SELECT s.sha256,collaboration_snapshot_get(%s,%s,s.document_id,s.id) "
            "FROM collaboration_snapshot s WHERE s.document_id=%s AND s.id=%s",
            (self.config.hub, actor, identifier, snapshot),
        ).fetchone()
        self.db.commit()
        if not row or row[1] is None or hashlib.sha256(bytes(row[1])).hexdigest() != row[0]:
            raise WorkspaceError("collaboration snapshot unavailable or corrupt")
        return notebook(bytes(row[1]))

    def restore_begin(self, actor, identifier, expected, snapshot):
        value = self.db.execute(
            "SELECT collaboration_restore_begin(%s,%s,%s,%s,%s)",
            (self.config.hub, actor, identifier, expected, snapshot),
        ).fetchone()[0]
        self.db.commit()
        return value

    def restore_finish(self, actor, identifier, epoch):
        self.db.execute(
            "SELECT collaboration_restore_finish(%s,%s,%s,%s)",
            (self.config.hub, actor, identifier, epoch),
        )
        self.db.commit()
