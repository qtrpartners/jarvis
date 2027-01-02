"""Synthetic authentication with real Hub scopes, XSRF, routes and native SQL."""

import logging
from contextlib import asynccontextmanager
from types import SimpleNamespace

from jupyterhub.scopes import parse_scopes
from tornado import httpserver, netutil, web

from jobs.common.projects import hub as projects
from jobs.common.studies import hub
from tests.test_projects.test_hub import human


@asynccontextmanager
async def server(f, monkeypatch, *, cli_token=None):
    class Authentication:
        @property
        def _xsrf_token_id(self):
            return (
                "synthetic-session:" + self.request.headers.get("X-Test-Actor", "anonymous")
            ).encode()

        async def prepare(self):
            name = self.request.headers.get("X-Test-Actor")
            cli_authenticated = (
                cli_token is not None
                and self.request.headers.get("Authorization") == "token " + cli_token
            )
            if cli_authenticated:
                name = "alice"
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
                cli_authenticated or self.request.headers.get("X-Test-Token") == "1"
            )
            self.check_xsrf_cookie()

        write_error = projects.ProjectAPI.write_error

    application = web.Application(
        [
            ("/hub" + route, type("Synthetic" + handler.__name__, (Authentication, handler), {}))
            for route, handler in (*projects.routes(), *hub.routes())
        ],
        hub=SimpleNamespace(base_url="/hub/"),
        db=SimpleNamespace(dirty=False),
        login_url="/hub/login",
        cookie_secret=b"owned-synthetic-study-cookie-secret",
        xsrf_cookies=True,
        log_function=lambda h: logging.getLogger("study_http_test").info(
            "%s %s", h.request.method, h.request.uri
        ),
    )
    sockets = netutil.bind_sockets(0, "127.0.0.1")
    native = httpserver.HTTPServer(application, max_body_size=150000)
    native.add_sockets(sockets)
    origin = "http://127.0.0.1:" + str(sockets[0].getsockname()[1])
    monkeypatch.setattr(hub, "STUDIES", f["service"])
    monkeypatch.setattr(projects, "PROJECTS", f["project_service"])
    try:
        yield origin
    finally:
        native.stop()
        await native.close_all_connections()
