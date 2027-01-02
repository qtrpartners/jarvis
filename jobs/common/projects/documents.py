"""Current native collaboration view rights over immutable source snapshots."""

import hashlib
from dataclasses import dataclass

from psycopg.errors import RaiseException

from jobs.common.collaboration.store import CollaborationRegistry
from jobs.common.data_access.contracts import canonical_json
from jobs.common.projects.models import (
    DocumentSnapshot,
    ProjectError,
    ProjectUnavailable,
    Reference,
)
from jobs.common.projects.publications import Artifact
from jobs.common.workspaces.models import WorkspaceError


@dataclass(frozen=True)
class Document:
    reference: Reference
    snapshot: DocumentSnapshot


class Documents:
    def __init__(self, config, env, actor):
        self.config, self.env, self.actor = config, env, actor

    def __enter__(self):
        self.registry = CollaborationRegistry(self.config, self.env)
        self.registry.__enter__()
        try:
            self.registry.db.execute(
                "SET statement_timeout='5s'; SET lock_timeout='1s'", prepare=False
            )
            self.registry.db.commit()
            return self
        except Exception:
            self.registry.__exit__(None, None, None)
            raise

    def __exit__(self, *args):
        self.registry.__exit__(*args)

    def candidates(self, query="", identifier=None):
        rows = self.registry.db.execute(
            "SELECT d.id,s.id,s.sha256 FROM collaboration_document d "
            "JOIN collaboration_snapshot s ON s.document_id=d.id WHERE d.hub=%s "
            "AND collaboration_allowed(%s,%s,d.id,d.epoch,FALSE) "
            "AND CASE WHEN %s::text IS NULL THEN s.id=d.latest_snapshot ELSE s.id=%s END "
            "AND strpos(lower(d.id||' '||d.filename),lower(%s))>0 "
            "ORDER BY d.id,s.id LIMIT 101",
            (self.config.hub, self.config.hub, self.actor, identifier, identifier, query),
        ).fetchall()
        self.registry.db.commit()
        results = []
        for document_id, snapshot_id, digest in rows:
            doc, policy = self.registry.document(document_id)
            if not self.registry.allowed(self.actor, doc.id, doc.epoch):
                continue
            version = hashlib.sha256(
                canonical_json(
                    {
                        "protocol": "team001_document_v1",
                        "document": doc.model_dump(mode="json"),
                        "policy": policy.model_dump(mode="json"),
                        "snapshot": snapshot_id,
                        "sha256": digest,
                    }
                )
            ).hexdigest()
            snapshot = DocumentSnapshot(
                document=doc.id,
                snapshot=snapshot_id,
                sha256=digest,
                epoch=doc.epoch,
                filename=doc.filename,
                mode="edit"
                if self.registry.allowed(self.actor, doc.id, doc.epoch, editing=True)
                else "view",
            )
            results.append(
                Document(
                    Reference(
                        kind="document",
                        id=snapshot_id,
                        version=version,
                        title=doc.filename,
                        description="Shared notebook "
                        + doc.id
                        + " · recorded immutable source snapshot",
                        state="registered",
                    ),
                    snapshot,
                )
            )
        return results

    def check(self, selected):
        current = self.candidates(identifier=selected.reference.id)
        if not current or current[0].reference.version != selected.reference.version:
            raise ProjectUnavailable("Document snapshot unavailable")

    def verified(self, selected):
        self.check(selected)
        snapshot = selected.snapshot
        try:
            body = self.registry.snapshot_body(self.actor, snapshot.document, snapshot.snapshot)
        except (WorkspaceError, RaiseException):
            raise ProjectUnavailable("Document snapshot unavailable") from None
        if hashlib.sha256(body).hexdigest() != snapshot.sha256:
            raise ProjectError("Document snapshot integrity unavailable")
        self.check(selected)
        return Artifact(
            body=body,
            media_type="text/plain; charset=UTF-8",
            filename=snapshot.filename,
            version=selected.reference.version,
            sha256=snapshot.sha256,
        )
