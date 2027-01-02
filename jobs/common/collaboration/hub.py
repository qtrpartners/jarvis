"""Individual Hub identities, narrow room access, native grants and recovery API."""

from __future__ import annotations

import asyncio

import psycopg
from jupyterhub.apihandlers.base import APIHandler
from jupyterhub.scopes import has_scope, needs_scope
from jupyterhub.user import User
from tornado import web

from jobs.common.collaboration import operations
from jobs.common.collaboration.broker import CollaborationBroker
from jobs.common.workspaces.execution import run
from jobs.common.workspaces.ingress import json_body, request_scope
from jobs.common.workspaces.models import WorkspaceError

COLLABORATION: CollaborationBroker | None = None


def collaboration():
    if COLLABORATION is None:
        raise web.HTTPError(404)
    return COLLABORATION


def synchronization_records():
    records = []
    with collaboration().registry() as registry:
        for identifier in registry.documents():
            doc, _ = registry.document(identifier, ready=False)
            try:
                names = registry.editors(doc.id)
            except WorkspaceError:
                names = []
            records.append((doc, names))
    return records


def apply_synchronization(db, users, records):
    from jobs.common.workspaces.projection import apply

    apply(db, users, [(doc.username, "rtc-" + doc.id, names) for doc, names in records])


async def synchronize(db, users):
    records = await run(synchronization_records)
    apply_synchronization(db, users, records)


class AuthorizationHandler(APIHandler):
    async def authorize(self, identifier, *, record=False):
        actor = self.current_user
        if not isinstance(actor, User):
            raise web.HTTPError(403)
        name = actor.name
        try:
            epoch = int(self.get_query_argument("epoch"))
            binding = await run(operations.authorization, collaboration(), name, identifier, epoch)
            if (
                not isinstance(self.current_user, User)
                or self.current_user.name != name
                or not has_scope(
                    f"access:servers!server={binding['account']}/", self.parsed_scopes, db=self.db
                )
            ):
                raise web.HTTPError(403)
            if record:
                binding = await run(
                    operations.authorization,
                    collaboration(),
                    name,
                    identifier,
                    epoch,
                    expected=binding,
                    record=True,
                    lane="revalidate",
                )
                if (
                    not isinstance(self.current_user, User)
                    or self.current_user.name != name
                    or not has_scope(
                        f"access:servers!server={binding['account']}/",
                        self.parsed_scopes,
                        db=self.db,
                    )
                ):
                    raise web.HTTPError(403)
            return {key: binding[key] for key in ("actor", "epoch", "document")}
        except (psycopg.Error, WorkspaceError, ValueError):
            raise web.HTTPError(403) from None
        except web.HTTPError as error:
            if error.status_code in {429, 503}:
                raise
            raise web.HTTPError(403) from None

    @needs_scope("access:servers", post_filter=True)
    @request_scope("collaboration", lane="revalidate")
    async def get(self, identifier):
        self.finish(await self.authorize(identifier))

    @needs_scope("access:servers", post_filter=True)
    @request_scope("collaboration", lane="revalidate")
    async def post(self, identifier):
        if len(self.request.body) > 128 or json_body(self, 128) != {"event": "connect"}:
            raise web.HTTPError(400)
        self.finish(await self.authorize(identifier, record=True))


class CollaborationHandler(APIHandler):
    def actor(self):
        user = self.current_user
        scope = "read:users" if self.request.method == "GET" else "servers"
        if not isinstance(user, User) or not has_scope(
            f"{scope}!user={user.name}", self.parsed_scopes, db=self.db
        ):
            raise web.HTTPError(403)
        return user.name

    async def refresh_auth(self, user, force=False):
        if getattr(self, "_starting_account", None) != user.name:
            return await super().refresh_auth(user, force=force)
        # Only this already-authenticated, native-grant-checked management handler
        # can start a bot. The bot never becomes a PAM/OIDC login identity.
        actor = self.actor()
        doc, _ = await run(collaboration().identity, user.name)
        await run(operations.access, collaboration(), actor, doc.id, epoch=doc.epoch)
        if self.actor() != actor or getattr(self, "_starting_account", None) != user.name:
            raise web.HTTPError(403)
        return user

    @needs_scope("read:users", post_filter=True)
    @request_scope("collaboration")
    async def get(self, identifier):
        actor = self.actor()
        try:
            doc, result = await run(
                operations.description,
                collaboration(),
                actor,
                identifier,
                self.get_query_argument("snapshot", None),
            )
            if self.actor() != actor:
                raise web.HTTPError(403)
            if "notebook" not in result:
                bot = self.users.get(doc.username)
                result["url"] = (
                    (bot.url + "lab/tree/" + doc.filename)
                    if (result["mode"] == "edit" and bot and bot.spawner.ready)
                    else None
                )
            self.finish(result)
        except (psycopg.Error, WorkspaceError, ValueError):
            raise web.HTTPError(403, "Collaboration unavailable") from None

    @needs_scope("servers", post_filter=True)
    @request_scope("collaboration")
    async def post(self, identifier):
        actor = self.actor()
        if len(self.request.body) > 4_100_000:
            raise web.HTTPError(400)
        body = json_body(self, 4100000)
        if not isinstance(body, dict):
            raise web.HTTPError(400)
        action = body.get("action")
        service = collaboration()
        try:
            recovering = action == "recover"
            doc, _ = await run(
                operations.access,
                service,
                actor,
                identifier,
                recovering=recovering,
                owner=action in {"stop", "restore", "recover"},
            )
            if self.actor() != actor:
                raise web.HTTPError(403)
            if (action == "grant" and set(body) == {"action", "target", "mode"}) or (
                action == "initialize" and set(body) == {"action", "notebook"}
            ):
                result = await run(
                    operations.mutate,
                    service,
                    actor,
                    identifier,
                    body,
                    lane="control"
                    if action == "grant" and body.get("mode") == "revoke"
                    else "lifecycle",
                )
                if action == "grant":
                    await synchronize(self.db, self.users)
                await run(operations.access, service, actor, identifier, epoch=doc.epoch)
                self.finish(result)
                return
            if action == "snapshot" and set(body) == {"action"}:
                snapshot = await run(service.snapshot, actor, doc.id, lane="lifecycle")
                await run(operations.access, service, actor, identifier, epoch=doc.epoch)
                self.finish({"snapshot": snapshot})
                return
            if action not in {"start", "stop", "restore", "recover"} or (
                action in {"start", "stop"} and set(body) != {"action"}
            ):
                raise web.HTTPError(400)
            await synchronize(self.db, self.users)
            await run(
                operations.access,
                service,
                actor,
                identifier,
                recovering=recovering,
                owner=action != "start",
                epoch=doc.epoch,
            )
            if self.actor() != actor:
                raise web.HTTPError(403)
            bot = self.users[doc.username]
            if bot.spawner.pending:
                raise web.HTTPError(409)
            if action == "start":
                if not bot.spawner.ready:
                    self._starting_account = doc.username
                    try:
                        await self.spawn_single_user(bot)
                        future = bot.spawner._spawn_future
                        if future is not None:
                            await asyncio.shield(future)
                    finally:
                        self._starting_account = None
                await run(operations.access, service, actor, identifier, epoch=doc.epoch)
                if not bot.spawner.ready or self.actor() != actor:
                    raise web.HTTPError(409)
                self.finish({"state": "running", "url": bot.url + "lab/tree/" + doc.filename})
                return
            if action == "stop":
                if bot.spawner.ready:
                    future = await self.stop_single_user(bot)
                    if future is not None:
                        await asyncio.shield(future)
                await run(
                    operations.access, service, actor, identifier, owner=True, epoch=doc.epoch
                )
                self.finish({"state": "stopped"})
                return
            fields = {"action", "epoch"} if recovering else {"action", "epoch", "snapshot"}
            if set(body) != fields or body["epoch"] != doc.epoch:
                raise web.HTTPError(409)
            doc, _, raw, snapshot = await run(
                operations.restore_plan,
                service,
                actor,
                identifier,
                body,
                snapshot_live=bot.spawner.ready,
                lane="lifecycle",
            )
            if bot.spawner.ready:
                future = await self.stop_single_user(bot)
                if future is not None:
                    await asyncio.shield(future)
            # Native generation/state checks repeat after every awaited stop.
            # Any native leftovers must retire before touching the new files.
            for session in await run(operations.document_sessions, service, identifier):
                if (
                    await run(service.finish, session, "stopped", checkpoint=False, lane="control")
                    is False
                ):
                    raise web.HTTPError(409, "Collaboration cleanup remains in progress")
            await run(
                operations.restore_complete,
                service,
                actor,
                identifier,
                doc.epoch,
                raw,
                lane="lifecycle",
            )
            await run(operations.access, service, actor, identifier, owner=True, epoch=doc.epoch)
            self.finish({"state": "restored", "epoch": doc.epoch, "snapshot": snapshot})
        except (psycopg.Error, WorkspaceError, ValueError, KeyError, TypeError):
            raise web.HTTPError(409, "Collaboration operation denied or unresolved") from None
