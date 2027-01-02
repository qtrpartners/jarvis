"""Synthetic JupyterHub identities with real scopes, XSRF, HTTP and native SQL."""

import logging
from contextlib import asynccontextmanager
from types import SimpleNamespace

from jupyterhub.scopes import parse_scopes
from tornado import httpserver, netutil, web

from jobs.common.agents import hub
from jobs.common.projects import hub as projects
from tests.test_projects.test_hub import human


@asynccontextmanager
async def server(f, monkeypatch, *, human_token=None):
    class Authentication:
        @property
        def _xsrf_token_id(self):
            return b"synthetic-agent-human-xsrf-session"

        async def prepare(self):
            authenticated = (
                human_token is not None
                and self.request.headers.get("Authorization") == "token " + human_token
            )
            name = "alice" if authenticated else self.request.headers.get("X-Test-Actor")
            self._jupyterhub_user = human(name) if name else None
            self.expanded_scopes = (
                set(
                    self.request.headers.get(
                        "X-Test-Scopes",
                        "read:users!user=" + str(name) + ",servers!user=" + str(name),
                    ).split(",")
                )
                if name
                else set()
            )
            self.parsed_scopes = parse_scopes(self.expanded_scopes)
            self._token_authenticated = (
                authenticated or self.request.headers.get("X-Test-Token") == "1"
            )
            self.check_xsrf_cookie()

        write_error = projects.ProjectAPI.write_error

    routes = []
    for route, handler in (*projects.routes(), *hub.routes()):
        if handler is not hub.AgentAPI:
            handler = type("Synthetic" + handler.__name__, (Authentication, handler), {})
        routes.append(("/hub" + route, handler))
    application = web.Application(
        routes,
        hub=SimpleNamespace(base_url="/hub/"),
        db=SimpleNamespace(dirty=False),
        login_url="/hub/login",
        cookie_secret=b"synthetic-agent-human-cookie-secret",
        xsrf_cookies=True,
        log_function=lambda handler: logging.getLogger("agent_http_test").info(
            "%s %s", handler.request.method, handler.request.uri
        ),
    )
    sockets = netutil.bind_sockets(0, "127.0.0.1")
    native = httpserver.HTTPServer(application, max_body_size=150000)
    native.add_sockets(sockets)
    origin = "http://127.0.0.1:" + str(sockets[0].getsockname()[1])
    monkeypatch.setattr(hub, "AGENTS", f["service"])
    monkeypatch.setattr(projects, "PROJECTS", f["projects"])
    try:
        yield origin
    finally:
        native.stop()
        await native.close_all_connections()
