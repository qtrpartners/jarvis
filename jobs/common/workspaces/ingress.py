"""Owned HTTP ingress bounds, before body buffering, form parsing or JSON decoding.

The supported Tornado message-delegate hook sets route limits before the native
HTTP/1 reader consumes the body. Request compression is deliberately unsupported.
Hub/single-user servers use the same policy as the maintained proxy adapter.
"""

from __future__ import annotations

import inspect
import json
import re
from dataclasses import replace
from functools import wraps
from urllib.parse import unquote, urlsplit

from tornado import httputil, web
from tornado.httpserver import HTTPServer

from jobs.common.workspaces import work_limits

HEADER_BYTES = 16_384
HEADER_COUNT = 100
URI_BYTES = 8192
CONNECTIONS = 128
ROLE_BYTES = {
    "hub": 4_100_000,
    "workspace": 64 * 1024**2,
    "collaboration": 4_100_000,
    "dashboard": 32_768,
}
BUFFER_BYTES = {
    "hub": 16 * 1024**2,
    "workspace": 128 * 1024**2,
    "collaboration": 16 * 1024**2,
    "dashboard": 2 * 1024**2,
}


def policy_path(uri):
    path = unquote(urlsplit(uri).path)
    return re.sub(r"/dashboard/sessions/[0-9a-f]{32}/", "/dashboard/", path, count=1)


def body_limit(uri: str, role: str) -> int:
    return min(route_limit(uri, role), ROLE_BYTES[role])


def route_limit(uri: str, role: str) -> int:
    path = policy_path(uri)
    if path.startswith(("/hub/api/projects", "/hub/projects/")):
        return 128_000
    if path.endswith("/dashboard/api/kernel/set_ui_element_value"):
        return 32_768
    if path.startswith("/hub/api/collaboration/"):
        return 128 if path.endswith("/authorize") else 4_100_000
    if path.startswith("/hub/api/dashboards/"):
        return 256 if path.endswith("/authorize") else 1024
    if path.startswith(
        (
            "/hub/api/workspaces",
            "/hub/dashboards/",
            "/hub/login",
            "/hub/api/oauth2/authorize",
            "/api/routes",
        )
    ):
        return 8192
    if "/api/collaboration/session/" in path:
        return 512
    return ROLE_BYTES[role]


def check_headers(headers, uri: str):
    if len(uri.encode("utf-8")) > URI_BYTES:
        raise ValueError("request URI limit")
    values = list(headers.get_all())
    if len(values) > HEADER_COUNT or sum(len(k) + len(v) + 4 for k, v in values) > HEADER_BYTES:
        raise ValueError("request header limit")
    for name in (
        "Content-Type",
        "Content-Encoding",
        "Content-Length",
        "Host",
        "Expect",
        "Authorization",
        "Origin",
        "Transfer-Encoding",
    ):
        if len(headers.get_list(name)) > 1:
            raise ValueError("ambiguous request header")
    if headers.get("Content-Encoding", "identity").lower().strip() != "identity":
        raise ValueError("compressed requests are unsupported")
    if headers.get("Transfer-Encoding", "chunked").lower().strip() != "chunked":
        raise ValueError("unsupported transfer encoding")


def requires_json(method, uri):
    path = policy_path(uri)
    return method in {"POST", "PUT", "PATCH"} and (
        path.startswith(
            (
                "/hub/api/workspaces",
                "/hub/api/collaboration/",
                "/hub/api/dashboards/",
                "/hub/api/projects",
            )
        )
        or "/api/collaboration/session/" in path
        or path.endswith("/dashboard/api/kernel/set_ui_element_value")
    )


def session_request(method, uri):
    return method == "PUT" and "/api/collaboration/session/" in unquote(urlsplit(uri).path)


def json_type(headers, *, native_session=False):
    mime = headers.get("Content-Type", "").lower().replace(" ", "")
    # The frozen JupyterLab RTC client constructs a browser Request with a JSON
    # string body; Fetch assigns this exact UTF-8 text type before Lab can add
    # application/json. Accept that native protocol only on its 512-byte PUT.
    return mime in {"application/json", "application/json;charset=utf-8"} or (
        native_session and mime == "text/plain;charset=utf-8"
    )


class Message(httputil.HTTPMessageDelegate):
    def __init__(self, delegate, connection, server_conn, server):
        self.delegate, self.connection, self.server_conn, self.server = (
            delegate,
            connection,
            server_conn,
            server,
        )

    def headers_received(self, start_line, headers):
        try:
            check_headers(headers, start_line.path)
            native = session_request(start_line.method, start_line.path)
            if requires_json(start_line.method, start_line.path) and not json_type(
                headers, native_session=native
            ):
                raise ValueError("JSON content type required")
            limit = body_limit(start_line.path, self.server.role)
            raw = headers.get("Content-Length", "0")
            if not raw.isdecimal() or len(raw) > 12:
                raise ValueError("invalid body length")
            size = limit if headers.get("Transfer-Encoding") else int(raw)
            if size and self.server.role == "hub" and not json_type(headers, native_session=native):
                mime = headers.get("Content-Type", "").lower().replace(" ", "")
                if mime not in {
                    "application/x-www-form-urlencoded",
                    "application/x-www-form-urlencoded;charset=utf-8",
                }:
                    raise ValueError("unsupported Hub body type")
                form_limit = (
                    128_000 if policy_path(start_line.path).startswith("/hub/projects/") else 8192
                )
                limit = min(limit, form_limit)
                if headers.get("Transfer-Encoding"):
                    size = limit
            if size > limit or self.server.buffered + size > BUFFER_BYTES[self.server.role]:
                raise ValueError("request body budget")
            self.server.reservations[self.server_conn] = size
            self.server.buffered += size
        except ValueError:
            raise httputil.HTTPInputError("request ingress denied") from None
        self.connection.set_max_body_size(limit)
        return self.delegate.headers_received(start_line, headers)

    def data_received(self, chunk):
        return self.delegate.data_received(chunk)

    def finish(self):
        return self.delegate.finish()

    def on_connection_close(self):
        return self.delegate.on_connection_close()


class BoundedHTTPServer(HTTPServer):
    def initialize(self, request_callback, *args, role="hub", **kwargs):
        bound = inspect.signature(HTTPServer.initialize).bind(
            self, request_callback, *args, **kwargs
        )
        kwargs = {
            key: value
            for key, value in bound.arguments.items()
            if key not in {"self", "request_callback"}
        }
        self.role = role
        self.reservations = {}
        self.buffered = 0
        limit = ROLE_BYTES[role]
        for key, maximum in {
            "max_body_size": limit,
            "max_buffer_size": limit + HEADER_BYTES,
            "max_header_size": HEADER_BYTES,
            "chunk_size": 65_536,
            "idle_connection_timeout": 10,
            "body_timeout": 30 if role == "workspace" else 10,
        }.items():
            supplied = kwargs.get(key)
            kwargs[key] = maximum if supplied is None else min(supplied, maximum)
        kwargs["decompress_request"] = False
        super().initialize(request_callback, **kwargs)

    def handle_stream(self, stream, address):
        if len(self._connections) >= CONNECTIONS:
            stream.close()
            return
        return super().handle_stream(stream, address)

    def start_request(self, server_conn, request_conn):
        self.buffered -= self.reservations.pop(server_conn, 0)
        return Message(
            super().start_request(server_conn, request_conn), request_conn, server_conn, self
        )

    def on_close(self, server_conn):
        self.buffered -= self.reservations.pop(server_conn, 0)
        return super().on_close(server_conn)


def install(role: str):
    """Configure only this owned Hub/single-user process, before it starts HTTP."""
    if role not in ROLE_BYTES:
        raise ValueError("unknown ingress role")
    HTTPServer.configure(BoundedHTTPServer, role=role)


def json_body(handler, limit: int, *, native_session=False):
    request = handler.request
    if len(request.body) > limit:
        raise web.HTTPError(413, "Request body limit exceeded")
    headers = request.headers
    if headers.get("Content-Encoding", "identity").strip().lower() != "identity":
        raise web.HTTPError(415, "Request compression unsupported")
    if not json_type(headers, native_session=native_session):
        raise web.HTTPError(415, "JSON content type required")
    try:
        with work_limits.decoding(len(request.body)):
            body = decode_json(request.body)
    except work_limits.Limited:
        raise web.HTTPError(429, "Request decoding limit exceeded") from None
    except (ValueError, UnicodeError, RecursionError):
        raise web.HTTPError(400, "Invalid JSON request") from None
    if not isinstance(body, dict):
        raise web.HTTPError(400, "JSON object required")
    if "action" in body and not isinstance(body["action"], str):
        raise web.HTTPError(400, "Invalid action type")
    if body.get("action") in {"stop", "revoke", "cancel", "unpublish"} or (
        body.get("action") == "grant" and body.get("mode") == "revoke"
    ):
        identity = work_limits.ACTIVE.get()
        if identity is not None:
            work_limits.ACTIVE.set(replace(identity, lane="control"))
    return body


def decode_json(body):
    def invalid_constant(_):
        raise ValueError("nonfinite JSON constant")

    return json.loads(body.decode("utf-8"), parse_constant=invalid_constant)


def request_scope(service: str, *, lane="authority"):
    """Use maintained authenticated identities, never caller-supplied scope keys."""

    def decorate(function):
        @wraps(function)
        async def scoped(handler, *args, **kwargs):
            from jobs.common.workspaces import execution

            principal = getattr(getattr(handler, "current_user", None), "name", "@anonymous")
            with execution.scope(principal, service, lane=lane):
                try:
                    return await function(handler, *args, **kwargs)
                except web.HTTPError as error:
                    if error.status_code == 429:
                        handler.set_header("Retry-After", "1")
                    raise

        return scoped

    return decorate


def account_scope(function):
    @wraps(function)
    async def scoped(spawner, *args, **kwargs):
        from jobs.common.workspaces import execution

        with execution.scope(spawner.user.name, "workspaces", inherit=True):
            return await function(spawner, *args, **kwargs)

    return scoped
