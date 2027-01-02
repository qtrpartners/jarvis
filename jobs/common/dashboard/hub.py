"""Current native viewer grants and individually scoped managed app routes."""

from __future__ import annotations

import asyncio
import re
import uuid
from urllib.parse import quote, urlsplit

import psycopg
from jupyterhub.apihandlers.base import APIHandler
from jupyterhub.handlers.base import BaseHandler, PrefixRedirectHandler
from jupyterhub.scopes import has_scope, needs_scope
from jupyterhub.user import User
from tornado import web

from jobs.common.dashboard.broker import DashboardBroker
from jobs.common.dashboard.pins import ReleasePin
from jobs.common.resources import ResourceError
from jobs.common.workspaces.execution import NotAdmitted, run
from jobs.common.workspaces.models import WorkspaceConcurrencyError, WorkspaceError

DASHBOARDS: DashboardBroker | None = None


def dashboards():
    if DASHBOARDS is None:
        raise web.HTTPError(404)
    return DASHBOARDS


def is_viewer_account(account):
    with dashboards().registry() as registry:
        return registry.is_viewer_account(account)


class UnavailableViewerHandler(PrefixRedirectHandler):
    """Deny dashboard traffic that falls through a missing backend proxy route."""

    async def prepare(self):
        # Viewer-host cookies cannot authenticate a Hub request here. This is
        # only a denial: persistent native membership never grants access or
        # starts a server. Do not depend on an already-retired session row.
        self.set_header("Cache-Control", "no-store")
        try:
            async with asyncio.timeout(1):
                unavailable = await run(is_viewer_account, self.path_args[0], timeout=1)
        except (TimeoutError, WorkspaceError, psycopg.Error, web.HTTPError):
            unavailable = True
        if unavailable:
            self.set_status(503)
            self.set_header("Content-Type", "text/plain; charset=utf-8")
            self.finish("Dashboard unavailable")
            return
        await super().prepare()

    def get(self, account):
        # A non-dashboard account retains JupyterHub's normal canonical redirect.
        return super().get()


def synchronization_records():
    service = dashboards()
    with service.registry() as registry:
        records = []
        for account in registry.users():
            record = registry.account(account, live=False)
            live = service.individual_allowed(
                record["viewer"], registry=registry
            ) and registry.allowed(record["viewer"], record["app"])
            records.append((account, record["viewer"], live))
        return records


def apply_synchronization(db, users, records):
    from jobs.common.workspaces.projection import apply

    apply(
        db,
        users,
        [
            (account, "dash-" + account, [viewer] if live else [])
            for account, viewer, live in records
        ],
    )


async def synchronize(db, users):
    records = await run(synchronization_records)
    apply_synchronization(db, users, records)


def actor(handler):
    user = handler.current_user
    scope = "read:users" if handler.request.method == "GET" else "servers"
    if not isinstance(user, User) or not has_scope(
        f"{scope}!user={user.name}", handler.parsed_scopes, db=handler.db
    ):
        raise web.HTTPError(403)
    return user.name


def viewer_native(person, identifier):
    service = dashboards()
    with service.registry() as registry:
        if not service.individual_allowed(person, registry=registry):
            raise web.HTTPError(403)
        return registry.viewer_account(person, identifier)


async def viewer(handler, identifier):
    person = actor(handler)
    try:
        account = await run(viewer_native, person, identifier)
        if actor(handler) != person:
            raise web.HTTPError(403)
        return account
    except (WorkspaceError, psycopg.Error):
        raise web.HTTPError(403, "Dashboard unavailable") from None


def release_pin(handler):
    values = {
        key: handler.get_query_argument(key, None) for key in ("release", "generation", "sha256")
    }
    if all(value is None for value in values.values()):
        return None
    try:
        return ReleasePin.model_validate(values)
    except ValueError:
        raise web.HTTPError(400, "Invalid dashboard release pin") from None


def native_pin(identifier, person, pin):
    service = dashboards()
    if not service.individual_allowed(person):
        raise WorkspaceError("dashboard unavailable")
    with service.registry() as registry:
        account = registry.viewer_account(person, identifier)
        record = registry.account(account)
        row = registry.db.execute(
            "SELECT sha256 FROM dashboard_release WHERE id=%s AND app_id=%s",
            (record["release"], identifier),
        ).fetchone()
        if not row or (record["release"], record["version"], row[0]) != (
            pin.release,
            pin.generation,
            pin.sha256,
        ):
            raise WorkspaceError("dashboard exact release unavailable")


async def check_release_pin(handler, identifier):
    pin = getattr(handler, "expected_release", None)
    if pin is None:
        return
    person = actor(handler)
    try:
        await run(native_pin, identifier, person, pin)
    except WorkspaceError:
        raise web.HTTPError(404, "Dashboard exact release unavailable") from None
    except psycopg.Error:
        raise web.HTTPError(503, "Dashboard authority unavailable") from None


def viewer_url(bot, sid):
    if not isinstance(sid, str) or not sid:
        raise web.HTTPError(503, "Dashboard session unavailable")
    return bot.url + "dashboard/sessions/" + quote(sid, safe="") + "/"


def account_details(account):
    with dashboards().registry() as registry:
        record = registry.account(account)
        return record, registry.release(record["release"])


def cold_capacity(identifier):
    with dashboards().registry() as registry:
        return registry.cold_capacity(identifier)


def starting_account(person, account):
    service = dashboards()
    with service.registry() as registry:
        record = registry.account(account)
        if record["viewer"] != person or not service.individual_allowed(person, registry=registry):
            raise web.HTTPError(403)


def management(person, function, *args):
    if not dashboards().individual_allowed(person):
        raise web.HTTPError(403)
    return function(person, *args)


def cancel_candidate(person, service, identifier, request):
    if not dashboards().individual_allowed(person):
        raise web.HTTPError(403)
    return service.call(
        "SELECT dashboard_candidate_cancel(%s,%s,%s,%s)",
        (service.config.hub, person, identifier, request),
    )


async def current_viewer_ready(bot, identifier, account, *, stable=False):
    """Hub readiness alone can still describe a superseded release."""
    if bot is None or not bot.spawner.ready:
        return False
    spawner = bot.spawner
    sid = spawner.workspace_session
    if not sid:
        return False
    try:
        binding = await run(authorize_native, identifier, sid)
    except WorkspaceError:
        binding = None
    except psycopg.Error:
        raise web.HTTPError(503, "Dashboard readiness unavailable") from None
    # Another request may have started or stopped this account during the SQL
    # read. Never use an earlier decision to stop its replacement session.
    if spawner.workspace_session != sid or spawner.pending:
        if (
            stable
            and spawner.pending != "stop"
            and not (spawner.workspace_session is None and not spawner.ready)
        ):
            raise web.HTTPError(409, "Dashboard is starting or stopping")
        return False
    if binding and binding["account"] != account:
        raise web.HTTPError(503, "Dashboard readiness unavailable")
    return bool(spawner.ready and binding)


def native_cleanup_pending(identifier, account):
    """A stopped Hub spawner can still have a native admission claim being cleaned."""
    try:
        with dashboards().registry() as registry:
            record = registry.account(account)
            own = [row for row in registry.sessions() if row["username"] == account]
            if not own:
                return False
            if len(own) != 1:
                raise web.HTTPError(503, "Dashboard cleanup unavailable")
            try:
                binding = registry.session_binding(own[0]["id"])
            except WorkspaceError:
                # A concurrent cleanup can remove the row after the first read.
                if not any(row["username"] == account for row in registry.sessions()):
                    return False
                raise web.HTTPError(409, "Dashboard is starting or stopping") from None
            if binding["account"] != account or binding["app"] != identifier:
                raise web.HTTPError(503, "Dashboard cleanup unavailable")
            if (binding["release"], binding["version"]) == (record["release"], record["version"]):
                # A different controller/request owns a current session. Never
                # stop it on behalf of a stale local Hub observation.
                raise web.HTTPError(409, "Dashboard is starting or stopping")
            return True
    except psycopg.Error:
        raise web.HTTPError(503, "Dashboard cleanup unavailable") from None


class StartingAccount(BaseHandler):
    async def refresh_auth(self, user, force=False):
        if getattr(self, "_starting_account", None) != user.name:
            return await super().refresh_auth(user, force=force)
        # Only an authenticated human, checked against fresh native grants, may
        # start their bound app account. It never becomes a PAM/OIDC identity.
        person = actor(self)
        await run(starting_account, person, user.name)
        if actor(self) != person or getattr(self, "_starting_account", None) != user.name:
            raise web.HTTPError(403)
        return user

    async def start_viewer(self, identifier):
        await check_release_pin(self, identifier)
        account = await viewer(self, identifier)
        await synchronize(self.db, self.users)
        bot = self.users[account]
        record, release = await run(account_details, account)
        limit = release.limits.cold_seconds
        deadline = asyncio.get_running_loop().time() + limit
        self._starting_account = account
        try:
            # GET only renders a form. This authorized POST serializes with
            # background cleanup, using one deadline for cleanup and startup.
            async with asyncio.timeout_at(deadline):
                while True:
                    await check_release_pin(self, identifier)
                    if await viewer(self, identifier) != account:
                        raise web.HTTPError(403)
                    if bot.spawner.pending == "stop":
                        await asyncio.sleep(0.05)
                        if await viewer(self, identifier) != account:
                            raise web.HTTPError(403)
                        continue
                    if bot.spawner.pending:
                        raise web.HTTPError(409, "Dashboard is starting or stopping")
                    if await current_viewer_ready(bot, identifier, account, stable=True):
                        break
                    if bot.spawner.pending == "stop":
                        continue
                    if bot.spawner.pending:
                        raise web.HTTPError(409, "Dashboard is starting or stopping")
                    spawner = bot.spawner
                    sid = spawner.workspace_session
                    native_pending = await run(native_cleanup_pending, identifier, account)
                    if await viewer(self, identifier) != account:
                        raise web.HTTPError(403)
                    current = bot.spawner
                    if current is not spawner or current.workspace_session != sid:
                        if current.pending and current.pending != "stop":
                            raise web.HTTPError(409, "Dashboard is starting or stopping")
                        continue
                    if current.pending == "stop":
                        continue
                    if current.pending:
                        raise web.HTTPError(409, "Dashboard is starting or stopping")
                    if current.ready:
                        future = await self.stop_single_user(bot)
                        if future is not None:
                            await asyncio.shield(future)
                        if bot.spawner.ready or bot.spawner.pending:
                            raise web.HTTPError(503, "Dashboard cleanup unavailable")
                        continue
                    if native_pending:
                        await asyncio.sleep(0.05)
                        continue
                    if not await run(cold_capacity, identifier):
                        raise web.HTTPError(
                            429, "Dashboard cold-start capacity is busy; retry later"
                        )
                    if await viewer(self, identifier) != account:
                        raise web.HTTPError(403)
                    # The maintained call can return at slow_spawn_timeout
                    # while its supervised startup/proxy future is pending.
                    try:
                        await self.spawn_single_user(bot)
                        future = bot.spawner._spawn_future
                        if future is not None:
                            await asyncio.shield(future)
                    except WorkspaceConcurrencyError as error:
                        await viewer(self, identifier)
                        if not error.same_account:
                            raise web.HTTPError(
                                429, "Dashboard viewer capacity is busy; retry later"
                            ) from None
                        # Admission can race cleanup after the preceding read.
                        # Recheck fresh native state inside the same deadline;
                        # a current replacement is rejected by the next read.
                        await asyncio.sleep(0.05)
                        continue
                    if not await current_viewer_ready(bot, identifier, account, stable=True):
                        raise web.HTTPError(503, "Dashboard readiness unavailable")
                    break
                # A final fresh binding checks the current release/session after
                # the last await, within the original cold-start deadline.
                if await viewer(self, identifier) != account:
                    raise web.HTTPError(403)
                if not await current_viewer_ready(bot, identifier, account, stable=True):
                    raise web.HTTPError(503, "Dashboard readiness unavailable")
        except TimeoutError:
            raise web.HTTPError(503, "Dashboard readiness exceeded its bound") from None
        except (WorkspaceError, ResourceError):
            # Native claim races and resource-policy denials remain bounded.
            # Recheck current authorization and capacity before reporting busy.
            await viewer(self, identifier)
            try:
                capacity = await run(cold_capacity, identifier)
            except (WorkspaceError, psycopg.Error):
                raise web.HTTPError(503, "Dashboard startup unavailable") from None
            if not capacity:
                raise web.HTTPError(
                    429, "Dashboard cold-start capacity is busy; retry later"
                ) from None
            raise web.HTTPError(503, "Dashboard startup unavailable") from None
        finally:
            self._starting_account = None
        sid = bot.spawner.workspace_session
        # Recheck after an asynchronous cold start. Revocation during startup
        # never yields an authorized route from an earlier decision.
        if await viewer(self, identifier) != account:
            raise web.HTTPError(403)
        await check_release_pin(self, identifier)
        return viewer_url(bot, sid)


class DashboardPage(StartingAccount):
    @web.authenticated
    async def get(self, identifier):
        self.expected_release = release_pin(self)
        await check_release_pin(self, identifier)
        account = await viewer(self, identifier)
        await synchronize(self.db, self.users)
        if await viewer(self, identifier) != account:
            raise web.HTTPError(403)
        bot = self.users[account]
        destination = urlsplit(bot.url)
        origin = destination.scheme + "://" + destination.netloc
        self.set_header("Cache-Control", "no-store")
        self.set_header(
            "Content-Security-Policy",
            "default-src 'none'; form-action 'self' " + origin + "; frame-ancestors 'none'",
        )
        if await current_viewer_ready(bot, identifier, account):
            sid = bot.spawner.workspace_session
            await check_release_pin(self, identifier)
            self.redirect(viewer_url(bot, sid))
            return
        self.set_header("Content-Type", "text/html; charset=utf-8")
        self.finish(
            "<!doctype html><meta charset=utf-8><title>Research dashboard</title>"
            "<h1>Research dashboard</h1><p>Session state resets on reconnect or deployment.</p>"
            '<form method="post">'
            + self.xsrf_form_html()
            + '<button type="submit">Open dashboard</button></form>'
        )

    @web.authenticated
    async def post(self, identifier):
        self.expected_release = release_pin(self)
        await check_release_pin(self, identifier)
        if len(self.request.body) > 8192:
            raise web.HTTPError(400)
        self.redirect(await self.start_viewer(identifier))


class DashboardHandler(StartingAccount, APIHandler):
    @needs_scope("read:users", post_filter=True)
    async def get(self, identifier):
        account = await viewer(self, identifier)
        record, release = await run(account_details, account)
        bot = self.users.get(account)
        self.set_header("Cache-Control", "no-store")
        ready = await current_viewer_ready(bot, identifier, account)
        if await viewer(self, identifier) != account:
            raise web.HTTPError(403)
        current, _ = await run(account_details, account)
        if (current["release"], current["version"]) != (record["release"], record["version"]):
            raise web.HTTPError(409, "Dashboard changed; retry with current state")
        self.finish(
            {
                "app": identifier,
                "release": record["release"],
                "version": record["version"],
                "state": ("running" if ready else "stopped"),
                "state_notice": release.state_notice,
                "data_disclosure": release.data_disclosure,
                "url": "/hub/dashboards/" + identifier,
            }
        )

    @needs_scope("servers", post_filter=True)
    async def post(self, identifier):
        body = self.get_json_body()
        if len(self.request.body) > 256 or body not in ({"action": "start"}, {"action": "stop"}):
            raise web.HTTPError(400)
        if body["action"] == "start":
            self.finish({"state": "running", "url": await self.start_viewer(identifier)})
            return
        account = await viewer(self, identifier)
        bot = self.users.get(account)
        if bot and bot.spawner.pending:
            raise web.HTTPError(409)
        if bot and bot.spawner.ready:
            future = await self.stop_single_user(bot)
            if future is not None:
                await asyncio.shield(future)
        if await viewer(self, identifier) != account:
            raise web.HTTPError(403)
        if bot and (bot.spawner.ready or bot.spawner.pending):
            raise web.HTTPError(409, "Dashboard changed during stop")
        self.finish({"state": "stopped"})


class ReleaseHandler(APIHandler):
    """Owner management is distinct from a dashboard's view grant."""

    @needs_scope("read:users", post_filter=True)
    async def get(self, identifier):
        from jobs.common.dashboard.lifecycle import Lifecycle

        person = actor(self)
        try:
            result = await run(management, person, Lifecycle(dashboards()).status, identifier)
        except (WorkspaceError, psycopg.Error, ValueError):
            raise web.HTTPError(403, "Dashboard management unavailable") from None
        self.set_header("Cache-Control", "no-store")
        self.finish(result)

    @needs_scope("servers", post_filter=True)
    async def post(self, identifier):
        from jobs.common.dashboard.lifecycle import Lifecycle

        person = actor(self)
        if len(self.request.body) > 1024:
            raise web.HTTPError(400)
        body = self.get_json_body()
        service = Lifecycle(dashboards())
        try:
            if not isinstance(body, dict):
                raise ValueError
            action = body.get("action")
            if action in {"publish", "rollback"}:
                if set(body) != {"action", "review", "expected_version", "request"}:
                    raise ValueError
                if not re.fullmatch(r"[0-9a-f]{32}", body["review"]):
                    raise ValueError
            elif action == "unpublish":
                if set(body) != {"action", "expected_version", "request"}:
                    raise ValueError
            elif action == "cancel":
                if set(body) != {"action", "request"}:
                    raise ValueError
            else:
                raise ValueError
            if not isinstance(body["request"], str) or not re.fullmatch(
                r"[0-9a-f]{32}", body["request"]
            ):
                raise ValueError
            if action != "cancel" and (
                type(body["expected_version"]) is not int
                or not 0 <= body["expected_version"] <= 2**53
            ):
                raise ValueError
            if action == "cancel":
                await run(
                    cancel_candidate,
                    person,
                    service,
                    identifier,
                    body["request"],
                    lane="control",
                )
                self.finish({"state": "cancellation_requested", "request": body["request"]})
            elif action == "unpublish":
                self.finish(
                    await run(
                        management,
                        person,
                        service.unpublish,
                        identifier,
                        body["expected_version"],
                        body["request"],
                        lane="lifecycle",
                    )
                )
            else:
                self.finish(
                    await run(
                        management,
                        person,
                        service.publish,
                        identifier,
                        body["review"],
                        body["expected_version"],
                        body["request"],
                        lane="lifecycle",
                    )
                )
        except (ValueError, TypeError, KeyError):
            raise web.HTTPError(400, "Invalid dashboard operation") from None
        except (WorkspaceError, psycopg.Error):
            raise web.HTTPError(409, "Dashboard operation unresolved; inspect status") from None


def authorize_native(identifier, sid):
    """Fresh SQL checks run away from the shared Hub event loop."""
    service = dashboards()
    with service.registry() as registry:
        binding = registry.authorize_session(identifier, sid)
        if not service.individual_allowed(binding["viewer"], registry=registry):
            raise WorkspaceError("dashboard viewer unavailable")
    return binding


def backend_event(identifier, sid, caller, body):
    service = dashboards()
    with service.registry() as registry:
        binding = registry.authorize_session(identifier, sid)
        if caller != binding["account"] or not service.individual_allowed(
            binding["viewer"], registry=registry
        ):
            raise web.HTTPError(403)
        if body == {"event": "widget"}:
            import os

            path = service.config.root / "sessions" / sid / "activity"
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                os.utime(fd)
            finally:
                os.close(fd)
            return binding
        digest = registry.db.execute(
            "SELECT sha256 FROM dashboard_release WHERE id=%s", (binding["release"],)
        ).fetchone()[0]
        operation = "dashboard_" + body["event"] + ":" + body["query"]
        event_id = uuid.uuid5(uuid.NAMESPACE_OID, f"{service.config.hub}/{sid}/{operation}").hex
        registry.db.execute(
            "INSERT INTO workspace_event VALUES(%s,%s,%s,%s,%s,%s,%s,clock_timestamp()) "
            "ON CONFLICT(id) DO NOTHING",
            (event_id, service.config.hub, binding["viewer"], identifier, operation, sid, digest),
        )
        registry.db.commit()
        return binding


class AuthorizationHandler(APIHandler):
    async def authorize(self, identifier):
        person = self.current_user
        sid = self.get_query_argument("session", "")
        if not isinstance(person, User) or not re.fullmatch(r"[0-9a-f]{32}", sid):
            raise web.HTTPError(403)
        caller = person.name
        try:
            binding = await run(authorize_native, identifier, sid)
            account = binding["account"]
            if (
                not isinstance(self.current_user, User)
                or self.current_user.name != caller
                or caller not in {binding["viewer"], account}
                or not has_scope(
                    f"access:servers!server={account}/", self.parsed_scopes, db=self.db
                )
            ):
                raise web.HTTPError(403)
            return binding
        except (psycopg.Error, WorkspaceError, ValueError):
            raise web.HTTPError(403, "Dashboard permission unavailable") from None

    @needs_scope("access:servers", post_filter=True)
    async def get(self, identifier):
        self.set_header("Cache-Control", "no-store")
        self.finish(await self.authorize(identifier))

    @needs_scope("access:servers", post_filter=True)
    async def post(self, identifier):
        # Only the bound backend's private API credential may report platform
        # query/activity events. A human browser token cannot forge query audit.
        person = self.current_user
        sid = self.get_query_argument("session", "")
        if (
            not isinstance(person, User)
            or not re.fullmatch(r"[0-9a-f]{32}", sid)
            or len(self.request.body) > 256
            or not has_scope(
                f"access:servers!server={person.name}/", self.parsed_scopes, db=self.db
            )
        ):
            raise web.HTTPError(403)
        caller = person.name
        body = self.get_json_body()
        if body != {"event": "widget"} and not (
            isinstance(body, dict)
            and set(body) == {"event", "query"}
            and body["event"] in {"query_started", "query_finished"}
            and isinstance(body["query"], str)
            and re.fullmatch(r"[0-9a-f]{32}", body["query"])
        ):
            raise web.HTTPError(400)
        try:
            binding = await run(backend_event, identifier, sid, person.name, body)
        except NotAdmitted:
            # Only failed admission proves backend_event never ran. Generic
            # 503/deadline/cancellation responses must never carry this marker.
            self.set_status(503)
            self.set_header("X-Jarvis-Registry-Admission", "rejected")
            self.set_header("Cache-Control", "no-store")
            self.finish({"status": 503, "message": "Registry operation not admitted"})
            return
        except (psycopg.Error, WorkspaceError, ValueError):
            raise web.HTTPError(403, "Dashboard permission unavailable") from None
        if (
            not isinstance(self.current_user, User)
            or self.current_user.name != caller
            or not has_scope(f"access:servers!server={caller}/", self.parsed_scopes, db=self.db)
        ):
            raise web.HTTPError(403)
        self.set_header("Cache-Control", "no-store")
        self.finish(binding)
