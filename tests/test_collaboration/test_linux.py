"""Two actual PAM identities, browser CRDT clients and isolated native containers."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import platform
import pwd
import signal
import subprocess
import sys
import time
from collections import Counter
from contextlib import suppress
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import pytest

from jobs.common.collaboration.models import notebook
from jobs.common.collaboration.store import CollaborationRegistry
from tests.test_workspaces.test_linux import execute, port, safe_diagnostics, wait_for

pytestmark = [
    pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True),
    pytest.mark.skipif(
        os.environ.get("JARVIS_TEST_WORKSPACE_NATIVE") != "1",
        reason="requires owned root Linux fixture",
    ),
]


def token(database, username):
    from jupyterhub import orm

    db = orm.new_session_factory(url=database)()
    try:
        return orm.APIToken.new(
            user=orm.User.find(db, username),
            scopes=["inherit"],
            note="synthetic collaboration qualification",
            expires_in=1800,
        )
    finally:
        db.close()


async def eventually(fn, timeout=60):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = await fn()
        if value:
            return value
        await asyncio.sleep(0.25)
    raise AssertionError("collaboration did not converge within its bounded qualification")


async def choose_edit_only(page):
    if "/hub/api/oauth2/authorize" in page.url:
        await page.locator('button[type="submit"],input[type="submit"]').first.click()
    await page.wait_for_selector(".jp-CodeCell .cm-content", timeout=60000)
    # Jupyter's maintained notebook factory asks for a kernel even when the
    # server has none. Choose its explicit No Kernel action; never dismiss an
    # unexpected authorization, connection or save error.
    # The registered locator handler makes this choice before the next editor
    # action. Clicking the same button here would race that handler.


async def browsers(f, config, evidence, restart):
    from playwright.async_api import async_playwright

    from jobs.common.collaboration.broker import CollaborationBroker

    doc = f["document"]
    endpoint = config.public_url + "/hub/api/collaboration/" + doc.id
    contexts = []
    pages = []
    tokens = {}

    async def active_bob():
        return await pages[1].evaluate("""() => window.__rex007Sockets
            .map((socket,index) => socket.readyState === 1 ? index : -1)
            .filter(index => index >= 0)""")

    async def select_no_kernel(dialog):
        await dialog.get_by_role("button", name="No Kernel", exact=True).click()

    failures = Counter()
    evidence["browser_http_failures"] = failures

    def response_failure(response):
        if response.status < 400:
            return
        path = urlsplit(response.url).path
        route = next(
            (
                part
                for part in (
                    "/api/collaboration/room/",
                    "/api/collaboration/session/",
                    "/api/contents",
                    "/api/kernels",
                    "/api/sessions",
                    "/api/events",
                    "/lab/api/settings",
                    "/lab/api/workspaces",
                    "/static/",
                )
                if part in path
            ),
            "other",
        )
        failures[route + ":" + str(response.status)] += 1

    runtime = CollaborationBroker(config, f["controller_env"])
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True, args=["--no-sandbox"])
        try:
            for actor, user in f["workspace_users"].items():
                context = await browser.new_context()
                if actor == "bob":
                    await context.add_init_script("""(() => {
                      const NativeWebSocket = window.WebSocket;
                      window.__rex007Sockets = [];
                      window.WebSocket = class extends NativeWebSocket {
                        constructor(...args) {
                          super(...args);
                          if (String(args[0]).includes('/api/collaboration/room/')) {
                            window.__rex007Sockets.push(this);
                          }
                        }
                      };
                    })();""")
                contexts.append(context)
                page = await context.new_page()
                await page.add_locator_handler(
                    page.locator(".jp-Dialog").filter(
                        has=page.get_by_text("Select Kernel", exact=True)
                    ),
                    select_no_kernel,
                )
                page.on("response", response_failure)
                pages.append(page)
                await page.goto(config.public_url + "/hub/login?next=%2Fhub%2Fhome")
                await page.locator('input[name="username"]').fill(user.username)
                await page.locator('input[name="password"]').fill("fixture-" + actor + "-only")
                await page.locator('input[type="submit"],button[type="submit"]').first.click()
                await page.wait_for_url("**/hub/home", timeout=30000)
                tokens[actor] = token("sqlite:///" + str(config.root / "hub.sqlite"), user.username)
            async with (
                httpx.AsyncClient(
                    trust_env=False,
                    timeout=150,
                    headers={"Authorization": "token " + tokens["alice"]},
                ) as api,
                httpx.AsyncClient(
                    trust_env=False, timeout=30, headers={"Authorization": "token " + tokens["bob"]}
                ) as bob,
            ):
                denied = await bob.get(endpoint)
                assert denied.status_code == 403
                granted = await api.post(
                    endpoint,
                    json={
                        "action": "grant",
                        "target": f["workspace_users"]["bob"].username,
                        "mode": "edit",
                    },
                )
                assert granted.status_code == 200, granted.status_code
                started = await api.post(endpoint, json={"action": "start"})
                assert started.status_code == 200, started.status_code

                async def room_ready():
                    status = await api.get(endpoint)
                    return status.json().get("url") if status.status_code == 200 else None

                url = await eventually(room_ready, 150)
                base = url.split("lab/tree/", 1)[0]
                await asyncio.gather(*(p.goto(url, wait_until="domcontentloaded") for p in pages))
                for page in pages:
                    if "/hub/api/oauth2/authorize" in page.url:
                        await page.locator(
                            'button[type="submit"],input[type="submit"]'
                        ).first.click()
                    await choose_edit_only(page)
                evidence["two_individual_browser_logins"] = True
                actors = (
                    f["owner"]
                    .execute(
                        "SELECT DISTINCT actor FROM workspace_event WHERE target=%s "
                        "AND operation='collaboration_connect' ORDER BY actor",
                        (doc.id,),
                    )
                    .fetchall()
                )
                f["owner"].commit()
                assert {row[0] for row in actors} == {
                    u.username for u in f["workspace_users"].values()
                }
                evidence["individual_connection_audit"] = True
                old_session = await api.put(
                    base + "api/collaboration/session/" + doc.filename,
                    json={"format": "json", "type": "notebook"},
                )
                assert old_session.status_code in {200, 201}
                old_identity = old_session.json()

                async def source(index):
                    return (
                        await pages[index].locator(".jp-CodeCell .cm-content").first.inner_text()
                    ).strip()

                async def insert(index, text, beginning=False):
                    await choose_edit_only(pages[index])
                    field = pages[index].locator(".jp-CodeCell .cm-content").first
                    header = pages[index].locator(".jp-Dialog-header").first
                    if await header.is_visible():
                        title = (await header.inner_text()).lower()
                        category = next(
                            (
                                word
                                for word in (
                                    "kernel",
                                    "connection",
                                    "collaboration",
                                    "news",
                                    "error",
                                    "save",
                                    "trust",
                                    "information",
                                    "welcome",
                                    "permission",
                                    "reload",
                                )
                                if word in title
                            ),
                            "other",
                        )
                        evidence.setdefault("blocking_dialog_categories", []).append(category)
                    await field.click()
                    await field.press("Control+Home" if beginning else "Control+End")
                    await pages[index].keyboard.insert_text(text)

                async def converged():
                    a, b = await asyncio.gather(source(0), source(1))
                    return a if a == b and "ALICE_LIVE" in a and "BOB_LIVE" in a else None

                await asyncio.gather(insert(0, "# ALICE_LIVE\n", True), insert(1, "\n# BOB_LIVE"))
                live = await eventually(converged)
                evidence["concurrent_edit_convergence"] = True
                # Rendering and CRDT synchronization can finish while Lab's
                # initial open-path/navigation requests are still in flight.
                # Interrupt an established room, not unfinished page startup.
                await asyncio.gather(
                    *(page.wait_for_load_state("networkidle", timeout=30000) for page in pages)
                )
                active = await active_bob()
                assert active
                await pages[1].evaluate("""() => window.__rex007Sockets
                    .filter(socket => socket.readyState === 1)
                    .forEach(socket =>
                        socket.close(4001,'qualification transport interruption'))""")
                # Full browser offline also interrupts Lab's background HTTP
                # polling. Its exact transport-error dialog is an expected
                # response to this deliberate fault; other errors remain fatal.
                offline_dialog = pages[1].get_by_role(
                    "dialog", name="Cannot open Failed to fetch", exact=True
                )
                offline_expected = True

                async def acknowledge_offline_transport(dialog):
                    assert offline_expected
                    # The known transport dialog can disappear on its own.
                    # Avoid unrelated async work between matching it and the
                    # one acknowledgement action. State is checked below.
                    # evaluate_all snapshots the matching buttons without waiting
                    # for a transient node to reappear. A locator action can race
                    # with Lab removing/replacing this expected offline dialog.
                    count = await dialog.evaluate_all(
                        "dialogs => { if (dialogs.length === 0) return 0; "
                        "if (dialogs.length !== 1) return -1; "
                        "const buttons = dialogs[0].querySelectorAll('button'); "
                        "if (buttons.length === 1) buttons[0].click(); "
                        "return buttons.length; }"
                    )
                    assert count in {0, 1}
                    evidence["expected_offline_http_error_acknowledged"] = count == 1

                await pages[1].add_locator_handler(
                    offline_dialog, acknowledge_offline_transport, no_wait_after=True
                )
                try:
                    await contexts[1].set_offline(True)

                    async def disconnected():
                        return await pages[1].evaluate(
                            """indices => indices.every(
                            index => window.__rex007Sockets[index].readyState === 3)""",
                            active,
                        )

                    await eventually(disconnected)
                    assert not await active_bob()
                    assert "ALICE_LIVE" in await source(1)
                    evidence["interrupted_transport_connections"] = len(active)
                    await insert(1, "# BOB_OFFLINE\n", True)
                    await insert(0, "\n# ALICE_ONLINE")
                    assert "BOB_OFFLINE" not in await source(0)
                    assert "ALICE_ONLINE" not in await source(1)
                finally:
                    await pages[1].remove_locator_handler(offline_dialog)
                    offline_expected = False
                    await contexts[1].set_offline(False)

                async def reconnected():
                    a, b = await asyncio.gather(source(0), source(1))
                    return a if a == b and "BOB_OFFLINE" in a and "ALICE_ONLINE" in a else None

                joined = await eventually(reconnected)
                assert joined != live
                evidence["offline_updates_reconnect_without_overwrite"] = True
                snap = await api.post(endpoint, json={"action": "snapshot"})
                assert snap.status_code == 200, snap.status_code
                snapshot = snap.json()["snapshot"]
                download = await api.get(endpoint, params={"snapshot": snapshot})
                saved = notebook(json.dumps(download.json()["notebook"]).encode())
                assert json.loads(saved)["cells"][0]["source"].strip() == joined
                evidence["authoritative_saved_source_sha256"] = hashlib.sha256(saved).hexdigest()
                with CollaborationRegistry(config, f["controller_env"]) as registry:
                    original_session = registry.sessions()[0]
                original_charge = (
                    f["owner"]
                    .execute(
                        "SELECT cpu_seconds,memory_seconds FROM resource_attempt WHERE id=%s",
                        (original_session["attempt_id"],),
                    )
                    .fetchone()
                )
                f["owner"].commit()
                await asyncio.to_thread(restart)
                with CollaborationRegistry(config, f["controller_env"]) as registry:
                    adopted = registry.sessions()[0]
                assert (adopted["id"], adopted["deadline"]) == (
                    original_session["id"],
                    original_session["deadline"],
                )
                await eventually(room_ready, 150)

                async def acknowledge_restart_notice(dialog):
                    # JupyterHub may show a stale restart prompt during the
                    # deliberately interrupted Hub connection. Acknowledge it
                    # only after native adoption and the ready route are proven.
                    assert await room_ready()
                    with CollaborationRegistry(config, f["controller_env"]) as registry:
                        live_session = registry.sessions()[0]
                    assert (live_session["id"], live_session["deadline"]) == (
                        original_session["id"],
                        original_session["deadline"],
                    )
                    await dialog.get_by_role("button", name="Dismiss", exact=True).click()

                restart_notices = []
                for page in pages:
                    notice = page.locator(".jp-Dialog").filter(
                        has=page.get_by_text("Server unavailable or unreachable", exact=True)
                    )
                    restart_notices.append(notice)
                    await page.add_locator_handler(notice, acknowledge_restart_notice)
                await asyncio.gather(
                    insert(0, "# ALICE_RESTART\n", True), insert(1, "\n# BOB_RESTART")
                )

                async def restart_converged():
                    a, b = await asyncio.gather(source(0), source(1))
                    return a == b and "ALICE_RESTART" in a and "BOB_RESTART" in a

                await eventually(restart_converged)
                for page, notice in zip(pages, restart_notices, strict=True):
                    await page.remove_locator_handler(notice)
                evidence["hub_restart_preserves_session_deadline_and_converges"] = True
                # Active editors cannot execute or escape the single approved file.
                for method, path, body in (
                    ("POST", "api/kernels", {"name": "python3"}),
                    (
                        "POST",
                        "api/sessions",
                        {"path": doc.filename, "type": "notebook", "kernel": {"name": "python3"}},
                    ),
                    ("POST", "api/terminals", {}),
                    (
                        "PUT",
                        "api/contents/" + doc.filename,
                        {"type": "notebook", "content": json.loads(f["source"])},
                    ),
                    ("GET", "api/contents/../state/updates.db", None),
                    ("GET", "files/../state/updates.db", None),
                    ("GET", "api/jarvis/snapshot", None),
                    ("GET", "marimo/", None),
                    ("GET", "proxy/8888/", None),
                ):
                    response = await api.request(method, base + path, json=body)
                    denied_statuses = {401, 403, 404} | ({405} if method != "GET" else set())
                    assert response.status_code in denied_statuses, (
                        method,
                        path,
                        response.status_code,
                    )
                evidence["execution_contents_state_control_proxy_denied"] = True
                with CollaborationRegistry(config, f["controller_env"]) as registry:
                    session = registry.sessions()[0]
                container = runtime.client.containers.get(session["container_id"])
                container.reload()
                variables = dict(
                    x.split("=", 1) for x in container.attrs["Config"]["Env"] if "=" in x
                )
                assert not any(
                    k.startswith(("REX", "RP_DB_", "JARVIS_DB_", "AWS_", "GOOGLE_", "AZURE_"))
                    for k in variables
                )
                bundle = config.root / "sessions" / session["id"]
                assert set(p.name for p in bundle.iterdir()) == {"claims.json", "environment.json"}
                assert set(json.loads((bundle / "environment.json").read_bytes())) == {
                    "RP_COLLABORATION_ID",
                    "RP_COLLABORATION_EPOCH",
                    "RP_COLLABORATION_FILENAME",
                    "PYTHONHASHSEED",
                    "RP_ANALYSIS_MODE",
                }
                assert str(runtime.homes.path(doc)) in {
                    m["Source"] for m in container.attrs["Mounts"]
                }
                assert not any(
                    str(runtime.homes.path(u)) in {m["Source"] for m in container.attrs["Mounts"]}
                    for u in f["workspace_users"].values()
                )
                evidence["private_homes_and_credentials_absent"] = True
                # The host probes as the exact document UID; no execution surface is
                # exposed to participants. Its egress has no database/metadata rule.
                database = (runtime.networks.hub_address(), f["params"]["port"])
                probe = (
                    "import socket\nfor host,port in "
                    + repr([("169.254.169.254", 80), database])
                    + """:
 s=socket.socket();s.settimeout(1)
 try:s.connect((host,port))
 except OSError:pass
 else:raise AssertionError('unapproved egress')
 finally:s.close()
print('DENIED')
"""
                )
                result = container.exec_run(["python", "-c", probe], user=str(doc.uid))
                assert result.exit_code == 0 and b"DENIED" in result.output
                evidence["database_metadata_egress_denied"] = True
                active = await active_bob()
                assert active
                revoked = await api.post(
                    endpoint,
                    json={
                        "action": "grant",
                        "target": f["workspace_users"]["bob"].username,
                        "mode": "revoke",
                    },
                )
                assert revoked.status_code == 200

                async def denied_again():
                    response = await bob.get(base + "api/contents/" + doc.filename)
                    return response.status_code in {401, 403, 404}

                await eventually(denied_again)
                await eventually(disconnected)
                assert (await bob.get(endpoint, params={"snapshot": snapshot})).status_code == 403
                refused = await bob.get(
                    base + "api/collaboration/room/json%3Anotebook%3A" + old_identity["fileId"],
                    params={"sessionId": old_identity["sessionId"]},
                )
                assert refused.status_code == 403
                await insert(0, "\n# OWNER_CONTINUES")

                async def continued():
                    value = await source(0)
                    return "OWNER_CONTINUES" in value and "REVOKED_UPDATE" not in value

                await eventually(continued)
                await asyncio.sleep(2)
                assert "REVOKED_UPDATE" not in await source(0)
                evidence["active_editor_revoked_other_editor_continues"] = True
                # Restore rotates both source and CRDT/file-id/session persistence.
                before = await api.post(endpoint, json={"action": "snapshot"})
                assert before.status_code == 200
                restored = await api.post(
                    endpoint, json={"action": "restore", "epoch": 1, "snapshot": snapshot}
                )
                if restored.status_code != 200:
                    try:
                        with CollaborationRegistry(config, f["controller_env"]) as registry:
                            state = registry.db.execute(
                                "SELECT epoch,state FROM collaboration_document "
                                "WHERE id=%s AND hub=%s",
                                (doc.id, config.hub),
                            ).fetchone()
                            sessions = registry.db.execute(
                                "SELECT status,count(*) FROM collaboration_session "
                                "WHERE document_id=%s AND hub=%s GROUP BY status",
                                (doc.id, config.hub),
                            ).fetchall()
                        evidence["restore_failure_state"] = {
                            "http_status": restored.status_code,
                            "epoch": state[0] if state else None,
                            "state": state[1]
                            if state and state[1] in {"ready", "restoring"}
                            else "other",
                            "session_counts": dict(sessions),
                        }
                    except Exception:
                        evidence["restore_failure_state"] = {"metadata_unavailable": True}
                assert restored.status_code == 200 and restored.json()["epoch"] == 2
                restarted = await api.post(endpoint, json={"action": "start"})
                assert restarted.status_code == 200
                await eventually(room_ready, 150)
                stale = await api.get(
                    base + "api/collaboration/room/json%3Anotebook%3A" + old_identity["fileId"],
                    params={"sessionId": old_identity["sessionId"]},
                )
                assert stale.status_code == 409, stale.status_code
                # Old editor stays open with old file ID/session and cannot apply
                # its queued state to the restored generation.
                await asyncio.sleep(3)
                regrant = await api.post(
                    endpoint,
                    json={
                        "action": "grant",
                        "target": f["workspace_users"]["bob"].username,
                        "mode": "edit",
                    },
                )
                assert regrant.status_code == 200
                await asyncio.gather(*(p.reload(wait_until="domcontentloaded") for p in pages))
                for page in pages:
                    await choose_edit_only(page)

                async def recovered():
                    a, b = await asyncio.gather(source(0), source(1))
                    return a == b == joined

                await eventually(recovered)
                final = await api.post(endpoint, json={"action": "snapshot"})
                assert final.status_code == 200
                content = (
                    await api.get(endpoint, params={"snapshot": final.json()["snapshot"]})
                ).json()["notebook"]
                assert notebook(json.dumps(content).encode()) == saved
                evidence["restore_new_epoch_exact_source_and_stale_client_denial"] = True
                # Execute only the restored snapshot in Alice's private server.
                private = (
                    config.public_url + "/hub/api/users/" + f["workspace_users"]["alice"].username
                )
                response = await api.post(private + "/server", json={})
                assert response.status_code in {201, 202}

                async def private_ready():
                    response = await api.get(private)
                    model = response.json().get("servers", {}).get("", {})
                    return model.get("full_url") if model.get("ready") else None

                server = await eventually(private_ready, 150)
                code = json.loads(saved)["cells"][0]["source"]
                output = await asyncio.to_thread(
                    execute,
                    server,
                    tokens["alice"],
                    code + "\nassert answer==42\nprint('PRIVATE_SNAPSHOT_EXECUTED')",
                )
                assert "PRIVATE_SNAPSHOT_EXECUTED" in output
                assert (await bob.get(server + "api/contents")).status_code in {401, 403, 404}
                evidence["restored_snapshot_executes_under_private_identity"] = True
                from jobs.common.workspaces.store import Registry

                with Registry(config, f["controller_env"]) as registry:
                    private_session = registry.sessions()[0]
                peer = runtime.client.containers.get(private_session["container_id"])
                peer.reload()
                peer_ip = next(iter(peer.attrs["NetworkSettings"]["Networks"].values()))[
                    "IPAddress"
                ]
                with CollaborationRegistry(config, f["controller_env"]) as registry:
                    current_session = registry.sessions()[0]
                current = runtime.client.containers.get(current_session["container_id"])
                peer_probe = probe.replace(repr(database), repr((peer_ip, 8888)))
                result = current.exec_run(["python", "-c", peer_probe], user=str(doc.uid))
                assert result.exit_code == 0 and b"DENIED" in result.output
                evidence["private_peer_network_denied"] = True
                assert (await api.post(endpoint, json={"action": "stop"})).status_code == 200
                assert (
                    await api.post(
                        config.public_url + "/hub/api/workspaces", json={"action": "stop"}
                    )
                ).status_code == 200
                from jobs.common.workspaces import admin as workspace_admin

                idle_policy = f["workspace_policy"].model_copy(
                    update={
                        "id": "collaboration_idle_v1",
                        "ttl_seconds": 45,
                        "idle_seconds": 8,
                    }
                )
                workspace_admin.policy(f["owner"], idle_policy)
                f["owner"].execute(
                    "UPDATE collaboration_document SET policy_id=%s WHERE id=%s",
                    (idle_policy.id, doc.id),
                )
                f["owner"].commit()
                assert (await api.post(endpoint, json={"action": "start"})).status_code == 200
                await eventually(room_ready, 150)

                async def idle_finished():
                    result = (
                        f["owner"]
                        .execute(
                            "SELECT status FROM collaboration_session WHERE policy_id=%s",
                            (idle_policy.id,),
                        )
                        .fetchone()
                    )
                    f["owner"].commit()
                    return result == ("idle",)

                await eventually(idle_finished, 60)
                evidence["idle_shutdown_with_periodic_checkpoints"] = True
                retained_charge = (
                    f["owner"]
                    .execute(
                        "SELECT cpu_seconds,memory_seconds,status FROM resource_attempt "
                        "WHERE id=%s",
                        (original_session["attempt_id"],),
                    )
                    .fetchone()
                )
                outcomes = (
                    f["owner"]
                    .execute(
                        "SELECT status,count(*) FROM collaboration_session "
                        "GROUP BY status ORDER BY status"
                    )
                    .fetchall()
                )
                f["owner"].commit()
                assert retained_charge[:2] == original_charge and retained_charge[2] == "cancelled"
                assert all(
                    status not in {"starting", "running", "stopping"} for status, _ in outcomes
                )
                evidence["session_outcomes"] = {status: count for status, count in outcomes}
                evidence["reserved_charges_retained"] = True
                evidence["qualified"] = True
        finally:
            failed = sys.exc_info()[0] is not None
            cleanup_errors = 0
            for context in contexts:
                try:
                    await context.close()
                except Exception:
                    cleanup_errors += 1
            try:
                await browser.close()
            except Exception:
                cleanup_errors += 1
            if cleanup_errors:
                evidence["browser_cleanup_errors"] = cleanup_errors
                if not failed:
                    raise AssertionError("owned browser cleanup failed")


def test_real_time_collaboration_and_recovery(collaboration, tmp_path):
    assert platform.system() == "Linux" and os.geteuid() == 0
    from jupyterhub.utils import subdomain_hook_idna

    import docker
    from jobs.common.workspaces.broker import Broker

    f = collaboration
    started_at = time.monotonic()
    config = f["config"].model_copy(update={"port": port(), "api_port": port()})
    config = config.model_copy(
        update={
            "public_url": f"http://hub.rex006.test:{config.port}",
            "subdomain_host": f"http://hub.rex006.test:{config.port}",
        }
    )
    config.root.mkdir(mode=0o700)
    config_path = tmp_path / "hub-config.json"
    config_path.write_text(config.model_dump_json())
    config_path.chmod(0o600)
    client = docker.from_env()
    accounts = []
    process = None
    identities = [*f["workspace_users"].values(), f["document"]]
    domains = ["hub.rex006.test", "rex006.test"] + [
        subdomain_hook_idna(u.username, "hub.rex006.test", kind="user") for u in identities
    ]
    hosts = Path("/etc/hosts")
    original_hosts = hosts.read_bytes()
    env = (
        dict(os.environ)
        | f["controller_env"]
        | {"NO_PROXY": ",".join(domains), "no_proxy": ",".join(domains)}
    )
    evidence = {
        "schema_version": 1,
        "qualified": False,
        "scope": "synthetic root Linux/PAM/Hub/two-browser CRDT; no deployment/provider IAM claim",
        "runtime": {
            "image": f["workspace_policy"].image,
            "profile": f["workspace_policy"].profile.model_dump(mode="json"),
            "source_sha": client.images.get(f["workspace_policy"].image).attrs["Config"]["Labels"][
                "org.opencontainers.image.revision"
            ],
        },
    }
    log = tmp_path / "hub.log"

    def restart():
        nonlocal process
        if process is not None and process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=20)
        with log.open("ab") as output:
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "tests.test_collaboration.diagnostic_hub",
                    "--config",
                    str(config_path),
                ],
                env=env,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        with httpx.Client(trust_env=False, timeout=5) as api:
            wait_for(lambda: api.get(config.public_url + "/hub/login").status_code == 200)

    try:
        for actor, user in f["workspace_users"].items():
            with pytest.raises(KeyError):
                pwd.getpwnam(user.username)
            subprocess.run(
                ["useradd", "--no-create-home", "--shell", "/usr/sbin/nologin", user.username],
                check=True,
                capture_output=True,
            )
            accounts.append(user.username)
            subprocess.run(
                ["chpasswd"],
                input=user.username + ":fixture-" + actor + "-only\n",
                text=True,
                check=True,
                capture_output=True,
            )
        hosts.write_bytes(original_hosts + ("\n127.0.0.1 " + " ".join(domains) + "\n").encode())
        with log.open("wb") as output:
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "tests.test_collaboration.diagnostic_hub",
                    "--config",
                    str(config_path),
                ],
                env=env,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        with httpx.Client(trust_env=False, timeout=5) as api:
            wait_for(lambda: api.get(config.public_url + "/hub/login").status_code == 200)
        asyncio.run(browsers(f, config, evidence, restart))
    finally:
        if not evidence["qualified"]:
            if log.exists():
                print(safe_diagnostics(log.read_text()))
            for container in client.containers.list(
                all=True, filters={"label": "jarvis.workspace.hub=" + config.hub}
            ):
                with suppress(Exception):
                    print(safe_diagnostics(container.logs(tail=120).decode(errors="replace")))
        if process is not None:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        errors = []
        controller = Broker(config, env)
        try:
            for container in client.containers.list(
                all=True, filters={"label": "jarvis.workspace.hub=" + config.hub}
            ):
                container.remove(force=True)
            from docker.errors import NotFound

            for user in identities:
                with suppress(NotFound):
                    controller.networks.remove(user)
                if controller.homes.path(user).parent.exists():
                    controller.homes.destroy_fixture(user, f["workspace_policy"].home_bytes)
        except Exception:
            errors.append("native fixture cleanup")
        finally:
            hosts.write_bytes(original_hosts)
            for account in accounts:
                if subprocess.run(["userdel", account], capture_output=True).returncode:
                    errors.append("account cleanup")
        owned = {"label": "jarvis.workspace.hub=" + config.hub}
        evidence["cleanup"] = {
            "containers": len(client.containers.list(all=True, filters=owned)),
            "networks": len(client.networks.list(filters=owned)),
            "home_images": sum(controller.homes.path(u).parent.exists() for u in identities),
            "errors": errors,
        }
        evidence["duration_seconds"] = round(time.monotonic() - started_at, 3)
        directory = Path(os.environ["JARVIS_REX007_EVIDENCE_DIRECTORY"])
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        (directory / "qualification.json").write_text(json.dumps(evidence, indent=2) + "\n")
        if evidence["qualified"]:
            assert evidence["cleanup"] == {
                "containers": 0,
                "networks": 0,
                "home_images": 0,
                "errors": [],
            }
