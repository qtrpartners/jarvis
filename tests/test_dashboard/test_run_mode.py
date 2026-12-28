"""DASH-001 prototype: actual frozen image, run-mode widgets and separate backends."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import subprocess
import time
import uuid
from pathlib import Path

import httpx
import pytest

from tests.test_dashboard.browser_runtime import (
    client_identity,
    engine,
    harness_identity,
    launch_options,
    selected_browser,
)

IMAGE = os.environ.get("JARVIS_DASH_PROTOTYPE_IMAGE")
pytestmark = pytest.mark.skipif(not IMAGE, reason="requires owned frozen Linux image and browser")

APP = """import marimo

__generated_with = "0.26.1"
app = marimo.App()


@app.cell
def _():
    import marimo as mo
    return (mo,)


@app.cell
def _(mo):
    factor = mo.ui.slider(1, 9, value=2, label="Factor")
    factor
    return (factor,)


@app.cell
def _(factor, mo):
    mo.md(f"Result: **{factor.value ** 2}**")
    return


if __name__ == "__main__":
    app.run()
"""


def docker(*arguments):
    return subprocess.check_output(["docker", *arguments], text=True, stderr=subprocess.PIPE)


def test_frozen_run_mode_auth_widgets_and_separate_viewer_containers(tmp_path):
    from playwright.sync_api import sync_playwright

    assert IMAGE
    source = tmp_path / "app.py"
    source.write_text(APP)
    source.chmod(0o644)
    token = secrets.token_urlsafe(32)
    identity = json.loads(docker("image", "inspect", IMAGE))[0]
    profile = json.loads(
        docker(
            "run",
            "--rm",
            "--network",
            "none",
            "--entrypoint",
            "cat",
            IMAGE,
            "/app/runtime-profile.json",
        )
    )
    assert profile["profile"] == "core"
    assert profile["inventory"]["marimo"] == "0.26.1"
    names, processes, logs = [], [], []
    evidence = {
        "schema_version": 1,
        "harness": harness_identity(),
        "scope": "DASH-001 frozen-image run-mode prototype only",
        "qualified_dashboard_service": False,
        "qualified_component": False,
        "image": identity["Id"],
        "runtime_architecture": identity["Architecture"],
        "source_revision": identity["Config"]["Labels"]["org.opencontainers.image.revision"],
        "profile_lock_hash": profile["lock_hash"],
        "app_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
    }
    try:
        urls = []
        for _ in range(2):
            name = "jarvis-rex008-runmode-" + uuid.uuid4().hex[:12]
            names.append(name)
            log = (tmp_path / (name + ".log")).open("wb")
            logs.append(log)
            process = subprocess.Popen(
                [
                    "docker",
                    "run",
                    "--name",
                    name,
                    "--label",
                    "com.jarvis.task=rex008-runmode",
                    "--read-only",
                    "--user",
                    "50000:0",
                    "--cpus",
                    "1",
                    "--memory",
                    "1g",
                    "--memory-swap",
                    "1g",
                    "--pids-limit",
                    "128",
                    "--cap-drop",
                    "ALL",
                    "--security-opt",
                    "no-new-privileges",
                    "--tmpfs",
                    "/tmp:rw,size=134217728,mode=1777",
                    "--env",
                    "HOME=/tmp",
                    "--publish",
                    "127.0.0.1::2718",
                    "--interactive",
                    "--mount",
                    "type=bind,source=" + str(source) + ",target=/synthetic/app.py,readonly",
                    "--entrypoint",
                    "python",
                    IMAGE,
                    "-m",
                    "marimo",
                    "-q",
                    "run",
                    "/synthetic/app.py",
                    "--headless",
                    "--host",
                    "0.0.0.0",
                    "--port",
                    "2718",
                    "--token",
                    "--token-password-file",
                    "-",
                    "--no-sandbox",
                    "--base-url",
                    "/apps/rex008",
                    "--session-ttl",
                    "30",
                ],
                stdin=subprocess.PIPE,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            processes.append(process)
            process.stdin.write((token + "\n").encode())
            process.stdin.close()
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                assert process.poll() is None, "owned run-mode backend exited before readiness"
                try:
                    native = json.loads(docker("inspect", name))[0]
                    binding = native["NetworkSettings"]["Ports"].get("2718/tcp")
                    if binding:
                        url = "http://127.0.0.1:" + binding[0]["HostPort"] + "/apps/rex008/"
                        with httpx.Client(
                            trust_env=False, timeout=1, follow_redirects=False
                        ) as api:
                            if api.get(url).status_code in {200, 302, 303, 307}:
                                break
                except (subprocess.CalledProcessError, httpx.HTTPError):
                    pass
                time.sleep(0.25)
            else:
                raise AssertionError("owned run-mode backend exceeded readiness budget")
            assert native["Config"]["User"] == "50000:0"
            assert native["HostConfig"]["ReadonlyRootfs"]
            assert native["HostConfig"]["Memory"] == 1073741824
            assert native["Image"] == identity["Id"]
            urls.append(url)
        browser_name = selected_browser()
        if browser_name == "safari":
            from tests.test_dashboard.safari_probe import probe

            evidence.update(probe(urls, token, os.environ["JARVIS_SAFARI_DRIVER_URL"]))
        else:
            with sync_playwright() as browser_runtime:
                browser = engine(browser_runtime, browser_name).launch(
                    **launch_options(browser_name)
                )
                evidence["client"] = client_identity(browser_name, browser.version)
                try:
                    contexts, pages, frames = [], [], []
                    for url in urls:
                        context = browser.new_context()
                        contexts.append(context)
                        page = context.new_page()
                        page.on(
                            "websocket",
                            lambda socket: socket.on(
                                "framereceived", lambda _: frames.append(True)
                            ),
                        )
                        page.goto(url)
                        assert "/auth/login" in page.url
                        page.locator('input[type="password"]').fill(token)
                        page.locator('button[type="submit"]').click()
                        page.wait_for_url(url)
                        page.get_by_role("slider").wait_for(timeout=60000)
                        page.get_by_text("Result: 4", exact=False).wait_for()
                        assert page.locator(".cm-content").count() == 0
                        pages.append(page)
                    pages[0].get_by_role("slider").focus()
                    pages[0].keyboard.press("ArrowRight")
                    pages[0].get_by_text("Result: 9", exact=False).wait_for()
                    assert "Result: 4" in pages[1].locator("body").inner_text()
                    pages[1].get_by_role("slider").focus()
                    pages[1].keyboard.press("ArrowRight")
                    pages[1].keyboard.press("ArrowRight")
                    pages[1].get_by_text("Result: 16", exact=False).wait_for()
                    assert "Result: 9" in pages[0].locator("body").inner_text()
                    assert frames
                    for context in contexts:
                        context.close()
                finally:
                    browser.close()
            evidence.update(
                authenticated_run_mode=True,
                actual_widget_recomputation=True,
                separate_viewer_backends=True,
                independent_widget_state=True,
                no_editor_rendered=True,
                websocket_frames_received=True,
            )
        evidence["qualified_component"] = True
    finally:
        for name in names:
            try:
                native = json.loads(docker("inspect", name))[0]
            except subprocess.CalledProcessError:
                continue
            assert native["Config"]["Labels"]["com.jarvis.task"] == "rex008-runmode"
            docker("rm", "--force", name)
        for process in processes:
            process.wait(timeout=15)
        for log in logs:
            log.close()
            assert token not in Path(log.name).read_text(), "run-mode credential appeared in logs"
        remaining = docker("ps", "-aq", "--filter", "label=com.jarvis.task=rex008-runmode").split()
        evidence["owned_containers_remaining"] = len(remaining)
        assert not remaining
        if destination := os.environ.get("JARVIS_REX008_EVIDENCE_DIRECTORY"):
            path = Path(destination)
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
            (path / "run-mode-prototype.json").write_text(json.dumps(evidence, indent=2) + "\n")
