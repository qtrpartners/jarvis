"""Actual native Hub, isolated viewers and maintained run-mode widgets."""

from __future__ import annotations

import asyncio
import collections
import json
import os
import platform
import pwd
import re
import signal
import subprocess
import sys
import time
from contextlib import AsyncExitStack, suppress
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import pytest

from jobs.common.dashboard import admin
from jobs.common.dashboard.broker import DashboardBroker
from jobs.common.dashboard.store import Registry
from tests.test_dashboard.browser_runtime import (
    client_identity,
    engine,
    harness_identity,
    launch_options,
    selected_browser,
)
from tests.test_dashboard.load_browser import activity_diagnostic, wait_for_dashboard_route
from tests.test_dashboard.navigation_probe import (
    NavigationProbe,
    serialized_hub_post_counts,
    serialized_hub_redirect_counts,
)
from tests.test_dashboard.test_registry import activate, publish
from tests.test_workspaces.test_linux import port, safe_diagnostics, wait_for

pytestmark = [
    pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True),
    pytest.mark.skipif(
        os.environ.get("JARVIS_TEST_DASHBOARD_NATIVE") != "1",
        reason="requires the owned root Linux dashboard fixture",
    ),
]


async def previous_viewer_denied(page, endpoint, old_url, sid, *, observations=None, viewer=None):
    async def observed_get(stage, url, **kwargs):
        started = time.monotonic()
        row = {"viewer": viewer, "stage": stage}
        try:
            result = await page.request.get(url, max_redirects=0, timeout=5000, **kwargs)
            row["status"] = result.status
            return result
        except BaseException as error:
            # The enclosing hard deadline cancels this task. Retain that stage
            # and elapsed time without serializing cookies, URLs or session IDs.
            row["error_type"] = type(error).__name__
            raise
        finally:
            row["elapsed_seconds"] = round(time.monotonic() - started, 6)
            if observations is not None:
                observations.append(row)

    denied = await observed_get(
        "native-authority", endpoint + "/authorize", params={"session": sid}
    )
    assert denied.status == 403
    unavailable = await observed_get("retired-route", old_url)
    # An old backend already unavailable during cleanup can return503;
    # native authority must independently return the exact403 above.
    assert unavailable.status in {403, 503}
    return unavailable.status


async def reopen_updated_viewers(f, config, pages, review, release, evidence):
    """Exercise real owner HTTP publication, stale-route denial and reopening."""
    import uuid

    from tests.test_collaboration.test_linux import token

    changed = f["release"].model_copy(update={"data_disclosure": "Reopening regression update."})
    with f["publisher"]() as author:
        next_release = author.prepare(changed, "dashboard_retention_v1")
    with f["publisher"]("ops") as reviewer:
        next_review = reviewer.review(next_release)
    owner_token = token(
        "sqlite:///" + str(config.root / "hub.sqlite"), f["workspace_users"]["alice"].username
    )
    endpoint = config.public_url + "/hub/api/dashboards/" + f["app"].id
    version = 1
    async with httpx.AsyncClient(
        trust_env=False, timeout=120, headers={"Authorization": "token " + owner_token}
    ) as client:
        for action, reviewed, expected_release in [
            ("publish", next_review, next_release),
            ("rollback", review, release),
        ]:
            old_urls = [page.url for page in pages]
            with Registry(config, f["dashboard_env"]) as registry:
                sessions = registry.sessions()
            old_sessions = [
                next(s["id"] for s in sessions if s["username"] == f["accounts"][actor].username)
                for actor in ["alice", "bob"]
            ]
            for page, sid in zip(pages, old_sessions, strict=True):
                permitted = await page.request.get(
                    endpoint + "/authorize", params={"session": sid}, max_redirects=0, timeout=5000
                )
                assert permitted.status == 200
            response = await client.post(
                endpoint + "/releases",
                json={
                    "action": action,
                    "review": reviewed,
                    "expected_version": version,
                    "request": uuid.uuid4().hex,
                },
            )
            assert response.status_code == 200
            version += 1
            assert response.json()["version"] == version
            denied_at = time.monotonic()
            route_statuses = []
            observations = evidence.setdefault(action + "_denial_observations", [])
            async with asyncio.timeout(5):
                for index, (page, old_url, sid) in enumerate(
                    zip(pages, old_urls, old_sessions, strict=True)
                ):
                    route_statuses.append(
                        await previous_viewer_denied(
                            page, endpoint, old_url, sid, observations=observations, viewer=index
                        )
                    )
            assert time.monotonic() - denied_at <= 5
            evidence[action + "_native_sessions_denied"] = True
            evidence[action + "_old_route_statuses"] = route_statuses
            elapsed = []
            for page in pages:
                started = time.monotonic()
                async with asyncio.timeout(120):
                    opened = await page.goto(config.public_url + "/hub/dashboards/" + f["app"].id)
                    assert opened is not None and opened.status == 200
                    button = page.get_by_role("button", name="Open dashboard", exact=True)
                    if await button.count():
                        await button.click(timeout=120000)
                    await wait_for_dashboard_route(page)
                    await page.get_by_role("slider").wait_for(timeout=120000)
                    expected = f"Mean close: {f['release'].manifest.metrics['mean_close'] * 2:.4f}"
                    await page.get_by_text(expected, exact=True).wait_for(timeout=30000)
                elapsed.append(round(time.monotonic() - started, 3))
            status = await client.get(endpoint + "/releases")
            assert status.status_code == 200
            assert status.json()["active_release"] == expected_release
            evidence[action + "_viewer_reopening_seconds"] = elapsed
    evidence["owner_http_update_and_rollback_reopen_both_viewers"] = True
    return version


async def browsers(f, config, evidence):
    from playwright.async_api import async_playwright

    release, review = publish(f)
    activate(f, review)
    version = 1
    with f["publisher"]() as author:
        author.grant(f["app"].hub, f["app"].id, "user", f["workspace_users"]["alice"].username)
        author.grant(f["app"].hub, f["app"].id, "group", "demo_group")
    # The reviewed app disclosure is independent of Bob's private raw-data
    # rights. Remove the latter; the app must use its distinct app login.
    from psycopg import sql

    f["owner"].execute("DELETE FROM research_dataset_grant WHERE login=%s", (f["roles"]["bob"],))
    for source in f["workspace_users"]["bob"].analysis.data.sources.values():
        f["source_admin"].execute(
            sql.SQL(
                "REVOKE SELECT ON derived_bars,derived_positions,derived_publications FROM {}"
            ).format(sql.Identifier(source.user))
        )
    f["owner"].commit()
    f["source_admin"].commit()
    async with async_playwright() as playwright, AsyncExitStack() as network:
        name = selected_browser()
        # Per-viewer Docker bridge changes belong to the server fixture, not
        # the real client's network topology. Keep the original fixture preferences.
        from tests.test_dashboard.network_namespace import stable_browser

        options = launch_options(name, docker_fixture=True)
        options = await network.enter_async_context(
            stable_browser(
                engine(playwright, name),
                options,
                config.public_url,
                config.root / "browser-transport",
                evidence.setdefault("browser_transport", {}),
            )
        )
        browser = await engine(playwright, name).launch(**options)
        evidence["client"] = client_identity(name, browser.version)
        evidence["fixture_browser_preferences"] = options.get("firefox_user_prefs", {})
        evidence["harness"] = harness_identity()
        contexts, pages = [], []
        try:
            for actor in ("alice", "bob"):
                context = await browser.new_context()
                contexts.append(context)
                page = await context.new_page()
                page.set_default_navigation_timeout(120000)
                pages.append(page)
                navigation = NavigationProbe(
                    evidence.setdefault("navigation", {}).setdefault(actor, {})
                )
                await navigation.install(page)

                def console(message):
                    if "form-action" in message.text or "Content Security Policy" in message.text:
                        evidence["browser_csp_failures"] = (
                            evidence.get("browser_csp_failures", 0) + 1
                        )

                denied = asyncio.Event()

                async def response(reply, denied=denied):
                    if reply.status >= 400:
                        route = urlsplit(reply.url).path
                        known = (
                            "/dashboard/health",
                            "/dashboard/healthz",
                            "/dashboard/api/status",
                            "/dashboard/api/version",
                            "/dashboard/api/kernel/status",
                            "/dashboard/ws",
                            "/dashboard/sse",
                            "/dashboard/api/kernel/set_ui_element_value",
                            "/dashboard/",
                            "/oauth_callback",
                        )
                        category = next((item for item in known if route.endswith(item)), None)
                        if category is None:
                            category = (
                                "dashboard_assets"
                                if "/dashboard/assets/" in route
                                else "hub"
                                if "/hub/" in route
                                else "other"
                            )
                        counts = evidence.setdefault("http_failure_counts", {})
                        key = category + ":" + str(reply.status)
                        counts[key] = counts.get(key, 0) + 1
                        if reply.status == 403:
                            raw = await reply.body()
                            reasons = (
                                "Dashboard route denied",
                                "Dashboard host denied",
                                "Dashboard origin denied",
                                "Dashboard permission unavailable",
                                "Dashboard permission",
                                "not allowed",
                            )
                            reason = next(
                                (text for text in reasons if text.encode() in raw), "unknown"
                            )
                            evidence.setdefault("denial_reason_counts", {})[reason] = (
                                evidence.setdefault("denial_reason_counts", {}).get(reason, 0) + 1
                            )
                            if category in {
                                "dashboard_assets",
                                "/dashboard/",
                                "/dashboard/health",
                                "/dashboard/healthz",
                                "/dashboard/ws",
                                "/dashboard/sse",
                            }:
                                denied.set()

                def socket_created(socket, denied=denied):
                    import re

                    path = urlsplit(socket.url).path
                    path = re.sub(r"/user/[^/]+", "/user/<account>", path)
                    path = re.sub(r"[0-9a-f]{16,}", "<id>", path)
                    path = path[:240]
                    entry = {"path": path, "received_frames": 0, "sent_frames": 0}
                    evidence.setdefault("websocket_connections", []).append(entry)

                    async def capture_boundary():
                        import re

                        import docker

                        def collect():
                            counts = {}
                            for container in docker.from_env().containers.list(
                                all=True, filters={"label": "jarvis.workspace.hub=" + config.hub}
                            ):
                                text = container.logs(tail=120).decode(errors="replace")
                                for kind, stage, status in re.findall(
                                    r"dashboard_boundary \w+ kind=(\w+) stage=(\w+) status=(\d+)",
                                    text,
                                ):
                                    key = stage + ":" + kind + ":" + status
                                    counts[key] = counts.get(key, 0) + 1
                            return counts

                        try:
                            evidence["live_boundary_counts"] = await asyncio.to_thread(collect)
                        except Exception:
                            evidence["live_boundary_diagnostic_unavailable"] = True

                    def received(_):
                        entry["received_frames"] += 1

                    def sent(_):
                        entry["sent_frames"] += 1

                    def failed(error):
                        entry["error"] = "forbidden" if "403" in str(error) else "connection_error"
                        denied.set()

                    socket.on("framereceived", received)
                    socket.on("framesent", sent)
                    socket.on("socketerror", failed)

                    def closed():
                        entry["closed"] = True
                        asyncio.create_task(capture_boundary())

                    socket.on("close", closed)

                page.on("websocket", socket_created)
                page.on("console", console)
                page.on("response", response)
                await page.goto(config.public_url + "/hub/login?next=%2Fhub%2Fhome")
                await page.locator('input[name="username"]').fill(
                    f["workspace_users"][actor].username
                )
                await page.locator('input[name="password"]').fill("fixture-" + actor + "-only")
                await page.locator('input[type="submit"],button[type="submit"]').first.click()
                await page.wait_for_url("**/hub/home", timeout=30000)
                started = time.monotonic()
                await page.goto(config.public_url + "/hub/dashboards/" + f["app"].id)
                await page.get_by_role("button", name="Open dashboard", exact=True).click(
                    timeout=125000
                )
                try:
                    await wait_for_dashboard_route(page)
                except Exception:
                    await navigation.snapshot(page)
                    expected = f"Mean close: {f['release'].manifest.metrics['mean_close'] * 2:.4f}"
                    state = await activity_diagnostic(page, 2, expected)
                    state["stage"] = "navigation"
                    evidence.setdefault("initial_readiness_failure", {})[actor] = state
                    raise
                widget = asyncio.create_task(page.get_by_role("slider").wait_for(timeout=120000))
                rejected = asyncio.create_task(denied.wait())
                try:
                    done, _ = await asyncio.wait(
                        {widget, rejected}, return_when=asyncio.FIRST_COMPLETED, timeout=120
                    )
                    if rejected in done:
                        raise AssertionError(
                            "A required dashboard route returned a denied response"
                        )
                    assert widget in done, "dashboard cold readiness exceeded its bound"
                    await widget
                finally:
                    for task in (widget, rejected):
                        if not task.done():
                            task.cancel()
                    await asyncio.gather(widget, rejected, return_exceptions=True)
                expected = f"Mean close: {f['release'].manifest.metrics['mean_close'] * 2:.4f}"
                await page.get_by_text(expected, exact=True).wait_for(timeout=30000)
                await page.get_by_text(
                    "Pinned known-at: " + f["release"].manifest.request.known_at.isoformat(),
                    exact=True,
                ).wait_for(timeout=5000)
                cold = time.monotonic() - started
                assert cold <= 120
                evidence.setdefault("cold_seconds", []).append(round(cold, 3))
            evidence["two_individual_browser_logins"] = True
            evidence["app_disclosure_without_personal_raw_grants"] = True
            if not f.get("load"):
                version = await reopen_updated_viewers(f, config, pages, review, release, evidence)
            third_context = await browser.new_context()
            contexts.append(third_context)
            third_page = await third_context.new_page()
            await third_page.goto(config.public_url + "/hub/login?next=%2Fhub%2Fhome")
            await third_page.locator('input[name="username"]').fill(
                f["workspace_users"]["third"].username
            )
            await third_page.locator('input[name="password"]').fill("fixture-third-only")
            await third_page.locator('input[type="submit"],button[type="submit"]').first.click()
            await third_page.wait_for_url("**/hub/home", timeout=30000)
            ungranted = await third_page.goto(config.public_url + "/hub/dashboards/" + f["app"].id)
            assert ungranted is not None and ungranted.status == 403
            from tests.test_collaboration.test_linux import token

            third_token = token(
                "sqlite:///" + str(config.root / "hub.sqlite"),
                f["workspace_users"]["third"].username,
            )
            async with httpx.AsyncClient(
                trust_env=False, timeout=10, headers={"Authorization": "token " + third_token}
            ) as outsider:
                copied = await outsider.get(pages[0].url)
                assert copied.status_code == 403
            evidence["registered_ungranted_third_and_copied_route_denied"] = True
            await pages[0].get_by_role("slider").focus()
            await pages[0].keyboard.press("ArrowRight")
            await (
                pages[0]
                .get_by_text(
                    f"Mean close: {f['release'].manifest.metrics['mean_close'] * 3:.4f}", exact=True
                )
                .wait_for(timeout=30000)
            )
            assert (
                await pages[1]
                .get_by_text(
                    f"Mean close: {f['release'].manifest.metrics['mean_close'] * 2:.4f}", exact=True
                )
                .count()
                == 1
            )
            evidence["independent_native_query_widget_state"] = True
            alice_token = token(
                "sqlite:///" + str(config.root / "hub.sqlite"),
                f["workspace_users"]["alice"].username,
            )
            with Registry(config, f["dashboard_env"]) as registry:
                sessions = registry.sessions()
                assert len(sessions) == 2
                for session in sessions:
                    assert (
                        registry.authorize_session(f["app"].id, session["id"])["release"] == release
                    )
            async with httpx.AsyncClient(
                trust_env=False, timeout=10, headers={"Authorization": "token " + alice_token}
            ) as client:
                management = await client.get(
                    config.public_url + "/hub/api/dashboards/" + f["app"].id + "/releases"
                )
                assert management.status_code == 200
                assert management.json()["active_release"] == release
                assert management.json()["version"] == version
                bob_token = token(
                    "sqlite:///" + str(config.root / "hub.sqlite"),
                    f["workspace_users"]["bob"].username,
                )
                peer_management = await client.get(
                    config.public_url + "/hub/api/dashboards/" + f["app"].id + "/releases",
                    headers={"Authorization": "token " + bob_token},
                )
                assert peer_management.status_code == 403
                evidence["owner_release_status_and_peer_management_denial"] = True
                base = pages[0].url.split("/dashboard/", 1)[0]
                own = next(s for s in sessions if s["username"] == f["accounts"]["alice"].username)
                own_health = await client.get(base + "/dashboard/health")
                assert own_health.status_code == 200
                peer = await client.get(pages[1].url)
                assert peer.status_code == 403
                rejected = await client.get(
                    base + "/dashboard/health", headers={"Origin": "http://foreign.invalid"}
                )
                assert rejected.status_code == 403
                bad_host = {
                    "Host": "foreign.invalid",
                    "X-Forwarded-Host": urlsplit(base).netloc,
                }
                redirected = await client.get(base + "/dashboard/health", headers=bad_host)
                assert redirected.status_code in {403, 503}
                assert "Location" not in redirected.headers
                if redirected.status_code == 503:
                    assert redirected.headers["Cache-Control"] == "no-store"
                # A recognized dashboard route reaching Hub fallback denies
                # before canonicalization. Exercise the actual backend Host check,
                # still using the same individually bound OAuth identity.
                import docker

                backend = docker.from_env().containers.get(own["container_id"])
                backend.reload()
                networks = backend.attrs["NetworkSettings"]["Networks"]
                assert len(networks) == 1
                address = next(iter(networks.values()))["IPAddress"]
                internal = "http://" + address + ":8888" + urlsplit(base).path
                own_health = await client.get(
                    internal + "/dashboard/health", headers={"Host": urlsplit(base).netloc}
                )
                assert own_health.status_code == 200
                rejected = await client.get(internal + "/dashboard/health", headers=bad_host)
                assert rejected.status_code == 403
                for headers in ({}, {"Origin": "http://foreign.invalid"}):
                    rejected = await client.post(
                        base + "/dashboard/api/kernel/set_ui_element_value",
                        headers=headers,
                        json={"objectIds": ["untrusted"], "values": [1]},
                    )
                    assert rejected.status_code == 403
                for method, path, status in (
                    ("POST", "/api/kernels", 403),
                    ("GET", "/api/contents", 403),
                    # The generic proxy extension is disabled and its route
                    # is absent. Registered control/source routes deny at auth.
                    ("GET", "/proxy/127.0.0.1:8888/api", 404),
                    ("POST", "/dashboard/api/kernel/execute", 403),
                    ("GET", "/dashboard/@file/secret", 403),
                ):
                    response = await client.request(method, base + path)
                    assert response.status_code == status, (method, path, response.status_code)
                forged = await client.post(
                    config.public_url + "/hub/api/dashboards/" + f["app"].id + "/authorize",
                    params={"session": own["id"]},
                    json={"event": "query_started", "query": "a" * 32},
                )
                assert forged.status_code == 403
                other = next(s for s in sessions if s["username"] == f["accounts"]["bob"].username)
                selected_peer = await client.get(
                    config.public_url + "/hub/api/dashboards/" + f["app"].id + "/authorize",
                    params={"session": other["id"]},
                )
                assert selected_peer.status_code == 403
            async with httpx.AsyncClient(trust_env=False, timeout=10) as anonymous:
                spoofed = await anonymous.get(
                    base + "/dashboard/health",
                    headers={
                        "X-Remote-User": f["workspace_users"]["alice"].username,
                        "X-Forwarded-User": f["workspace_users"]["alice"].username,
                        "X-Auth-Request-User": f["workspace_users"]["alice"].username,
                    },
                )
                assert spoofed.status_code in {302, 403}
            evidence["peer_session_origin_host_and_forwarded_identity_denied"] = True
            records = (
                f["owner"]
                .execute(
                    "SELECT actor,operation FROM workspace_event WHERE target=%s "
                    "AND operation LIKE 'dashboard_query_%%'",
                    (f["app"].id,),
                )
                .fetchall()
            )
            f["owner"].commit()
            assert {
                actor
                for actor, operation in records
                if operation.startswith("dashboard_query_finished:")
            } == {
                f["workspace_users"]["alice"].username,
                f["workspace_users"]["bob"].username,
            }
            evidence["native_viewer_query_audit_and_browser_forgery_denial"] = True
            evidence["control_source_and_arbitrary_proxy_denied"] = True
            if f.get("load"):
                from tests.test_dashboard.load_browser import qualify

                await qualify(browser, contexts, pages, f, config, evidence)
            revoked_at = time.monotonic()
            admin.member(
                f["owner"],
                config.hub,
                "demo_group",
                f["workspace_users"]["bob"].username,
                enabled=False,
            )
            f["owner"].commit()
            # Observe the real session/container removal, not just an allow()
            # decision. Alice's independent backend remains available.
            end = time.monotonic() + 5
            while time.monotonic() < end:
                with Registry(config, f["dashboard_env"]) as registry:
                    remaining = registry.sessions()
                if not any(s["username"] == f["accounts"]["bob"].username for s in remaining):
                    break
                await asyncio.sleep(0.1)
            assert not any(s["username"] == f["accounts"]["bob"].username for s in remaining)
            evidence["group_revocation_seconds"] = round(time.monotonic() - revoked_at, 3)
            assert evidence["group_revocation_seconds"] <= 5
            if f.get("load"):
                assert len(remaining) == 9
                evidence["group_revocation_preserves_nine_live_peers"] = True
            await pages[0].get_by_role("slider").focus()
            await pages[0].keyboard.press("ArrowRight")
            await (
                pages[0]
                .get_by_text(
                    f"Mean close: {f['release'].manifest.metrics['mean_close'] * 4:.4f}", exact=True
                )
                .wait_for(timeout=30000)
            )
            evidence["peer_survives_group_revocation"] = True
            # Remove the remaining viewer's native app-source grant while the
            # real browser/socket/container are live. No browser claim may keep
            # serving a formerly approved disclosure after this policy change.
            revoked_at = time.monotonic()
            f["owner"].execute(
                "DELETE FROM research_dataset_grant WHERE login=%s AND dataset='positions'",
                (f["accounts"]["alice"].analysis.governance.authority.user,),
            )
            f["owner"].commit()
            end = time.monotonic() + 5
            while time.monotonic() < end:
                with Registry(config, f["dashboard_env"]) as registry:
                    remaining = registry.sessions()
                if not any(s["username"] == f["accounts"]["alice"].username for s in remaining):
                    break
                await asyncio.sleep(0.1)
            assert not any(s["username"] == f["accounts"]["alice"].username for s in remaining)
            if f.get("load"):
                assert {s["username"] for s in remaining} == {
                    f["accounts"]["load_" + str(index)].username for index in range(2, 10)
                }
                evidence["source_revocation_preserves_eight_live_peers"] = True
            else:
                assert not remaining
            evidence["source_policy_revocation_seconds"] = round(time.monotonic() - revoked_at, 3)
            assert evidence["source_policy_revocation_seconds"] <= 5
            async with httpx.AsyncClient(
                trust_env=False, timeout=10, headers={"Authorization": "token " + alice_token}
            ) as client:
                unavailable = await client.get(
                    config.public_url + "/hub/api/dashboards/" + f["app"].id + "/authorize",
                    params={"session": own["id"]},
                )
                assert unavailable.status_code == 403
                import uuid

                body = {
                    "action": "unpublish",
                    "expected_version": version,
                    "request": uuid.uuid4().hex,
                }
                endpoint = config.public_url + "/hub/api/dashboards/" + f["app"].id + "/releases"
                changed = await client.post(endpoint, json=body, timeout=45)
                assert changed.status_code == 200 and changed.json()["version"] == version + 1
                repeated = await client.post(endpoint, json=body, timeout=45)
                assert repeated.status_code == 200 and repeated.json()["version"] == version + 1
                final = await client.get(endpoint)
                assert final.status_code == 200 and final.json()["state"] == "unpublished"
                evidence["owner_http_unpublish_and_idempotent_retry"] = True
                with Registry(config, f["dashboard_env"]) as registry:
                    assert not registry.sessions()
                if f.get("load"):
                    evidence["unpublish_stops_eight_retained_load_peers"] = True
                    # Collect independent functional operations even if the
                    # load metric fails; acceptance still requires this gate.
                    from tests.test_dashboard.load_qualification import qualify

                    qualify(
                        evidence,
                        os.environ.get("JARVIS_DASHBOARD_QUALIFICATION_SCOPE", "capacity"),
                    )
            evidence["qualified_slice"] = True
        finally:
            for context in contexts:
                await context.close()
            await browser.close()


@pytest.mark.parametrize("load", [False, True])
def test_native_managed_dashboard_viewers(dashboard, tmp_path, load):
    assert platform.system() == "Linux" and os.geteuid() == 0
    from jupyterhub.utils import subdomain_hook_idna

    import docker

    f = dashboard
    if load:
        from tests.test_dashboard.load_fixture import provision

        provision(f)
        f["load"] = True
    config = f["config"].model_copy(update={"dashboards": True, "port": port(), "api_port": port()})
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
    identities = [*f["workspace_users"].values(), *f["accounts"].values()]
    domains = ["hub.rex006.test", "rex006.test"] + [
        subdomain_hook_idna(u.username, "hub.rex006.test", kind="user") for u in identities
    ]
    hosts = Path("/etc/hosts")
    original_hosts = hosts.read_bytes()
    env = (
        dict(os.environ)
        | f["dashboard_env"]
        | {"NO_PROXY": ",".join(domains), "no_proxy": ",".join(domains)}
    )
    log = tmp_path / "hub.log"
    client = docker.from_env()
    process = None
    accounts = []
    evidence = {
        "schema_version": 1,
        "load_qualification": {
            "scope": os.environ.get("JARVIS_DASHBOARD_QUALIFICATION_SCOPE", "capacity")
            if load
            else None,
            "performance_qualified": False,
        },
        "qualified_slice": False,
        "service_acceptance": False,
        "provider_acceptance": False,
        "scope": "synthetic local Linux Hub and " + ("ten" if load else "two") + " app viewers",
        "image": f["workspace_policy"].image,
        "profile": f["workspace_policy"].profile.model_dump(mode="json"),
    }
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
                    "tests.test_dashboard.navigation_hub",
                    "--config",
                    str(config_path),
                ],
                env=env,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        with httpx.Client(trust_env=False, timeout=5) as client_http:
            wait_for(lambda: client_http.get(config.public_url + "/hub/login").status_code == 200)
        asyncio.run(browsers(f, config, evidence))
    finally:
        if not evidence["qualified_slice"]:
            evidence["hub_process_exit_code"] = process.poll() if process is not None else None
            with suppress(Exception), Registry(config, env) as registry:
                evidence["failure_session_states"] = [s["status"] for s in registry.sessions()]
            if log.exists():
                text = log.read_text()
                evidence["authority_admission_failure_counts"] = dict(
                    collections.Counter(
                        ":".join(match)
                        for match in re.findall(
                            r"authority_admission lane=(\w[\w-]*) kind=(\w+) cause=(\w+)", text
                        )
                    )
                )
                print(safe_diagnostics(text))
            boundaries = collections.Counter()
            sources = collections.Counter()
            for container in client.containers.list(
                all=True, filters={"label": "jarvis.workspace.hub=" + config.hub}
            ):
                with suppress(Exception):
                    text = container.logs(tail=4096).decode(errors="replace")
                    boundaries.update(
                        ":".join(match)
                        for match in re.findall(
                            r"dashboard_boundary \w+ kind=(\w+) stage=(\w+) status=(\d+)", text
                        )
                    )
                    sources.update(
                        ":".join(match)
                        for match in re.findall(
                            r"dashboard_boundary \w+ kind=(\w+) stage=(\w+) status=(\d+) "
                            r"at=([\w-]+\.py):(\d+)",
                            text,
                        )
                    )
                    print(safe_diagnostics(text))
            evidence["native_boundary_failure_counts"] = dict(boundaries)
            evidence["native_boundary_source_counts"] = dict(sources)
        if process is not None:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        if log.exists():
            evidence["hub_dashboard_post_counts"] = serialized_hub_post_counts(log.read_text())
            evidence["hub_dashboard_redirect_counts"] = serialized_hub_redirect_counts(
                log.read_text()
            )
        errors = []
        controller = DashboardBroker(config, env)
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
        directory = Path(os.environ["JARVIS_REX008_EVIDENCE_DIRECTORY"])
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        (
            directory / ("dashboard-native-load.json" if load else "dashboard-native-slice.json")
        ).write_text(json.dumps(evidence, indent=2) + "\n")
        if evidence["qualified_slice"]:
            assert evidence["cleanup"] == {
                "containers": 0,
                "networks": 0,
                "home_images": 0,
                "errors": [],
            }


def test_native_dashboard_publication_update_failure_rollback_and_unpublish(dashboard):
    """Actual image/SQL preflight; no readiness function is mocked or pre-attested."""
    import uuid

    from jobs.common.dashboard.lifecycle import Lifecycle
    from jobs.common.workspaces.models import WorkspaceError

    f = dashboard
    f["config"].root.mkdir(mode=0o700)
    broker = DashboardBroker(f["config"], f["dashboard_env"])
    service = Lifecycle(broker)
    original, review = publish(f)
    started = time.monotonic()
    key = uuid.uuid4().hex
    evidence = {
        "scope": "synthetic native Linux dashboard release transaction",
        "service_acceptance": False,
        "provider_acceptance": False,
        "image": f["release"].manifest.request.image_digest,
        "profile": f["release"].manifest.request.runtime_profile.model_dump(mode="json"),
    }
    try:
        result = service.publish(f["app"].owner, f["app"].id, review, 0, key)
        assert result["version"] == 1
        assert service.publish(f["app"].owner, f["app"].id, review, 0, key) == result
        evidence["authenticated_initial_publication_seconds"] = time.monotonic() - started
        assert service.status(f["app"].owner, f["app"].id)["active_release"] == original

        bad = f["release"].model_copy(update={"readiness_metrics_sha256": "f" * 64})
        with f["publisher"]() as author:
            bad_id = author.prepare(bad, "dashboard_retention_v1")
        with f["publisher"]("ops") as reviewer:
            bad_review = reviewer.review(bad_id)
        with pytest.raises(WorkspaceError, match="previous release retained"):
            service.publish(f["app"].owner, f["app"].id, bad_review, 1, uuid.uuid4().hex)
        status = service.status(f["app"].owner, f["app"].id)
        assert status["active_release"] == original and status["version"] == 1
        assert status["candidates"][0]["state"] == "failed"
        evidence["unhealthy_candidate_preserves_accepted_release"] = True
        from tests.test_dashboard.fault_fixture import qualify as qualify_faults

        qualify_faults(f, service, review, evidence)

        changed = f["release"].model_copy(
            update={"data_disclosure": "Reviewed synthetic release two."}
        )
        with f["publisher"]() as author:
            next_id = author.prepare(changed, "dashboard_retention_v1")
        with f["publisher"]("ops") as reviewer:
            next_review = reviewer.review(next_id)
        assert (
            service.publish(f["app"].owner, f["app"].id, next_review, 1, uuid.uuid4().hex)[
                "version"
            ]
            == 2
        )
        with f["publisher"]() as author:
            author.grant(f["app"].hub, f["app"].id, "group", "demo_group")
        from tests.test_dashboard.recovery_fixture import restore

        broker, recovery_version, recovery_started = restore(f, broker, evidence)
        service = Lifecycle(broker)
        assert (
            service.publish(
                f["app"].owner, f["app"].id, review, recovery_version, uuid.uuid4().hex
            )["version"]
            == 4
        )
        evidence["registry_restore"]["rto_seconds"] = time.monotonic() - recovery_started
        assert evidence["registry_restore"]["rto_seconds"] <= 900
        assert service.status(f["app"].owner, f["app"].id)["active_release"] == original
        assert f["controller"](
            "SELECT dashboard_allowed(%s,%s,%s)",
            (f["app"].hub, f["workspace_users"]["bob"].username, f["app"].id),
        ) == (False,)
        evidence["rollback_keeps_current_group_revocation"] = True
        unpublish_key = uuid.uuid4().hex
        assert service.unpublish(f["app"].owner, f["app"].id, 4, unpublish_key)["version"] == 5
        assert service.unpublish(f["app"].owner, f["app"].id, 4, unpublish_key)["version"] == 5
        status = service.status(f["app"].owner, f["app"].id)
        assert status["state"] == "unpublished" and status["active_release"] is None
        evidence["qualified_release_transaction"] = True
    finally:
        service.reconcile()
        owned = {"label": "jarvis.workspace.hub=" + f["config"].hub}
        candidates = broker.client.containers.list(all=True, filters=owned)
        evidence["owned_candidate_containers_remaining"] = len(candidates)
        assert not candidates
        assert not list((broker.config.root / "dashboard-candidates").glob("*/environment.json"))
        evidence["projected_credentials_remaining"] = 0
        out = Path(os.environ["JARVIS_REX008_EVIDENCE_DIRECTORY"])
        out.mkdir(mode=0o700, parents=True, exist_ok=True)
        (out / "dashboard-release-transaction.json").write_text(
            json.dumps(evidence, indent=2) + "\n"
        )
