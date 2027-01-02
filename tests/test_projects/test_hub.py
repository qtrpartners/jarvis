"""Hub scope boundaries, off-loop admission and HTTP behavior with synthetic auth."""

import asyncio
import json
import threading
from types import SimpleNamespace

import pytest

pytest.importorskip("jupyterhub")
from jupyterhub.scopes import parse_scopes
from jupyterhub.user import User
from tornado import httpclient, httpserver, netutil, web

from jobs.common.projects import hub
from jobs.common.projects.models import (
    ObjectPage,
    Page,
    ProjectConflict,
    ProjectError,
    ProjectForbidden,
    Projects,
    ProjectUnavailable,
    Reference,
)
from tests.test_projects.test_clients import example


def human(name):
    user = User.__new__(User)
    object.__setattr__(user, "orm_user", SimpleNamespace(name=name))
    return user


def test_scope_cannot_select_peer_or_service_actor():
    handler = SimpleNamespace(
        current_user=human("alice"),
        parsed_scopes=parse_scopes(["read:users!user=bob"]),
        db=SimpleNamespace(dirty=False),
    )
    with pytest.raises(web.HTTPError) as denied:
        hub.actor(handler)
    assert denied.value.status_code == 403
    handler.parsed_scopes = parse_scopes(["read:users!user=alice"])
    assert hub.actor(handler) == "alice"
    handler.current_user = SimpleNamespace(name="alice")
    with pytest.raises(web.HTTPError):
        hub.actor(handler)


def test_cancelled_request_keeps_worker_slot_until_driver_finishes(monkeypatch):
    gate = threading.BoundedSemaphore(1)
    monkeypatch.setattr(hub, "GATE", gate)
    entered, release = threading.Event(), threading.Event()

    async def run():
        event_thread = threading.get_ident()

        def blocking():
            assert threading.get_ident() != event_thread
            entered.set()
            assert release.wait(3)
            return "complete"

        task = asyncio.create_task(hub.read(blocking))
        try:
            assert await asyncio.to_thread(entered.wait, 1)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            with pytest.raises(web.HTTPError) as busy:
                await hub.read(lambda: "overflow")
            assert busy.value.status_code == 429
        finally:
            release.set()
        # Wait for completion by submitting to the same single-worker gate.
        for _ in range(100):
            await asyncio.sleep(0.001)
            if gate.acquire(blocking=False):
                gate.release()
                break
        assert await hub.read(lambda: "available") == "available"

    asyncio.run(run())


@pytest.mark.parametrize(
    "error,status",
    [
        (ProjectUnavailable("private name"), 404),
        (ProjectError("native secret"), 503),
        (ProjectForbidden("private context"), 403),
        (ProjectConflict("private state"), 409),
    ],
)
def test_native_error_details_are_not_disclosed(error, status):
    def failed():
        raise error

    async def run():
        with pytest.raises(web.HTTPError) as caught:
            await hub.read(failed)
        assert caught.value.status_code == status
        assert str(error) not in str(caught.value)

    asyncio.run(run())


async def http_journey(service):
    """Inject only the authentication result; use real handlers/scopes/transport."""

    class SyntheticAuthentication:
        async def prepare(self):
            name = self.request.headers.get("X-Test-Actor")
            self._jupyterhub_user = human(name) if name else None
            self.expanded_scopes = {"read:users!user=" + name} if name else set()
            self.parsed_scopes = parse_scopes(self.expanded_scopes)

        # Use the API's JSON error formatter without template/ORM setup.
        write_error = hub.ProjectAPI.write_error

    class API(SyntheticAuthentication, hub.ProjectAPI):
        pass

    class Page(SyntheticAuthentication, hub.ProjectPage):
        pass

    app = web.Application(
        [
            ("/hub" + route, API if handler is hub.ProjectAPI else Page)
            for route, handler in hub.routes()
        ],
        hub=SimpleNamespace(base_url="/hub/"),
        db=SimpleNamespace(dirty=False),
        login_url="/hub/login",
    )
    sockets = netutil.bind_sockets(0, "127.0.0.1")
    server = httpserver.HTTPServer(app)
    server.add_sockets(sockets)
    client = httpclient.AsyncHTTPClient(force_instance=True)
    origin = "http://127.0.0.1:" + str(sockets[0].getsockname()[1])
    previous = hub.PROJECTS
    hub.configure(service)

    async def get(path, name="alice"):
        headers = {"X-Test-Actor": name} if name else {}
        return await client.fetch(
            origin + path,
            headers=headers,
            raise_error=False,
            follow_redirects=False,
            request_timeout=3,
        )

    try:
        denied = await get("/hub/api/projects", None)
        assert denied.code == 403 and denied.headers["Cache-Control"] == "no-store"
        listed = await get("/hub/api/projects?actor=bob")
        assert listed.code == 200 and json.loads(listed.body)["items"][0]["owner"] == "alice"
        discovered = await get("/hub/api/projects/test_project?q=ohlcv_hourly")
        assert discovered.code == 200
        reference = json.loads(discovered.body)["objects"][0]
        exact = "/hub/api/projects/test_project/objects/dataset/ohlcv_hourly?version="
        opened = await get(exact + reference["version"])
        assert opened.code == 200 and json.loads(opened.body)["object"] == reference
        assert (await get(exact + "0" * 64)).code == 404
        page = await get("/hub/projects")
        assert page.code == 200 and b"&lt;script&gt;" in page.body
        assert "default-src 'none'" in page.headers["Content-Security-Policy"]
        assert "Cookie" in page.headers["Vary"] and page.headers["Referrer-Policy"] == "no-referrer"
        assert (await get("/hub/api/projects/test_project?limit=101")).code == 400
        assert (await get("/hub/api/projects/test_project/objects/dataset/prices")).code == 400
        assert (await get("/hub/api/projects/test_project", "bob")).code == 404
    finally:
        hub.PROJECTS = previous
        client.close()
        server.stop()
        await server.close_all_connections()


def test_http_auth_cache_csp_input_and_actor_binding():
    reference = Reference(
        kind="dataset",
        id="ohlcv_hourly",
        version="a" * 64,
        title="Synthetic dataset",
        state="registered",
    )

    def page(actor, *_):
        if actor == "bob":
            raise ProjectUnavailable("unavailable")
        return Page(project=example(), objects=(reference,))

    def inspect(actor, project, kind, identifier, version):
        if version != reference.version:
            raise ProjectUnavailable("unavailable")
        return ObjectPage(project=example(), object=reference)

    service = SimpleNamespace(
        config=SimpleNamespace(research_records=False),
        list=lambda actor: Projects(items=(example(),)) if actor == "alice" else Projects(items=()),
        page=page,
        object=inspect,
    )
    asyncio.run(http_journey(service))
