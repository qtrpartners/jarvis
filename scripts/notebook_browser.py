"""Browser acceptance against loopback tunnels, using owned synthetic files only.

No traces, screenshots, HTTP bodies, notebook outputs or credentials are retained.
The optional qualification extra and Chromium belong to the test runner only.
"""

from __future__ import annotations

from urllib.parse import urlencode, urlsplit


def loopback(url: str) -> None:
    parsed = urlsplit(url)
    if (
        parsed.scheme != "http"
        or parsed.hostname != "127.0.0.1"
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
    ):
        raise ValueError("browser qualification requires a credential-free loopback tunnel")


def qualify(
    marimo_url: str,
    jupyter_url: str,
    token: str,
    *,
    native_path: str,
    jupyter_path: str,
) -> dict[str, bool]:
    """Edit/save/reopen the caller-created qualification files in both real UIs."""
    from playwright.sync_api import sync_playwright

    loopback(marimo_url)
    loopback(jupyter_url)
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch()
        try:
            context = browser.new_context()
            page = context.new_page()
            page.set_default_timeout(60000)
            page.goto(marimo_url)
            if "/auth/login" not in page.url:
                raise ValueError("anonymous editor access was not denied")
            page.locator('input[type="password"]').fill(token)
            page.locator('button[type="submit"]').click()
            page.wait_for_url(marimo_url.rstrip("/") + "/")
            received: list[bool] = []
            sockets: list[str] = []

            def websocket(socket):
                if not sockets:
                    sockets.append(socket.url)
                socket.on("framereceived", lambda _: received.append(True))

            page.on("websocket", websocket)
            page.goto(marimo_url + "/?" + urlencode({"file": native_path}))
            editor = page.locator(".cm-content").first
            try:
                editor.wait_for()
            except Exception:
                # The files here are caller-owned synthetic probes. Redact the
                # login value even if a server regression renders it as text.
                detail = page.locator("body").inner_text()[:1200].replace(token, "[redacted]")
                raise ValueError("synthetic Marimo editor unavailable: " + detail) from None
            # The editor element mounts before the notebook session hydrates.
            # Editing that placeholder loses the change when initial state arrives.
            page.wait_for_function(
                "document.querySelector('.cm-content')?.textContent.includes('original')"
            )
            page.wait_for_load_state("networkidle")
            with page.expect_response(
                lambda r: (
                    "/api/marimo/v1/notebooks/" in r.url
                    and urlsplit(r.url).path.endswith("/save")
                    and r.status == 200
                )
            ):
                editor.click()
                editor.press("ControlOrMeta+a")
                page.keyboard.insert_text('value = "jarvis-browser-saved"')
                page.keyboard.press("ControlOrMeta+s")
            page.reload()
            page.wait_for_function(
                "document.querySelector('.cm-content')?.textContent"
                ".includes('jarvis-browser-saved')"
            )
            if not received:
                raise ValueError("editor WebSocket did not receive a session frame")
            import httpx

            # Replay the observed upgrade route without cookies. An invalid or
            # guessed endpoint cannot establish this denial check.
            upgrade = urlsplit(sockets[0])._replace(scheme="http").geturl()
            with httpx.Client(trust_env=False, timeout=5, follow_redirects=False) as client:
                response = client.get(
                    upgrade,
                    headers={
                        "Connection": "Upgrade",
                        "Upgrade": "websocket",
                        "Sec-WebSocket-Version": "13",
                        "Sec-WebSocket-Key": "dGhlIHNhbXBsZSBub25jZQ==",
                    },
                )
                if response.status_code != 403:
                    raise ValueError("anonymous WebSocket upgrade was not denied")
            page.close()
            context.close()

            # Jupyter's existing private-tunnel access policy is unchanged here.
            context = browser.new_context()
            page = context.new_page()
            page.set_default_timeout(30000)
            page.goto(jupyter_url + "/lab/tree/" + jupyter_path)
            editor = page.locator(".jp-CodeCell .cm-content").first
            editor.wait_for()
            with page.expect_response(
                lambda r: (
                    "/api/contents/" in r.url and r.request.method == "PUT" and r.status == 200
                )
            ):
                editor.click()
                editor.press("ControlOrMeta+a")
                page.keyboard.insert_text('value = "jarvis-jupyter-saved"')
                page.keyboard.press("ControlOrMeta+s")
            page.reload()
            page.wait_for_function(
                "document.querySelector('.jp-CodeCell .cm-content')?.textContent"
                ".includes('jarvis-jupyter-saved')"
            )
            context.close()
        finally:
            browser.close()
    return {
        "anonymous_denied": True,
        "authenticated_websocket": True,
        "anonymous_websocket_denied": True,
        "marimo_save_reopen": True,
        "jupyter_save_reopen": True,
    }
