"""Owned-thread authority phases for room handlers and generation recovery."""

from __future__ import annotations

import json

from tornado import web

from jobs.common.data_access import deadline
from jobs.common.workspaces.store import Registry as IndividualRegistry


def check(
    service, registry, actor, identifier, *, recovering=False, epoch=None, owner=False, editing=True
):
    if not service.individual_allowed(actor, registry=registry):
        raise web.HTTPError(403)
    doc, policy = registry.document(identifier, ready=not recovering)
    if owner and actor != doc.owner:
        raise web.HTTPError(403)
    if epoch is not None and epoch != doc.epoch:
        raise web.HTTPError(409)
    if not (recovering and actor == doc.owner) and not registry.allowed(
        actor, doc.id, doc.epoch, editing=editing
    ):
        raise web.HTTPError(403)
    return doc, policy


def access(service, actor, identifier, **kwargs):
    with service.registry() as registry:
        return check(service, registry, actor, identifier, **kwargs)


def description(service, actor, identifier, snapshot):
    with service.registry() as registry:
        doc, _ = check(service, registry, actor, identifier, editing=False)
        if snapshot:
            return doc, {
                "snapshot": snapshot,
                "notebook": json.loads(registry.snapshot_body(actor, doc.id, snapshot)),
            }
        return doc, {
            "id": doc.id,
            "owner": doc.owner,
            "epoch": doc.epoch,
            "mode": "edit" if registry.allowed(actor, doc.id, doc.epoch, editing=True) else "view",
            "snapshot": registry.latest(doc.id),
        }


def authorization(service, actor, identifier, epoch, *, expected=None, record=False):
    with service.registry() as registry:
        doc, _ = check(service, registry, actor, identifier, epoch=epoch)
        sessions = [
            s
            for s in registry.sessions()
            if s["document_id"] == doc.id and s["epoch"] == epoch and s["status"] == "running"
        ]
        if len(sessions) != 1:
            raise web.HTTPError(403)
        binding = {
            "actor": actor,
            "epoch": epoch,
            "document": doc.id,
            "account": doc.username,
            "session": sessions[0]["id"],
        }
        if expected is not None and expected != binding:
            raise web.HTTPError(403)
        if record:
            registry.event(actor, doc.id, "collaboration_connect", sessions[0]["id"])
            registry.db.commit()
        return binding


def mutate(service, actor, identifier, body):
    with service.registry() as registry:
        doc, _ = check(service, registry, actor, identifier)
        if body["action"] == "grant":
            registry.grant(actor, doc.id, body["target"], body["mode"])
            return {"state": "updated"}
        if actor != doc.owner or registry.latest(doc.id):
            raise web.HTTPError(409)
        return {
            "snapshot": registry.snapshot(actor, doc, None, json.dumps(body["notebook"]).encode())
        }


def restore_plan(service, actor, identifier, body, *, snapshot_live):
    recovering = body["action"] == "recover"
    with service.registry() as registry:
        doc, policy = check(
            service,
            registry,
            actor,
            identifier,
            recovering=recovering,
            owner=True,
            epoch=body["epoch"],
        )
        if recovering:
            if registry.db.execute(
                "SELECT state FROM collaboration_document WHERE id=%s", (doc.id,)
            ).fetchone() != ("restoring",):
                raise web.HTTPError(409)
            registry.db.commit()
            snapshot = registry.latest(doc.id)
        else:
            snapshot = body["snapshot"]
        raw = registry.snapshot_body(actor, doc.id, snapshot)
    # A snapshot owns its separate connections; never retain the planning
    # connection across a live-model/network operation.
    if not recovering and snapshot_live:
        service.snapshot(actor, doc.id)
    if not recovering:
        with service.registry() as registry:
            check(service, registry, actor, identifier, owner=True, epoch=doc.epoch)
            epoch = registry.restore_begin(actor, doc.id, doc.epoch, snapshot)
        doc = doc.model_copy(update={"epoch": epoch})
    return doc, policy, raw, snapshot


def document_sessions(service, identifier):
    with service.registry() as registry:
        return [s for s in registry.sessions() if s["document_id"] == identifier]


def restore_complete(service, actor, identifier, epoch, raw):
    with service.registry() as registry:
        registry.db.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
            ("collaboration/" + service.config.hub + "/" + identifier,),
        )
        user, _ = IndividualRegistry.user(registry, actor, commit=False)
        doc, policy = registry.document(identifier, ready=False, commit=False)
        if user.issuer != service.config.auth_issuer or actor != doc.owner:
            raise web.HTTPError(403)
        if doc.epoch != epoch or registry.db.execute(
            "SELECT state FROM collaboration_document WHERE id=%s", (doc.id,)
        ).fetchone() != ("restoring",):
            raise web.HTTPError(409)
        if registry.db.execute(
            "SELECT 1 FROM collaboration_session WHERE document_id=%s "
            "AND status IN ('starting','running','stopping')",
            (doc.id,),
        ).fetchone():
            raise web.HTTPError(409)
        deadline.check()
        home, _ = service.homes.ensure(doc, policy.home_bytes)
        service.initialize_generation(doc, home, raw)
        deadline.check()
        registry.restore_finish(actor, doc.id, epoch)
