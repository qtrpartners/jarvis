"""Native Hub operations; inputs/results contain no Hub ORM objects or connections."""

from __future__ import annotations

import json

from tornado import web

from jobs.common.data_access import deadline
from jobs.common.workspaces.models import WorkspaceError


def require_user(service, registry, actor):
    user, policy = registry.user(actor)
    if user.issuer != service.config.auth_issuer:
        raise web.HTTPError(403)
    return user, policy


def require_allowed(service, actor):
    if not service.allowed(actor):
        raise web.HTTPError(403)


def account_kinds(service, username):
    rtc = app = False
    if service.config.collaboration:
        from jobs.common.collaboration.hub import collaboration

        with collaboration().registry() as registry:
            rtc = registry.db.execute(
                "SELECT EXISTS(SELECT 1 FROM collaboration_document WHERE account=%s AND hub=%s)",
                (username, service.config.hub),
            ).fetchone()[0]
    if service.config.dashboards:
        from jobs.common.dashboard.hub import dashboards

        with dashboards().registry() as registry:
            app = registry.is_viewer_account(username)
    if rtc and app:
        raise WorkspaceError("ambiguous service account")
    return rtc, app


def workspace_details(service, actor):
    with service.registry() as registry:
        user, policy = require_user(service, registry, actor)
        sessions = [
            {
                key: str(value)
                for key, value in row.items()
                if key not in {"container_id", "attempt_id"}
            }
            for row in registry.sessions()
            if row["username"] == actor
        ]
        return user, policy, sessions, registry.latest(actor)


def session_facts(service, actor=None):
    with service.registry() as registry:
        if actor is not None:
            require_user(service, registry, actor)
        sessions = registry.sessions()
        clock = registry.db.execute("SELECT clock_timestamp()").fetchone()[0]
        registry.db.commit()
        return sessions, clock


def revoke(service, actor, target):
    with service.registry() as registry:
        require_user(service, registry, actor)
        if not registry.operator(actor):
            raise web.HTTPError(403)
        registry.revoke(actor, target)


def checkpoint(service, actor):
    sessions, _ = session_facts(service, actor)
    own = [row for row in sessions if row["username"] == actor]
    if len(own) != 1:
        raise web.HTTPError(409)
    return service.checkpoint(actor, own[0]["id"])


def recover(service, actor):
    from jobs.common.workspaces.archive import restore

    with service.registry() as registry:
        require_user(service, registry, actor)
        if any(row["username"] == actor for row in registry.sessions()):
            raise web.HTTPError(409)
        latest = registry.latest(actor)
        if not latest:
            raise web.HTTPError(404)
        raw = registry.payload(actor, latest["id"])
        registry.db.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
            ("workspace/" + service.config.environment + "/" + service.config.project,),
        )
        user, policy = registry.user(actor, commit=False)
        if user.issuer != service.config.auth_issuer:
            raise web.HTTPError(403)
        if registry.db.execute(
            "SELECT 1 FROM workspace_session WHERE username=%s "
            "AND status IN ('starting','running','stopping')",
            (actor,),
        ).fetchone():
            raise web.HTTPError(409)
        # The native admission lock and connection stay in this worker through
        # the restore. No Hub await/ORM operation runs inside the transaction.
        deadline.check()
        home, _ = service.homes.ensure(user, policy.home_bytes)
        result = restore(raw, actor, home, user.uid)
        deadline.check()
        registry.event(actor, actor, "restore", digest=latest["sha256"])
        registry.db.commit()
        return {"checkpoint_id": latest["id"], "files": result}


def share_get(service, actor, identifier):
    with service.registry() as registry:
        require_user(service, registry, actor)
        row = registry.db.execute(
            "SELECT workspace_share_get(%s,%s,%s)", (service.config.hub, actor, identifier)
        ).fetchone()
        registry.db.commit()
        return bytes(row[0])


def share_put(service, actor, identifier, body):
    from jobs.common.data_access.contracts import canonical_json
    from jobs.common.workspaces.archive import valid_name

    with service.registry() as registry:
        require_user(service, registry, actor)
        data = json.loads(registry.payload(actor, body["checkpoint"]))
        names = body["files"]
        if (
            not isinstance(names, list)
            or not 1 <= len(names) <= 100
            or any(not isinstance(name, str) for name in names)
            or len(set(names)) != len(names)
        ):
            raise web.HTTPError(400)
        for name in names:
            valid_name(name)
        data["files"] = {name: data["files"][name] for name in names}
        row = registry.db.execute(
            "SELECT workspace_share_put(%s,%s,%s,%s,%s,%s)",
            (
                service.config.hub,
                actor,
                identifier,
                body["expected_version"],
                body["checkpoint"],
                canonical_json(data),
            ),
        ).fetchone()
        registry.db.commit()
        return row[0]


def live_sessions(services):
    live: set[str] = set()
    for service in services:
        with service.registry() as registry:
            live.update(row["id"] for row in registry.sessions())
    return live
