"""Fixed run-mode proxy with fresh native grants and no editor/control routes."""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import os
import secrets
import time
from pathlib import Path
from urllib.parse import urlsplit

from jupyter_server.extension.application import ExtensionApp
from jupyter_server_proxy.config import ServerProcess
from jupyter_server_proxy.handlers import SuperviseAndProxyHandler
from jupyterhub.singleuser.extension import JupyterHubAuthorizer, JupyterHubIdentityProvider
from tornado import web
from tornado.httpclient import AsyncHTTPClient, HTTPClientError, HTTPRequest
from tornado.ioloop import PeriodicCallback

from jobs.common.dashboard.descriptor import SOURCE, settings
from jobs.common.dashboard.pins import runtime_relative, session_prefix

TOKEN = Path("/tmp/jarvis-dashboard-token")


class BoundaryLogFilter(logging.Filter):
    def filter(self, record):
        error = record.exc_info[0].__name__ if record.exc_info else "event"
        stage = getattr(record, "dashboard_stage", "event")
        status = getattr(record, "dashboard_status", 0)
        record.msg = "dashboard_boundary %s kind=%s stage=%s status=%s at=%s:%s"
        record.args = (record.levelname, error, stage, status, record.filename, record.lineno)
        record.exc_info = record.exc_text = record.stack_info = None
        return True


def rejected(handler, stage, error):
    handler.log.warning(
        "dashboard_boundary",
        exc_info=(type(error), error, error.__traceback__),
        extra={
            "dashboard_stage": stage,
            "dashboard_status": getattr(error, "status_code", getattr(error, "code", 0)),
        },
    )


def relative(handler):
    prefix = os.environ["JUPYTERHUB_SERVICE_PREFIX"].rstrip("/")
    path = handler.request.path.removeprefix(prefix)
    if path.startswith("/dashboard/sessions/"):
        try:
            return runtime_relative(path, settings()[1]["session_id"])
        except ValueError:
            raise web.HTTPError(404, "Dashboard exact session unavailable") from None
    return path


def control(handler):
    return hmac.compare_digest(
        handler.request.headers.get("Authorization", ""),
        "token " + os.environ["JUPYTERHUB_API_TOKEN"],
    )


def route_allowed(method, path, *, websocket=False):
    if websocket:
        return method == "GET" and path == "/dashboard/ws"
    if method in {"GET", "HEAD"}:
        return path in {
            "/dashboard/",
            "/dashboard/health",
            "/dashboard/healthz",
            "/dashboard/api/version",
        } or (
            path.startswith("/dashboard/assets/")
            and ".." not in path
            and "\\" not in path
            and "%" not in path
        )
    return method == "POST" and path == "/dashboard/api/kernel/set_ui_element_value"


def trusted_origin(handler, *, required=False):
    expected = urlsplit(os.environ["JUPYTERHUB_PUBLIC_URL"])
    origin = handler.request.headers.get("Origin")
    if handler.request.host.lower() != expected.netloc.lower():
        raise web.HTTPError(403, "Dashboard host denied")
    if required or origin is not None:
        actual = urlsplit(origin or "")
        if (
            (actual.scheme, actual.netloc.lower()) != (expected.scheme, expected.netloc.lower())
            or actual.path not in {"", "/"}
            or actual.query
            or actual.fragment
        ):
            raise web.HTTPError(403, "Dashboard origin denied")


def fixed_arguments(arguments, entrypoint):
    if any(key in arguments for key in ("filename", "token", "access_token")):
        raise web.HTTPError(403, "Dashboard query argument denied")
    if "file" in arguments and arguments["file"] != [str(SOURCE / entrypoint).encode()]:
        raise web.HTTPError(403, "Dashboard file selector denied")


async def authorize(token, *, person=None):
    body, claims, _ = settings()
    binding = body["binding"]
    if person is not None and person != binding["viewer"]:
        raise web.HTTPError(403)
    # Match the existing native authority lane's five-second budget. Capacity
    # rejection is not a negative grant: retry only that read-only 503, always
    # through fresh native checks, and never renew this original deadline.
    expires = time.monotonic() + 5
    for attempt in range(6):
        remaining = expires - time.monotonic()
        if remaining <= 0:
            break
        request = HTTPRequest(
            os.environ["JUPYTERHUB_API_URL"].rstrip("/")
            + f"/dashboards/{binding['app']}/authorize?session={claims['session_id']}",
            headers={"Authorization": "token " + token},
            request_timeout=remaining,
            connect_timeout=min(1, remaining),
            follow_redirects=False,
        )
        try:
            result = json.loads((await AsyncHTTPClient().fetch(request)).body)
            if result != binding | {"account": body["account"]}:
                raise ValueError
            return result
        except HTTPClientError as error:
            if error.code != 503 or attempt == 5:
                break
            await asyncio.sleep(min(0.1 * (attempt + 1), max(0, expires - time.monotonic())))
        except Exception:
            break
    raise web.HTTPError(403, "Dashboard permission unavailable") from None


async def permit(handler):
    if handler.current_user is None:
        raise web.HTTPError(403)
    token = handler.identity_provider.hub_auth.get_token(handler)
    if not token:
        raise web.HTTPError(403)
    return await authorize(token, person=handler.current_user.username)


async def record_activity(body, claims):
    # A rejected admission is the only response proving this native operation
    # never ran. A timeout or generic 503 is uncertain and must not be retried.
    expires = time.monotonic() + 5
    for attempt in range(6):
        remaining = expires - time.monotonic()
        if remaining <= 0:
            break
        request = HTTPRequest(
            os.environ["JUPYTERHUB_API_URL"].rstrip("/")
            + f"/dashboards/{body['binding']['app']}/authorize?session={claims['session_id']}",
            method="POST",
            body=b'{"event":"widget"}',
            headers={
                "Authorization": "token " + os.environ["JUPYTERHUB_API_TOKEN"],
                "Content-Type": "application/json",
            },
            request_timeout=remaining,
            connect_timeout=min(1, remaining),
            follow_redirects=False,
        )
        try:
            result = json.loads((await AsyncHTTPClient().fetch(request)).body)
            if result != body["binding"] | {"account": body["account"]}:
                raise ValueError("Dashboard activity binding unavailable")
            return
        except HTTPClientError as error:
            if (
                error.code != 503
                or error.response is None
                or error.response.headers.get("X-Jarvis-Registry-Admission") != "rejected"
                or attempt == 5
            ):
                raise
            await asyncio.sleep(min(0.1 * (attempt + 1), max(0, expires - time.monotonic())))
    raise HTTPClientError(599, "Dashboard activity admission deadline exceeded")


async def authorize_request(handler):
    # Identity and proxy preparation belong to the same HTTP request. Each
    # new handler verifies native authority once. Socket events/rechecks call
    # permit() directly and never reuse this handshake-only marker.
    if not getattr(handler, "_dashboard_request_authorized", False):
        started = time.monotonic()
        await permit(handler)
        handler._dashboard_authority_seconds = time.monotonic() - started
        handler._dashboard_request_authorized = True


class DashboardIdentityProvider(JupyterHubIdentityProvider):
    async def get_user(self, handler):
        try:
            return await self._checked_user(handler)
        except Exception as error:
            rejected(handler, "identity", error)
            raise

    async def _checked_user(self, handler):
        user = await super().get_user(handler)
        if user is None:
            return None
        handler.current_user = user
        body, _, _ = settings()
        path = relative(handler)
        if (
            path in {"/api", "/api/status"}
            and control(handler)
            and user.username == body["account"]
        ):
            return user
        socket = handler.request.headers.get("Upgrade", "").lower() == "websocket"
        if not route_allowed(handler.request.method, path, websocket=socket):
            raise web.HTTPError(403, "Dashboard route denied")
        trusted_origin(handler, required=socket or handler.request.method == "POST")
        await authorize_request(handler)
        return user


class DashboardAuthorizer(JupyterHubAuthorizer):
    async def is_authorized(self, handler, user, action, resource):
        if relative(handler) in {"/api", "/api/status"} and control(handler):
            return user.username == settings()[0]["account"]
        # No Jupyter API resource is required by the maintained Marimo proxy.
        return False


class GuardedProxy(SuperviseAndProxyHandler):
    async def prepare(self, *args, **kwargs):
        await super().prepare(*args, **kwargs)
        if self._finished:
            return
        _, _, release = settings()
        socket = self.request.headers.get("Upgrade", "").lower() == "websocket"
        if not route_allowed(self.request.method, relative(self), websocket=socket):
            raise web.HTTPError(403)
        trusted_origin(self, required=socket or self.request.method == "POST")
        if len(self.request.body) > release.limits.widget_bytes or len(self.request.query) > 4096:
            raise web.HTTPError(413)
        # The pinned frontend includes its file key on stream/API requests.
        # Only the exact sealed entrypoint is accepted, never another file.
        fixed_arguments(self.request.arguments, release.entrypoint)
        await authorize_request(self)
        prefix = os.environ["JUPYTERHUB_SERVICE_PREFIX"].rstrip("/")
        if self.request.path == prefix + "/dashboard/":
            self.redirect(prefix + session_prefix(settings()[1]["session_id"]) + "/")
            return
        if self.request.method == "POST":
            try:
                body = json.loads(self.request.body)
                identifiers, values = body["objectIds"], body["values"]
                if (
                    set(body) != {"objectIds", "values"}
                    or not isinstance(identifiers, list)
                    or not isinstance(values, list)
                    or not 1 <= len(identifiers) == len(values) <= release.limits.max_parameters
                    or any(not isinstance(x, str) or len(x) > 128 for x in identifiers)
                    or any(type(x) not in {str, bool, int, float} for x in values)
                ):
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                raise web.HTTPError(400, "Unsupported dashboard widget payload") from None
            # One queued widget request per viewer and a bounded burst. The
            # governed SDK separately owns the actual one-query execution lock.
            now = time.monotonic()
            if now - self.state.get("widget_at", 0) < 0.1:
                raise web.HTTPError(429, "Dashboard is busy")
            self.state["widget_at"] = now
            body, claims, _ = settings()
            # Only the trusted root controller touches the read-only marker;
            # the app UID cannot manufacture watchdog activity directly.
            activity_started = time.monotonic()
            try:
                await record_activity(body, claims)
            except Exception as error:
                rejected(self, "widget_activity", error)
                raise web.HTTPError(403, "Dashboard permission unavailable") from None
            self.request._dashboard_proxy_timing = (
                f"dashboard_viewer_auth;dur={self._dashboard_authority_seconds * 1000:.3f}, "
                f"dashboard_activity;dur={(time.monotonic() - activity_started) * 1000:.3f}"
            )

    def proxy_request_headers(self):
        headers = super().proxy_request_headers()
        for name in list(headers):
            if name.lower() in {
                "cookie",
                "authorization",
                "forwarded",
                "host",
            } or name.lower().startswith(("x-forwarded-", "x-remote-", "x-auth-")):
                del headers[name]
        headers["Authorization"] = "Bearer " + TOKEN.read_text()
        headers["Host"] = "127.0.0.1:" + str(self.port)
        return headers

    def proxy_request_options(self):
        return {"follow_redirects": False, "connect_timeout": 2, "request_timeout": 32}

    def get_client_uri(self, protocol, host, port, proxied_path):
        # The maintained backend emits this session-specific base into all
        # frontend asset/API/socket URLs. Legacy diagnostic routes are aliases.
        if not proxied_path.lstrip("/").startswith("sessions/"):
            sid = settings()[1]["session_id"]
            proxied_path = "sessions/" + sid + "/" + proxied_path.lstrip("/")
        return super().get_client_uri(protocol, host, port, proxied_path)

    async def open(self, path):
        try:
            await permit(self)
            await super().open(path)
        except Exception as error:
            rejected(self, "socket_open", error)
            raise

        async def recheck():
            try:
                await permit(self)
            except Exception as error:
                rejected(self, "socket_authority", error)
                self.close(code=1008, reason="Dashboard permission unavailable")

        self._authority_timer = PeriodicCallback(recheck, 1000)
        self._authority_timer.start()

    async def on_message(self, message):
        # The maintained viewer stream carries output; query/widget input uses
        # the separately bounded HTTP route. Do not forward browser commands.
        await permit(self)
        if message not in {"ping", "pong"}:
            rejected(self, "socket_input", web.HTTPError(403))
            self.close(code=1008, reason="Unsupported dashboard message")
            return
        super().on_message(message)

    def on_close(self):
        upstream = getattr(self, "ws", None)
        self.log.warning(
            "dashboard_boundary",
            extra={
                "dashboard_stage": "upstream_closed",
                "dashboard_status": getattr(upstream, "close_code", 0) or 0,
            },
        )
        timer = getattr(self, "_authority_timer", None)
        if timer:
            timer.stop()
        super().on_close()


class DashboardProcess(ServerProcess):
    def get_proxy_base_class(self):
        return GuardedProxy, {"state": {}}


def without_backend_cookies(response, request=None):
    # The maintained backend's token cookie is unnecessary behind trusted
    # per-request header injection. Keep all backend grants out of the browser.
    response.headers.pop("Set-Cookie", None)
    timing = getattr(request, "_dashboard_proxy_timing", None)
    if timing is not None:
        # The maintained proxy rebuilds response headers after prepare().
        response.headers["Server-Timing"] = timing


class DashboardExtension(ExtensionApp):
    name = "jobs.common.dashboard.server"

    def initialize_handlers(self):
        assert self.serverapp is not None
        for handler in self.serverapp.log.handlers:
            handler.addFilter(BoundaryLogFilter())
        settings()
        fd = os.open(TOKEN, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(secrets.token_urlsafe(48))
        process = DashboardProcess(
            name="dashboard",
            command=[
                "python",
                "-m",
                "jobs.common.dashboard.launcher",
                "--port",
                "{port}",
                "--token-file",
                str(TOKEN),
            ],
            absolute_url=True,
            timeout=120,
            update_last_activity=False,
            rewrite_response=without_backend_cookies,
        )
        handler, kwargs = process.make_proxy_handler()
        self.handlers = [(r"/dashboard/(.*)", handler, kwargs)]


def _jupyter_server_extension_points():
    return [{"module": __name__, "app": DashboardExtension}]
