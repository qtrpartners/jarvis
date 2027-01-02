"""Ten actual authenticated viewers; fixed budgets and real UI result boundaries."""

import asyncio
import math
import re
import sys
import time
import zlib
from contextlib import suppress
from urllib.parse import urlsplit

import httpx
import pytest

from jobs.common.dashboard.store import Registry
from jobs.common.resources import Admission, ResourceError, cost_labels
from jobs.common.workspaces.ingress import policy_path
from tests.test_collaboration.test_linux import token
from tests.test_dashboard.navigation_probe import network_failure_code, route_kind


def readiness_network(page, capture=None):
    """Bounded native-load counters; never retain URLs, bodies or error text."""
    counts = {}
    capture_started = False

    def note(key):
        if key in counts or len(counts) < 128:
            counts[key] = counts.get(key, 0) + 1

    def kind(url):
        path = policy_path(url)
        if path.endswith("/dashboard/ws"):
            return "stream"
        if "/dashboard/assets/" in path or "/dashboard/public/" in path:
            return "asset"
        if path.endswith("/dashboard/"):
            return "dashboard"
        return route_kind(url)

    async def response(value):
        nonlocal capture_started
        note(f"response:{kind(value.url)}:{value.status}")
        if value.status == 403:
            if capture is not None and not capture_started and kind(value.url) == "asset":
                capture_started = True

                async def snapshot():
                    counts["native_denial_sources"] = await capture()

                asyncio.create_task(snapshot())
            server = value.headers.get("server", "").lower()
            server = (
                "tornado" if "tornado" in server else "uvicorn" if "uvicorn" in server else "other"
            )
            note("denial_server:" + server)
            mime = value.headers.get("content-type", "").split(";", 1)[0].lower()
            note(
                "denial_type:"
                + {"text/html": "html", "application/json": "json", "text/plain": "text"}.get(
                    mime, "other"
                )
            )
            if "x-mitmproxy-blocked-reason" in value.headers:
                note("denial_proxy_block:present")
            note("denial_hub:" + str("x-jupyterhub-version" in value.headers))
            encoding = value.headers.get("content-encoding", "identity").lower()
            note(
                "denial_encoding:"
                + (encoding if encoding in {"identity", "gzip", "br"} else "other")
            )
            request = value.request
            delay = request.timing.get("responseStart", -1)
            wait = "over_1_5s" if delay >= 1500 else "under_1_5s" if delay >= 0 else "unknown"
            note("denial_wait:" + wait)
            mode = request.headers.get("sec-fetch-mode", "unspecified")
            mode = mode if mode in {"cors", "no-cors", "navigate", "websocket"} else "other"
            site = request.headers.get("sec-fetch-site", "unspecified")
            site = site if site in {"same-origin", "same-site", "cross-site", "none"} else "other"
            origin = urlsplit(value.url)
            current = urlsplit(page.url)
            same = (origin.scheme, origin.netloc) == (current.scheme, current.netloc)
            note(f"denial_request:{mode}:{site}:same_origin={same}")
            try:
                length = value.headers.get("content-length", "")
                if not length.isdecimal() or int(length) > 4096:
                    note("denial_reason:unbounded_body")
                    return
                raw = await value.body()
                note("denial_body:" + ("empty" if not raw else "present"))
                if raw.startswith(b"\x1f\x8b"):
                    note("denial_wire_body:gzip")
                    raw = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(raw, 4096)
                markers = {
                    "permission": b"Dashboard permission",
                    "route": b"Dashboard route denied",
                    "host": b"Dashboard host denied",
                    "origin": b"Dashboard origin denied",
                    "xsrf": b"_xsrf",
                    "host_allowlist": b"is not allowed",
                    "unauthenticated": b"requires authentication",
                    "forbidden": b"Forbidden",
                    "https_only": b"Only HTTPS requests are allowed",
                    "public_access": b"Access denied",
                    "authorization": b"authorization",
                    "cross_origin": b"Cross Origin",
                    "unknown_origin": b"unknown origin",
                    "hub_page": b"JupyterHub",
                    "jupyter_page": b"Jupyter",
                    "access_scope": b"not allowed",
                    "denied": b"denied",
                }
                reason = next(
                    (key for key, marker in markers.items() if marker.lower() in raw.lower()),
                    "other",
                )
                note("denial_reason:" + reason)
            except Exception:
                note("denial_reason:unavailable")

    def failed(request):
        note(f"failed:{kind(request.url)}:{network_failure_code(request.failure)}")

    def socket(value):
        category = kind(value.url)
        note("socket:" + category)
        value.on("framereceived", lambda _: note("received:" + category))
        value.on("framesent", lambda _: note("sent:" + category))
        value.on("socketerror", lambda _: note("socket_error:" + category))
        value.on("close", lambda: note("socket_closed:" + category))

    page.on("response", response)
    page.on("requestfailed", failed)
    page.on("websocket", socket)
    page.on("pageerror", lambda _: note("page_error"))
    return counts


def dashboard_path(path):
    return re.search(r"/dashboard/(?:sessions/[0-9a-f]{32}/)?$", path) is not None


def widget_request(path):
    suffix = "/api/kernel/set_ui_element_value"
    return path.endswith(suffix) and dashboard_path(path[: -len(suffix)] + "/")


def dashboard_or_consent(url):
    path = urlsplit(str(url)).path
    return dashboard_path(path) or path == "/hub/api/oauth2/authorize"


async def wait_for_dashboard_route(page):
    """Observe routing; callers must still prove real widget/query readiness."""
    await page.wait_for_url(dashboard_or_consent, wait_until="commit", timeout=120000)
    if urlsplit(page.url).path == "/hub/api/oauth2/authorize":
        await page.locator('button[type="submit"],input[type="submit"]').first.click()


async def current(page):
    return int(
        await page.get_by_role("slider").evaluate(
            "element => element.getAttribute('aria-valuenow') ?? element.value"
        )
    )


async def activity_diagnostic(page, requested, expected):
    """Failure-only booleans/counts; no URL queries, widget values or payloads."""
    state = {"closed": page.is_closed()}
    if state["closed"]:
        return state
    try:
        async with asyncio.timeout(2):
            path = urlsplit(page.url).path
            state["at_oauth"] = path == "/hub/api/oauth2/authorize"
            state["at_dashboard"] = dashboard_path(path)
            state["document_has_focus"] = await page.evaluate("document.hasFocus()")
            state["slider_count"] = await page.get_by_role("slider").count()
            if state["slider_count"] == 1:
                state["at_requested_slider_value"] = await current(page) == requested
            state["data_unavailable_visible"] = await page.get_by_text(
                "Data unavailable. Retry after access and service are restored.", exact=True
            ).is_visible()
            state["expected_result_visible"] = await page.get_by_text(
                expected, exact=True
            ).is_visible()
    except Exception as error:
        state["diagnostic_error"] = type(error).__name__
    return state


async def step(page, scale, f, dom=None):
    old = await current(page)
    await page.get_by_role("slider").focus()
    expected = f"Mean close: {f['release'].manifest.metrics['mean_close'] * scale:.4f}"
    if dom is not None:
        # Diagnostic only: compare actual visible DOM arrival with locator
        # observation. Register/start before the original Python input boundary.
        await page.evaluate(
            """expected => {
          const probe = {started: performance.now(), startedUnix: Date.now()/1000,
                         ready: null, readyUnix: null};
          const roots = new Set();
          const discover = root => {
            if (roots.has(root)) return;
            roots.add(root); probe.observer.observe(root, {
              subtree: true, childList: true, characterData: true, attributes: true
            });
          };
          const check = () => {
            discover(document.body);
            for (const root of roots) {
              for (const element of root.querySelectorAll('*')) {
                if (element.shadowRoot) discover(element.shadowRoot);
                if (element.textContent.trim() !== expected ||
                    getComputedStyle(element).visibility !== 'visible') continue;
                const range = document.createRange(); range.selectNodeContents(element);
                const box = range.getBoundingClientRect();
                if (box.width && box.height) {
                  probe.ready = performance.now(); probe.readyUnix = Date.now()/1000;
                  probe.observer.disconnect(); return;
                }
              }
            }
          };
          probe.observer = new MutationObserver(check);
          window.__jarvisLoadDOM = probe; check();
        }""",
            expected,
        )
    started = time.monotonic()
    try:
        await page.keyboard.press("ArrowRight" if scale > old else "ArrowLeft")
        await page.get_by_text(expected, exact=True).wait_for(timeout=30000)
        return time.monotonic() - started
    finally:
        if dom is not None:
            value = None
            with suppress(Exception):
                value = await page.evaluate("""() => {
                  const probe = window.__jarvisLoadDOM;
                  probe.observer.disconnect(); delete window.__jarvisLoadDOM;
                  return {seconds: probe.ready === null ? null :
                            (probe.ready - probe.started) / 1000,
                          input_unix: probe.startedUnix, ready_unix: probe.readyUnix};
                }""")
            dom.extend(
                [value["seconds"], value["input_unix"], value["ready_unix"]]
                if value is not None
                else [None, None, None]
            )


async def qualify(browser, contexts, first_pages, f, config, evidence):
    capture_task = None

    async def capture():
        nonlocal capture_task
        from tests.test_dashboard.load_diagnostics import denied_boundary

        if capture_task is None:
            capture_task = asyncio.create_task(denied_boundary(config.hub))
        return await asyncio.shield(capture_task)

    async def open_viewer(index):
        actor = "load_" + str(index)
        context = await browser.new_context()
        contexts.append(context)
        page = await context.new_page()
        network = readiness_network(page, capture)
        await page.goto(config.public_url + "/hub/login?next=%2Fhub%2Fhome")
        await page.locator('input[name="username"]').fill(f["workspace_users"][actor].username)
        await page.locator('input[name="password"]').fill("fixture-" + actor + "-only")
        await page.locator('input[type="submit"],button[type="submit"]').first.click()
        await page.wait_for_url("**/hub/home", timeout=30000)
        started = time.monotonic()
        stage = "navigation"
        try:
            await page.goto(config.public_url + "/hub/dashboards/demo")
            await page.get_by_role("button", name="Open dashboard", exact=True).click(
                timeout=120000
            )
            # Routing and application readiness are separate observations. A
            # browser's whole-document load event is not widget/query readiness.
            await wait_for_dashboard_route(page)
            stage = "widget"
            await page.get_by_role("slider").wait_for(timeout=120000)
        except Exception:
            expected = f"Mean close: {f['release'].manifest.metrics['mean_close'] * 2:.4f}"
            state = await activity_diagnostic(page, 2, expected)
            state["stage"] = stage
            state["network"] = dict(network)
            evidence.setdefault("load_readiness_failure", {})[str(index)] = state
            raise
        await page.get_by_text(
            f"Mean close: {f['release'].manifest.metrics['mean_close'] * 2:.4f}", exact=True
        ).wait_for(timeout=30000)
        seconds = time.monotonic() - started
        assert seconds <= 120
        return page, seconds

    extra = []
    activity_lock = asyncio.Lock()
    stopped = asyncio.Event()

    async def activity():
        # Cold readiness and idle expiration are independent budgets. Exercise
        # real widgets while admitting the cohort so earlier viewers stay active.
        while not stopped.is_set():
            async with activity_lock:
                pages = [*first_pages, *extra]
                values = await asyncio.gather(*(current(page) for page in pages))
                targets = [value + 1 if value < 9 else value - 1 for value in values]
                try:
                    await asyncio.gather(
                        *(step(page, value, f) for page, value in zip(pages, targets, strict=True))
                    )
                except Exception:
                    mean = f["release"].manifest.metrics["mean_close"]
                    evidence["preload_activity_failure"] = await asyncio.gather(
                        *(
                            activity_diagnostic(
                                page,
                                target,
                                f"Mean close: {mean * target:.4f}",
                            )
                            for page, target in zip(pages, targets, strict=True)
                        )
                    )
                    raise
                evidence["preload_activity_rounds"] = evidence.get("preload_activity_rounds", 0) + 1
            with suppress(TimeoutError):
                await asyncio.wait_for(stopped.wait(), timeout=20)

    heartbeat = asyncio.create_task(activity())
    retained = False
    try:
        opened = []
        for index in range(2, 10):
            value = await open_viewer(index)
            opened.append(value)
            extra.append(value[0])
            if heartbeat.done():
                await heartbeat
        stopped.set()
        await heartbeat
        with Registry(config, f["dashboard_env"]) as registry:
            sessions = registry.sessions()
            assert len(sessions) == 10
            assert len({s["username"] for s in sessions}) == 10
        ledger = Admission(config.admission, f["dashboard_env"])
        try:
            with pytest.raises(ResourceError, match="capacity"):
                ledger.acquire("small", cost_labels("small", {"RP_COST_OWNER": "eleventh_viewer"}))
        finally:
            ledger.close()

        pages = [*first_pages, *extra]
        from tests.test_dashboard import load_diagnostics

        evidence["load_host"] = load_diagnostics.host()
        evidence["load_authority"] = await load_diagnostics.authority(f, config, sessions)
        widget_network, proxy_timings, responses = [], [], []

        async def response_timings(request):
            reply = await request.response()
            if reply is not None:
                from tests.test_dashboard.load_diagnostics import server_timing

                proxy_timings.append(server_timing(await reply.header_value("server-timing")))

        def finished(request):
            if request.method == "POST" and widget_request(urlsplit(request.url).path):
                widget_network.append(round(request.timing["responseEnd"] / 1000, 4))
                responses.append(asyncio.create_task(response_timings(request)))

        for page in pages:
            page.on("requestfinished", finished)
        resources = load_diagnostics.resources(sessions)
        since = load_diagnostics.query_clock(config, f["dashboard_env"])
        batches, browser_clocks = [], []
        for batch_index in range(5):
            values = await asyncio.gather(*(current(page) for page in pages))
            dom = [[] for _ in pages]
            timings = await asyncio.gather(
                *(
                    step(page, value + 1 if value < 9 else value - 1, f, observed)
                    for page, value, observed in zip(pages, values, dom, strict=True)
                )
            )
            p95 = sorted(timings)[math.ceil(len(timings) * 0.95) - 1]
            batch = {
                "viewer_count": 10,
                "queries_per_viewer": 1,
                "warm_seconds": [round(seconds, 3) for seconds in timings],
                "warm_p95_seconds": p95,
                "diagnostic_visible_dom_seconds": [
                    observed[0] if observed else None for observed in dom
                ],
            }
            browser_clocks.append([(row[1], row[2]) for row in dom])
            batches.append(batch)
            if batch_index == 0:
                # Preserve the original first-cohort boundary and gate exactly.
                evidence["ten_viewer_load"] = batch | {
                    "cold_seconds": [round(seconds, 3) for _, seconds in opened],
                    "eleventh_denied": True,
                }
            evidence["repeat_warm_batches"] = batches
        await asyncio.gather(*responses)
        evidence["load_proxy_authorization_timings"] = proxy_timings
        try:
            evidence["load_worker_timings"] = load_diagnostics.worker_timings(
                sessions, config, f["dashboard_env"], since, f, browser_clocks
            )
        except Exception as error:
            # Diagnostic failure remains a failed gate but cannot suppress
            # independent functional revocation/unpublish evidence.
            evidence["load_worker_timing_error"] = type(error).__name__
        for page in pages:
            page.remove_listener("requestfinished", finished)
        evidence["load_widget_http_seconds"] = sorted(widget_network)
        evidence["load_governed_query"] = load_diagnostics.query_times(
            config, f["dashboard_env"], since
        )
        evidence["load_resources"] = load_diagnostics.resource_delta(
            resources, load_diagnostics.resources(sessions)
        )
        for index, page in enumerate(first_pages):
            expected = 3 if index == 0 else 2
            while (value := await current(page)) != expected:
                await step(page, value + 1 if value < expected else value - 1, f)
        retained = True
        evidence["load_peers_retained_for_revocation_and_unpublish"] = True
    finally:
        primary = sys.exc_info()[0]
        with Registry(config, f["dashboard_env"]) as registry:
            sessions = registry.sessions()
            evidence["load_terminal_state_counts"] = dict(
                registry.db.execute(
                    "SELECT status,count(*) FROM workspace_session WHERE hub=%s GROUP BY status",
                    (config.hub,),
                ).fetchall()
            )
        from tests.test_dashboard import load_diagnostics

        evidence["load_worker_failure_counts"] = load_diagnostics.worker_failures(sessions, f)
        stopped.set()
        if not heartbeat.done():
            heartbeat.cancel()
        results = await asyncio.gather(heartbeat, return_exceptions=True)
        if primary is None:
            for result in results:
                if isinstance(result, Exception):
                    raise result

        async def stop(index):
            key = token(
                "sqlite:///" + str(config.root / "hub.sqlite"),
                f["workspace_users"]["load_" + str(index)].username,
            )
            async with httpx.AsyncClient(trust_env=False, timeout=45) as client:
                reply = await client.post(
                    config.public_url + "/hub/api/dashboards/demo",
                    headers={"Authorization": "token " + key},
                    json={"action": "stop"},
                )
                assert reply.status_code == 200

        if not retained:
            cleanup = await asyncio.gather(*(stop(i) for i in range(2, 10)), return_exceptions=True)
            evidence["load_cleanup_errors"] = sum(
                isinstance(value, BaseException) for value in cleanup
            )
            if primary is None:
                assert evidence["load_cleanup_errors"] == 0
                with Registry(config, f["dashboard_env"]) as registry:
                    assert len(registry.sessions()) == 2
