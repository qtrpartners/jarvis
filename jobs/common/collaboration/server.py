"""Maintained RTC with an authenticated edit-only boundary and snapshot barriers.

The database controller stays in the Hub. This process has no database or cloud
credentials. Every HTTP request and incoming CRDT message is checked by the Hub
using the participant's own maintained OAuth token.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import os
import re
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from jupyter_server.auth.decorator import authorized
from jupyter_server.base.handlers import APIHandler
from jupyter_server.services.contents.filemanager import AsyncFileContentsManager
from jupyter_server_ydoc.app import YDocExtension
from jupyter_server_ydoc.handlers import DocSessionHandler, YDocWebSocketHandler
from jupyter_server_ydoc.rooms import DocumentRoom
from jupyter_server_ydoc.utils import (
    SERVER_SESSION,
    YDOC_SERVER_VERSION,
    check_session_compatibility,
    decode_file_path,
    room_id_from_encoded_path,
)
from jupyterhub.singleuser.extension import JupyterHubAuthorizer, JupyterHubIdentityProvider
from pycrdt import Decoder, Encoder, create_awareness_message, read_message
from tornado import web
from tornado.httpclient import AsyncHTTPClient, HTTPRequest

from jobs.common.collaboration.models import notebook
from jobs.common.workspaces.ingress import json_body


def settings():
    return {
        "document": os.environ["RP_COLLABORATION_ID"],
        "epoch": int(os.environ["RP_COLLABORATION_EPOCH"]),
        "filename": os.environ["RP_COLLABORATION_FILENAME"],
        "account": os.environ["JUPYTERHUB_USER"],
    }


def control(handler):
    token = handler.request.headers.get("Authorization", "")
    return hmac.compare_digest(token, "token " + os.environ["JUPYTERHUB_API_TOKEN"])


def safe_event(handler, event, error=None):
    handler.log.warning(
        "collaboration_boundary",
        extra={
            "jarvis_event": event,
            "jarvis_error": type(error).__name__ if error is not None else "event",
            "jarvis_code": getattr(error, "status_code", getattr(error, "code", 0)),
        },
    )


async def permit(handler, *, record=False):
    identity = handler.identity_provider
    token = identity.hub_auth.get_token(handler)
    if not token or not handler.current_user:
        raise web.HTTPError(403)
    s = settings()
    address = os.environ["JUPYTERHUB_API_URL"].rstrip("/")
    request = HTTPRequest(
        address + f"/collaboration/{s['document']}/authorize?epoch={s['epoch']}",
        method="POST" if record else "GET",
        headers={"Authorization": "token " + token, "Content-Type": "application/json"},
        body=b'{"event":"connect"}' if record else None,
        request_timeout=5,
        connect_timeout=2,
        follow_redirects=False,
    )
    try:
        response = await AsyncHTTPClient().fetch(request)
        facts = json.loads(response.body)
        if facts.get("actor") != handler.current_user.username or facts.get("epoch") != s["epoch"]:
            raise ValueError
        return facts
    except Exception as error:
        safe_event(handler, "authorize", error)
        raise web.HTTPError(403, "Collaboration permission unavailable") from None


def relative(handler):
    base = os.environ["JUPYTERHUB_SERVICE_PREFIX"].rstrip("/")
    return handler.request.path.removeprefix(base)


class CollaborationIdentityProvider(JupyterHubIdentityProvider):
    async def get_user(self, handler):
        user = await super().get_user(handler)
        if user is None:
            return None
        handler.current_user = user
        path = relative(handler)
        if (
            path in {"/api/jarvis/snapshot", "/api", "/api/status"}
            and control(handler)
            and user.username == settings()["account"]
        ):
            return user
        # Limit authenticated routes as well as authorizer resources; several
        # upstream extension/UI handlers do not invoke an Authorizer themselves.
        reads = (
            "/api",
            "/lab",
            "/lab/",
            "/static/",
            "/lab/static/",
            "/api/contents",
            "/api/contents/",
            "/api/collaboration/",
            "/api/me",
            "/api/status",
            "/api/kernelspecs",
            "/api/kernels",
            "/api/sessions",
            "/api/terminals",
            "/api/config/",
            "/api/translations/",
            "/api/settings/",
            "/lab/api/",
            "/api/events/",
            "/api/metrics/v1",
            "/metrics",
        )
        allowed = handler.request.method in {"GET", "HEAD"} and any(
            path == p or (p.endswith("/") and path.startswith(p)) for p in reads
        )
        allowed |= (
            handler.request.method == "PUT"
            and path == "/api/collaboration/session/" + settings()["filename"]
        )
        # JupyterLab persists layouts/preferences independently of source files.
        allowed |= handler.request.method in {"PUT", "PATCH"} and path.startswith(
            ("/lab/api/settings/", "/lab/api/workspaces/")
        )
        if not allowed:
            raise web.HTTPError(403, "Editing room route denied")
        await permit(handler)
        return user


class CollaborationAuthorizer(JupyterHubAuthorizer):
    async def is_authorized(self, handler, user, action, resource):
        if relative(handler) in {"/api/jarvis/snapshot", "/api", "/api/status"} and control(
            handler
        ):
            return control(handler) and user.username == settings()["account"]
        if not super().is_authorized(handler, user, action, resource):
            return False
        await permit(handler)
        if resource == "contents":
            return action == "read" or isinstance(handler, GuardedSession)
        return action == "read" and resource in {
            "api",
            "config",
            "kernelspecs",
            "identity",
            "events",
            "metrics",
        }


class SingleNotebookContents(AsyncFileContentsManager):
    def check(self, path, *, root=False):
        if path != settings()["filename"] and not (root and path in {"", "/"}):
            raise web.HTTPError(403, "Only the approved notebook is available")

    async def get(self, path, content=True, type=None, format=None, require_hash=False):
        path = path.strip("/")
        self.check(path, root=True)
        model = await super().get(path, content, type, format, require_hash)
        if model["type"] == "directory" and content:
            model["content"] = [x for x in model["content"] if x["path"] == settings()["filename"]]
        return model

    async def save(self, model, path=""):
        path = path.strip("/")
        self.check(path)
        if model.get("type") != "notebook":
            raise web.HTTPError(403)
        if "content" in model:
            model = dict(model, content=json.loads(notebook(json.dumps(model["content"]).encode())))
        return await super().save(model, path)

    async def file_exists(self, path):
        return path == settings()["filename"] and await super().file_exists(path)

    async def dir_exists(self, path):
        return path in {"", "/"}

    async def delete_file(self, path):
        raise web.HTTPError(403)

    async def rename_file(self, old_path, new_path):
        raise web.HTTPError(403)

    async def new_untitled(self, path="", type="", ext=""):
        raise web.HTTPError(403)

    async def create_checkpoint(self, path):
        self.check(path)
        # Upstream file saves request a local checkpoint; durable checkpoints
        # are immutable database publications made by the trusted Hub instead.
        from datetime import UTC, datetime

        return {"id": "retained-by-hub", "last_modified": datetime.now(UTC)}


class GuardedSession(DocSessionHandler):
    @web.authenticated
    @authorized
    async def put(self, path):
        if path != settings()["filename"] or len(self.request.body) > 512:
            raise web.HTTPError(403)
        body = json_body(self, 512, native_session=True)
        if body != {"format": "json", "type": "notebook"}:
            raise web.HTTPError(400)
        return await super().put(path)


@dataclass(eq=False)
class Barrier:
    reached: asyncio.Event = field(default_factory=asyncio.Event)
    release: asyncio.Event = field(default_factory=asyncio.Event)


class RoomState:
    def __init__(self):
        self.gate = asyncio.Lock()
        self.connections = set()
        self.awareness_owners = {}


def state(handler):
    return handler.settings.setdefault("jarvis_collaboration", RoomState())


def presence(message, actor, connection, owners):
    """Bind every awareness identity/client ID to its authenticated connection."""
    decoder = Decoder(read_message(message[1:]))
    count = decoder.read_var_uint()
    if count > 16:
        raise ValueError("presence count exceeded")
    updates = []
    for _ in range(count):
        client = decoder.read_var_uint()
        clock = decoder.read_var_uint()
        value = json.loads(decoder.read_var_string())
        if client in owners and owners[client] is not connection:
            # Maintained Yjs clients relay peers' awareness updates. Ignore
            # echoes and attempted foreign mutations without disconnecting
            # legitimate relays or changing their authenticated attribution.
            continue
        if value is None and client not in owners:
            continue
        owners[client] = connection
        if value is not None:
            if not isinstance(value, dict):
                raise ValueError
            value["user"] = {
                "username": actor,
                "name": actor,
                "display_name": actor,
                "initials": actor[:2].upper(),
                "color": "#376da3",
            }
        updates.append((client, clock, value))
    if decoder.length != 0:
        raise ValueError
    output = Encoder()
    output.write_var_uint(len(updates))
    for client, clock, value in updates:
        output.write_var_uint(client)
        output.write_var_uint(clock)
        # pycrdt Encoder.write_var_string currently counts Unicode characters,
        # not UTF-8 bytes. Escape Unicode so protocol lengths remain byte-exact.
        output.write_var_string(json.dumps(value, ensure_ascii=True))
    return create_awareness_message(output.to_bytes())


class GuardedSocket(YDocWebSocketHandler):
    @property
    def max_message_size(self):
        return 8_000_000

    def check_origin(self, origin):
        public = urlsplit(os.environ.get("JUPYTERHUB_PUBLIC_URL", ""))
        supplied = urlsplit(origin)
        expected_host = public.netloc or self.request.host
        expected_scheme = public.scheme or self.request.protocol
        allowed = (
            supplied.netloc.lower() == expected_host.lower()
            and supplied.scheme == expected_scheme
            and not supplied.username
            and not supplied.password
        )
        if not allowed:
            safe_event(self, "origin")
        return allowed

    async def prepare(self):
        user = await self.identity_provider.get_user(self)
        if user is None:
            raise web.HTTPError(403)
        self.current_user = user
        await permit(self)
        room = room_id_from_encoded_path(self.request.path)
        if room != "JupyterLab:globalAwareness":
            try:
                form, kind, fileid = decode_file_path(room)
                if (form, kind) != ("json", "notebook") or self.settings[
                    "file_id_manager"
                ].get_path(fileid) != settings()["filename"]:
                    raise ValueError
                session = self.get_query_argument("sessionId", "")
                if session != SERVER_SESSION:
                    denied, _ = check_session_compatibility(
                        self.settings["contents_manager"].root_dir,
                        session,
                        YDOC_SERVER_VERSION,
                        session_store_path=self.settings["collaborative_session_store_path"],
                    )
                    if denied:
                        raise ValueError
            except Exception:
                raise web.HTTPError(409, "Reload the restored collaboration document") from None
        await super().prepare()
        self._message_queue: asyncio.Queue = asyncio.Queue(maxsize=32)

    async def open(self, room_id):
        await super().open(room_id)
        try:
            await permit(self, record=True)
        except Exception as error:
            safe_event(self, "connect", error)
            self.close(1008, "Collaboration permission ended")
            return
        state(self).connections.add(self)
        self._revocation = asyncio.create_task(self.watch())

    async def watch(self):
        try:
            while self.ws_connection is not None:
                await asyncio.sleep(1)
                await permit(self)
        except Exception as error:
            safe_event(self, "revocation", error)
            self.close(1008, "Collaboration permission ended")

    async def on_message(self, message):
        try:
            async with state(self).gate:
                await permit(self)
                if (
                    not isinstance(message, bytes)
                    or not message
                    or len(message) > self.max_message_size
                ):
                    raise ValueError
                if message[0] == 1:
                    message = presence(
                        message,
                        self.current_user.username,
                        self,
                        state(self).awareness_owners.setdefault(self._room_id, {}),
                    )
                queued = getattr(self, "_queued_bytes", 0)
                if self._message_queue.full() or queued + len(message) > 16_000_000:
                    raise ValueError
                self._queued_bytes = queued + len(message)
                await super().on_message(message)
        except Exception as error:
            safe_event(self, "update", error)
            self.close(1008, "Collaboration update denied")

    async def __anext__(self):
        while True:
            message = await self._message_queue.get()
            if isinstance(message, Barrier):
                message.reached.set()
                await message.release.wait()
                continue
            if not message:
                raise StopAsyncIteration
            self._queued_bytes = max(0, getattr(self, "_queued_bytes", 0) - len(message))
            try:
                await permit(self)
            except Exception:
                self.close(1008, "Collaboration permission ended")
                raise StopAsyncIteration from None
            return message

    def on_close(self):
        self._closed = True
        state(self).connections.discard(self)
        owners = state(self).awareness_owners.get(self._room_id, {})
        removed = [key for key, connection in owners.items() if connection is self]
        if self.room is not None:
            with suppress(Exception):
                self.room.awareness.remove_awareness_states(removed, "local")
        for client in removed:
            del owners[client]
        task = getattr(self, "_revocation", None)
        if task:
            task.cancel()
        # A full queue must not prevent termination of the maintained serve loop.
        if self._message_queue.full():
            self._message_queue.get_nowait()
        super().on_close()


class SnapshotHandler(APIHandler):
    auth_resource = "contents"

    @web.authenticated
    @authorized
    async def get(self):
        if not control(self) or self.current_user.username != settings()["account"]:
            raise web.HTTPError(403)
        runtime = state(self)
        barriers = []
        async with runtime.gate:
            try:

                async def closing_drained():
                    # A closed transport can still have accepted updates in its
                    # maintained serve loop. Let them drain (or be rejected by
                    # fresh authorization) before selecting the live barriers.
                    while any(
                        getattr(client, "_closed", False)
                        for room in self.settings["jarvis_ydoc"].ywebsocket_server.rooms.values()
                        if isinstance(room, DocumentRoom)
                        for client in room.clients
                    ):
                        await asyncio.sleep(0.01)

                await asyncio.wait_for(closing_drained(), timeout=5)
                sockets = [
                    s
                    for s in runtime.connections
                    if isinstance(s.room, DocumentRoom) and s in s.room.clients
                ]
                for socket in sockets:
                    barrier = Barrier()
                    barriers.append(barrier)
                    await asyncio.wait_for(socket._message_queue.put(barrier), timeout=5)
                await asyncio.wait_for(
                    asyncio.gather(*(b.reached.wait() for b in barriers)), timeout=10
                )
                if sockets:
                    room = sockets[0].room
                else:
                    # A retained room can outlive its last connection. Read that
                    # room if present; never snapshot stale autosave bytes.
                    room = next(
                        (
                            r
                            for r in self.settings["jarvis_ydoc"].ywebsocket_server.rooms.values()
                            if isinstance(r, DocumentRoom)
                        ),
                        None,
                    )
                path = Path(self.contents_manager.root_dir, settings()["filename"])
                body = (
                    await consistent_source(room, path)
                    if room is not None
                    else notebook(path.read_bytes())
                )
                self.set_header("Content-Type", "application/octet-stream")
                self.finish(body)
            finally:
                for barrier in barriers:
                    barrier.release.set()


async def consistent_source(room, path):
    body = notebook(json.dumps(await room._document.aget()).encode())
    # Platform checks must not manufacture source-write activity and defeat the
    # independent idle watchdog. Flush only a model that differs from disk.
    if body != notebook(path.read_bytes()):
        # Use the maintained manual-save entry point: it cancels/drains the
        # pending debounced save through FileLoader's shielded write/lock.
        # A direct parallel _maybe_save_document(None) can race that task.
        task = room._save_to_disc()
        if task is None:
            raise web.HTTPError(409, "Room source is still initializing")
        await asyncio.wait_for(task, timeout=10)
    if body != notebook(path.read_bytes()):
        raise web.HTTPError(409, "Room save did not converge")
    return body


class EmptyHandler(APIHandler):
    @web.authenticated
    async def get(self):
        self.finish("[]")


class NoKernelsHandler(APIHandler):
    @web.authenticated
    async def get(self):
        self.finish({"default": "", "kernelspecs": {}})


class DeniedHandler(APIHandler):
    async def prepare(self, *, _redirect_to_login=True):
        raise web.HTTPError(403, "Editing room surface denied")


class RoomLogFilter(logging.Filter):
    """No arbitrary source, protocol bytes, tokens or exception text in room logs."""

    def filter(self, record):
        error = (
            record.exc_info[0].__name__
            if record.exc_info and record.exc_info[0]
            else getattr(record, "jarvis_error", "event")
        )
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", error):
            error = "event"
        event = getattr(record, "jarvis_event", "event")
        if event not in {"authorize", "connect", "update", "origin", "revocation"}:
            event = "event"
        code = getattr(record, "jarvis_code", 0)
        if not isinstance(code, int) or not 100 <= code <= 599:
            code = 0
        record.jarvis_error = error
        record.msg = "collaboration_log %s kind=%s event=%s http_status=%s at=%s:%s"
        record.args = (record.levelname, error, event, code, record.filename, record.lineno)
        record.exc_info = record.exc_text = record.stack_info = None
        return True


class CollaborationExtension(YDocExtension):
    name = "jobs.common.collaboration.server"

    def initialize(self):
        super().initialize()
        for handler in self.serverapp.log.handlers:
            handler.addFilter(RoomLogFilter())

    def initialize_handlers(self):
        super().initialize_handlers()
        self.serverapp.web_app.settings["jarvis_ydoc"] = self
        replacements = []
        for spec in self.handlers:  # type: ignore[has-type]
            pattern, handler, *kwargs = spec
            if handler is YDocWebSocketHandler:
                replacements.append((pattern, GuardedSocket, *kwargs))
            elif handler is DocSessionHandler:
                replacements.append((pattern, GuardedSession, *kwargs))
            else:
                replacements.append((pattern, DeniedHandler))
        self.handlers = replacements + [
            (r"/api/jarvis/snapshot", SnapshotHandler),
            (r"/api/kernelspecs", NoKernelsHandler),
            (r"/api/(?:kernels|sessions|terminals)", EmptyHandler),
            (r"/(?:proxy|marimo|terminals|nbconvert)(?:/.*)?", DeniedHandler),
        ]


def _jupyter_server_extension_points():
    return [{"module": __name__, "app": CollaborationExtension}]
