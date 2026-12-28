"""Individual Hub identities, narrow room access, native grants and recovery API."""

from __future__ import annotations

import asyncio
import json

import psycopg
from jupyterhub import orm, roles
from jupyterhub.apihandlers.base import APIHandler
from jupyterhub.scopes import has_scope, needs_scope
from jupyterhub.user import User
from tornado import web

from jobs.common.collaboration.broker import CollaborationBroker
from jobs.common.workspaces.models import WorkspaceError

COLLABORATION: CollaborationBroker | None = None


def collaboration():
    if COLLABORATION is None:
        raise web.HTTPError(404)
    return COLLABORATION


def synchronize(db, users):
    """Owner-approved account and a single access scope, never server management."""
    service = collaboration()
    with service.registry() as registry:
        identifiers = registry.documents()
        for identifier in identifiers:
            doc, _ = registry.document(identifier, ready=False)
            bot = orm.User.find(db, doc.username)
            if bot is None:
                bot = orm.User(name=doc.username)
                db.add(bot)
                db.commit()
                roles.assign_default_roles(db, bot)
            if bot.admin or bot.groups or any(role.name != "user" for role in bot.roles):
                raise WorkspaceError("collaboration account privilege drift")
            users[bot]
            group_name = "rtc-" + doc.id
            group = orm.Group.find(db, group_name)
            if group is None:
                group = orm.Group(name=group_name)
                db.add(group)
                db.commit()
            role = roles.create_role(
                db,
                {
                    "name": group_name + "-access",
                    "scopes": [f"access:servers!server={doc.username}/"],
                },
            )
            roles.grant_role(db, group, role)
            if any(other.id != role.id for other in group.roles):
                raise WorkspaceError("collaboration group privilege drift")
            try:
                names = registry.editors(doc.id)
            except WorkspaceError:
                names = []
            group.users = [u for name in names if (u := orm.User.find(db, name)) is not None]
            db.commit()


class AuthorizationHandler(APIHandler):
    def authorize(self, identifier, *, record=False):
        actor = self.current_user
        if not isinstance(actor, User):
            raise web.HTTPError(403)
        try:
            epoch = int(self.get_query_argument("epoch"))
            with collaboration().registry() as registry:
                doc, _ = registry.document(identifier)
                if not has_scope(
                    f"access:servers!server={doc.username}/", self.parsed_scopes, db=self.db
                ) or not registry.allowed(actor.name, doc.id, epoch, editing=True):
                    raise web.HTTPError(403)
                sessions = [
                    s
                    for s in registry.sessions()
                    if s["document_id"] == doc.id
                    and s["epoch"] == epoch
                    and s["status"] == "running"
                ]
                if len(sessions) != 1:
                    raise web.HTTPError(403)
                if record:
                    registry.event(actor.name, doc.id, "collaboration_connect", sessions[0]["id"])
                    registry.db.commit()
            return {"actor": actor.name, "epoch": epoch, "document": doc.id}
        except (psycopg.Error, WorkspaceError, ValueError):
            raise web.HTTPError(403) from None

    @needs_scope("access:servers", post_filter=True)
    async def get(self, identifier):
        self.finish(self.authorize(identifier))

    @needs_scope("access:servers", post_filter=True)
    async def post(self, identifier):
        if len(self.request.body) > 128 or self.get_json_body() != {"event": "connect"}:
            raise web.HTTPError(400)
        self.finish(self.authorize(identifier, record=True))


class CollaborationHandler(APIHandler):
    def actor(self):
        user = self.current_user
        scope = "read:users" if self.request.method == "GET" else "servers"
        if (
            not isinstance(user, User)
            or not has_scope(f"{scope}!user={user.name}", self.parsed_scopes, db=self.db)
            or not collaboration().individual_allowed(user.name)
        ):
            raise web.HTTPError(403)
        return user.name

    async def refresh_auth(self, user, force=False):
        if getattr(self, "_starting_account", None) != user.name:
            return await super().refresh_auth(user, force=force)
        # Only this already-authenticated, native-grant-checked management handler
        # can start a bot. The bot never becomes a PAM/OIDC login identity.
        with collaboration().registry() as registry:
            doc, _ = registry.user(user.name)
            if not registry.allowed(self.actor(), doc.id, doc.epoch, editing=True):
                raise web.HTTPError(403)
        return user

    @needs_scope("read:users", post_filter=True)
    async def get(self, identifier):
        actor = self.actor()
        try:
            with collaboration().registry() as registry:
                doc, _ = registry.document(identifier)
                if not registry.allowed(actor, doc.id, doc.epoch):
                    raise web.HTTPError(403)
                snapshot = self.get_query_argument("snapshot", None)
                if snapshot:
                    body = registry.snapshot_body(actor, doc.id, snapshot)
                    self.finish({"snapshot": snapshot, "notebook": json.loads(body)})
                    return
                editing = registry.allowed(actor, doc.id, doc.epoch, editing=True)
                bot = self.users.get(doc.username)
                self.finish(
                    {
                        "id": doc.id,
                        "owner": doc.owner,
                        "epoch": doc.epoch,
                        "mode": "edit" if editing else "view",
                        "snapshot": registry.latest(doc.id),
                        "url": (bot.url + "lab/tree/" + doc.filename)
                        if editing and bot and bot.spawner.ready
                        else None,
                    }
                )
        except (psycopg.Error, WorkspaceError, ValueError):
            raise web.HTTPError(403, "Collaboration unavailable") from None

    @needs_scope("servers", post_filter=True)
    async def post(self, identifier):
        actor = self.actor()
        body = self.get_json_body()
        if not isinstance(body, dict) or len(self.request.body) > 4_100_000:
            raise web.HTTPError(400)
        action = body.get("action")
        service = collaboration()
        try:
            with service.registry() as registry:
                doc, policy = registry.document(identifier, ready=action != "recover")
                recovering = action == "recover" and actor == doc.owner
                if not recovering and not registry.allowed(actor, doc.id, doc.epoch, editing=True):
                    raise web.HTTPError(403)
                if action == "grant" and set(body) == {"action", "target", "mode"}:
                    registry.grant(actor, doc.id, body["target"], body["mode"])
                    synchronize(self.db, self.users)
                    self.finish({"state": "updated"})
                    return
                if action == "initialize" and set(body) == {"action", "notebook"}:
                    if actor != doc.owner or registry.latest(doc.id):
                        raise web.HTTPError(409)
                    snapshot = registry.snapshot(
                        actor, doc, None, json.dumps(body["notebook"]).encode()
                    )
                    self.finish({"snapshot": snapshot})
                    return
                if action == "snapshot" and set(body) == {"action"}:
                    snapshot = await asyncio.to_thread(service.snapshot, actor, doc.id)
                    self.finish({"snapshot": snapshot})
                    return
                if action not in {"start", "stop", "restore", "recover"} or (
                    action in {"start", "stop"} and set(body) != {"action"}
                ):
                    raise web.HTTPError(400)
                if action in {"stop", "restore", "recover"} and actor != doc.owner:
                    raise web.HTTPError(403)
                synchronize(self.db, self.users)
                bot = self.users[doc.username]
                if bot.spawner.pending:
                    raise web.HTTPError(409)
                if action == "start":
                    if not bot.spawner.ready:
                        self._starting_account = doc.username
                        try:
                            await self.spawn_single_user(bot)
                        finally:
                            self._starting_account = None
                    self.finish({"state": "running", "url": bot.url + "lab/tree/" + doc.filename})
                    return
                if action == "stop":
                    if bot.spawner.ready:
                        await self.stop_single_user(bot)
                    self.finish({"state": "stopped"})
                    return
                if action == "recover":
                    if set(body) != {"action", "epoch"} or body["epoch"] != doc.epoch:
                        raise web.HTTPError(409)
                    if registry.db.execute(
                        "SELECT state FROM collaboration_document WHERE id=%s", (doc.id,)
                    ).fetchone() != ("restoring",):
                        raise web.HTTPError(409)
                    registry.db.commit()
                    snapshot = registry.latest(doc.id)
                    epoch = doc.epoch
                else:
                    if set(body) != {"action", "epoch", "snapshot"} or body["epoch"] != doc.epoch:
                        raise web.HTTPError(409)
                    snapshot = body["snapshot"]
                raw = registry.snapshot_body(actor, doc.id, snapshot)
                # Capture an undo point from the authoritative live model first.
                if bot.spawner.ready and action != "recover":
                    await asyncio.to_thread(service.snapshot, actor, doc.id)
                if action != "recover":
                    epoch = registry.restore_begin(actor, doc.id, doc.epoch, snapshot)
                if bot.spawner.ready:
                    await self.stop_single_user(bot)
                else:
                    for session in registry.sessions():
                        if session["document_id"] == doc.id:
                            await asyncio.to_thread(
                                service.finish, session, "stopped", checkpoint=False
                            )
                doc = doc.model_copy(update={"epoch": epoch})
                home, _ = await asyncio.to_thread(service.homes.ensure, doc, policy.home_bytes)
                await asyncio.to_thread(service.initialize_generation, doc, home, raw)
                registry.restore_finish(actor, doc.id, epoch)
                self.finish({"state": "restored", "epoch": epoch, "snapshot": snapshot})
        except (psycopg.Error, WorkspaceError, ValueError, KeyError, TypeError):
            raise web.HTTPError(409, "Collaboration operation denied or unresolved") from None
