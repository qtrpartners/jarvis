"""Missing dashboard backends must deny before the first Hub redirect."""

import asyncio
import importlib
import threading
from contextlib import nullcontext
from types import SimpleNamespace
from urllib.parse import urlparse

import psycopg
import pytest
from jupyterhub.auth import Authenticator
from jupyterhub.handlers.base import BaseHandler, PrefixRedirectHandler
from tornado import web
from tornado.testing import AsyncHTTPTestCase, gen_test

from jobs.common.dashboard import hub
from jobs.common.workspaces.models import WorkspaceError

pytest.importorskip("dockerspawner", reason="requires the workspace optional dependencies")
workspace_hub = importlib.import_module("jobs.common.workspaces.hub")


class TestUnavailableViewer(AsyncHTTPTestCase):
    def setUp(self):
        self.patch = pytest.MonkeyPatch()
        self.addCleanup(self.patch.undo)
        self.recognized = {"app_alice"}
        self.lookups = []
        self.failure = None
        self.loop_thread = threading.get_ident()

        def known(account):
            assert threading.get_ident() != self.loop_thread
            self.lookups.append(account)
            if self.failure:
                raise self.failure
            return account in self.recognized

        self.patch.setattr(
            hub,
            "dashboards",
            lambda: SimpleNamespace(
                registry=lambda: nullcontext(SimpleNamespace(is_viewer_account=known))
            ),
        )
        self.patch.setattr(
            workspace_hub,
            "broker",
            lambda: SimpleNamespace(config=SimpleNamespace(dashboards=True)),
        )

        async def prepare(_):
            # Exercise real HTTP dispatch, registration and prefix GET, with
            # unrelated Hub identity/ORM preparation excluded from this control.
            pass

        self.patch.setattr(BaseHandler, "prepare", prepare)
        super().setUp()

    def get_app(self):
        app = workspace_hub.WorkspaceHub(authenticator=Authenticator())
        app.init_handlers()
        self.workspace = app
        return web.Application(
            app.handlers,
            db=SimpleNamespace(dirty=False),
            hub=SimpleNamespace(base_url="/hub/"),
            base_url="/",
            public_url=urlparse("https://hub.example/"),
        )

    def test_retired_routes_deny_first_response_without_hub_cookies(self):
        for suffix in ("", "/", "/health", "/health?probe=1", "/assets/app.js", "/ws"):
            response = self.fetch("/user/app_alice/dashboard" + suffix, follow_redirects=False)
            assert response.code == 503
            assert "Location" not in response.headers
            assert response.headers["Cache-Control"] == "no-store"
            assert response.body == b"Dashboard unavailable"
        assert self.lookups == ["app_alice"] * 6

    def test_retired_mutations_and_head_also_deny_without_redirect_or_spawn(self):
        for method in ("HEAD", "POST", "PUT", "DELETE", "OPTIONS"):
            kwargs = {"body": b"x"} if method in {"POST", "PUT"} else {}
            response = self.fetch(
                "/user/app_alice/dashboard/api/kernel/set_ui_element_value",
                method=method,
                follow_redirects=False,
                **kwargs,
            )
            assert response.code == 503 and "Location" not in response.headers

    def test_non_dashboard_account_preserves_actual_prefix_redirect(self):
        response = self.fetch("/user/alice/dashboard/health", follow_redirects=False)
        assert response.code == 302
        assert response.headers["Location"] == "https://hub.example/hub/user/alice/dashboard/health"
        assert self.lookups == ["alice"]

    def test_other_workspace_paths_skip_dashboard_lookup(self):
        for route in (
            "/user/app_alice/lab",
            "/user/alice/dashboard-other/health",
            "/services/demo/",
        ):
            response = self.fetch(route, follow_redirects=False)
            assert response.code == 302
            assert response.headers["Location"] == "https://hub.example/hub" + route
        assert self.lookups == []

    def test_native_authority_failure_never_falls_through_to_redirect(self):
        for failure in (WorkspaceError("unsafe"), psycopg.OperationalError("unavailable")):
            self.failure = failure
            response = self.fetch("/user/app_alice/dashboard/health", follow_redirects=False)
            assert response.code == 503 and "Location" not in response.headers

    def test_foreign_host_cannot_turn_recognized_viewer_fallback_into_redirect(self):
        response = self.fetch(
            "/user/app_alice/dashboard/health",
            headers={"Host": "foreign.invalid", "X-Forwarded-Host": "viewer.example"},
            follow_redirects=False,
        )
        assert response.code == 503 and "Location" not in response.headers
        assert response.headers["Cache-Control"] == "no-store"

    @gen_test
    async def test_slow_lookup_is_bounded_and_does_not_block_hub_loop(self):
        entered, release = threading.Event(), threading.Event()

        def blocked(_):
            entered.set()
            assert release.wait(3)
            return True

        self.patch.setattr(hub, "is_viewer_account", blocked)
        started = asyncio.get_running_loop().time()
        try:
            response = await self.http_client.fetch(
                self.get_url("/user/app_alice/dashboard/health"),
                follow_redirects=False,
                raise_error=False,
            )
            assert entered.is_set()
            assert response.code == 503 and "Location" not in response.headers
            assert asyncio.get_running_loop().time() - started < 2
        finally:
            release.set()

    @gen_test
    async def test_cleanup_transition_during_delayed_request_still_denies(self):
        entered, retired = threading.Event(), threading.Event()

        def persistent_binding(account):
            entered.set()
            assert retired.wait(1)
            return account in self.recognized

        self.patch.setattr(hub, "is_viewer_account", persistent_binding)
        pending = self.http_client.fetch(
            self.get_url("/user/app_alice/dashboard/health"),
            follow_redirects=False,
            raise_error=False,
        )
        try:
            while not entered.is_set():
                await asyncio.sleep(0)
            # Session/proxy retirement does not remove the viewer binding.
            retired.set()
            response = await pending
            assert response.code == 503 and "Location" not in response.headers
        finally:
            retired.set()


@pytest.mark.parametrize("enabled", [False, True])
def test_registration_is_scoped_and_precedes_original_prefix_handler(monkeypatch, enabled):
    monkeypatch.setattr(
        workspace_hub, "broker", lambda: SimpleNamespace(config=SimpleNamespace(dashboards=enabled))
    )
    app = workspace_hub.WorkspaceHub(authenticator=Authenticator(), base_url="/research/")
    app.init_handlers()
    classes = [handler for _, handler, *_ in app.handlers]
    if enabled:
        index = classes.index(hub.UnavailableViewerHandler)
        assert classes[index + 1] is PrefixRedirectHandler
        assert app.handlers[index][0] == r"/research/user/([^/]+)/dashboard(?:/.*)?"
    else:
        assert hub.UnavailableViewerHandler not in classes
