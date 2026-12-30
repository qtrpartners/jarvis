"""A real client POST survives changes to the server fixture's host interfaces."""

import asyncio
import os
import platform
import uuid
from contextlib import suppress
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.test_dashboard.network_namespace import browser_executable, ip, stable_browser


def test_unavailable_real_chrome_is_rejected(monkeypatch):
    monkeypatch.setattr("tests.test_dashboard.network_namespace.shutil.which", lambda _: None)
    with pytest.raises(RuntimeError, match="Actual Chrome"):
        browser_executable(SimpleNamespace(), {"channel": "chrome"})


@pytest.mark.skipif(
    platform.system() != "Linux"
    or os.geteuid() != 0
    or os.environ.get("JARVIS_TEST_DASHBOARD_NATIVE") != "1",
    reason="requires the owned root Linux browser fixture",
)
def test_inflight_post_survives_owned_host_bridge_change(tmp_path):
    asyncio.run(topology_control(tmp_path))


async def topology_control(tmp_path):
    from playwright.async_api import async_playwright

    from tests.test_dashboard.browser_runtime import engine, launch_options, selected_browser

    arrived, release = asyncio.Event(), asyncio.Event()
    posts = []

    async def respond(reader, writer):
        try:
            request = await reader.readuntil(b"\r\n\r\n")
            if request.startswith(b"POST "):
                length = next(
                    (
                        int(line.split(b":", 1)[1].strip())
                        for line in request.split(b"\r\n")
                        if line.lower().startswith(b"content-length:")
                    ),
                    0,
                )
                assert 0 <= length <= 1024
                await reader.readexactly(length)
                posts.append(True)
                arrived.set()
                await release.wait()
                body = b"ok"
            else:
                body = b"<!doctype html><title>Owned topology control</title>"
            writer.write(
                b"HTTP/1.1 200 OK\r\nContent-Length: "
                + str(len(body)).encode()
                + b"\r\nConnection: close\r\n\r\n"
                + body
            )
            await writer.drain()
        finally:
            writer.close()

    server = await asyncio.start_server(respond, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    origin = "http://127.0.0.1:" + str(port)
    bridge = "jbn" + uuid.uuid4().hex[:10]
    created = False
    state = {}
    try:
        async with async_playwright() as runtime:
            name = selected_browser()
            selected = engine(runtime, name)
            async with stable_browser(
                selected,
                launch_options(name, docker_fixture=True),
                origin,
                Path(tmp_path) / "transport",
                state,
            ) as options:
                browser = await selected.launch(**options)
                try:
                    page = await browser.new_page()
                    await page.goto(origin)
                    result = asyncio.create_task(
                        page.evaluate(
                            "fetch('/control', {method:'POST',body:'synthetic'}).then(r=>r.text())"
                        )
                    )
                    await asyncio.wait_for(arrived.wait(), timeout=10)
                    ip("link", "add", bridge, "type", "bridge")
                    created = True
                    ip("addr", "add", "198.19.250.1/30", "dev", bridge)
                    ip("link", "set", bridge, "up")
                    await asyncio.sleep(0.25)
                    release.set()
                    assert await asyncio.wait_for(result, timeout=10) == "ok"
                    assert len(posts) == 1
                finally:
                    await browser.close()
        assert state["owned_namespace_removed"] and state["owned_link_removed"]
    finally:
        release.set()
        server.close()
        await server.wait_closed()
        if created:
            with suppress(Exception):
                ip("link", "delete", bridge)


@pytest.mark.parametrize(
    "system,uid,authorized", [("Darwin", 501, True), ("Linux", 1000, True), ("Linux", 0, False)]
)
def test_unowned_hosts_are_rejected_before_network_changes(
    monkeypatch, tmp_path, system, uid, authorized
):
    from tests.test_dashboard import network_namespace as module

    monkeypatch.setattr(module.platform, "system", lambda: system)
    monkeypatch.setattr(module.os, "geteuid", lambda: uid)
    if authorized:
        monkeypatch.setenv("JARVIS_TEST_DASHBOARD_NATIVE", "1")
    else:
        monkeypatch.delenv("JARVIS_TEST_DASHBOARD_NATIVE", raising=False)

    def forbidden(*args, **kwargs):
        raise AssertionError("Network tools must not run on an unowned host")

    monkeypatch.setattr(module, "ip", forbidden)

    async def attempt():
        async with module.stable_browser(
            SimpleNamespace(), {}, "http://127.0.0.1:1234", tmp_path / "transport", {}
        ):
            raise AssertionError("Unowned host was accepted")

    with pytest.raises(RuntimeError):
        asyncio.run(attempt())
    assert not (tmp_path / "transport").exists()
