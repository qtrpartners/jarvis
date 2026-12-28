"""Native Safari component probe over a task-owned loopback WebDriver listener.

No browser settings or trust stores are changed. Only synthetic loopback apps
are allowed here; this probe does not qualify GCP ingress or Hub authorization.
"""

import time
from urllib.parse import urlsplit

import httpx

from tests.test_dashboard.browser_runtime import client_identity


def loopback_url(value):
    url = urlsplit(value)
    if (
        url.scheme != "http"
        or url.hostname != "127.0.0.1"
        or url.username is not None
        or url.password is not None
        or url.query
        or url.fragment
    ):
        raise ValueError("Native component probe requires a credential-free loopback HTTP URL")
    return value.rstrip("/")


class Safari:
    def __init__(self, endpoint):
        self.endpoint = loopback_url(endpoint)
        self.http = httpx.Client(trust_env=False, timeout=35)
        self.session = None

    def command(self, method, path, body=None):
        response = self.http.request(method, self.endpoint + path, json=body)
        value = response.json().get("value")
        if response.status_code >= 400:
            # Browser errors can contain URLs and source; never echo their bodies.
            raise RuntimeError("Native Safari WebDriver command failed")
        return value

    def open(self):
        value = self.command(
            "POST", "/session", {"capabilities": {"alwaysMatch": {"browserName": "safari"}}}
        )
        self.session = value["sessionId"]
        capabilities = value["capabilities"]
        if capabilities.get("browserName", "").lower() != "safari":
            raise RuntimeError("Native Safari is required")
        if capabilities.get("acceptInsecureCerts", False):
            raise RuntimeError("Native Safari must preserve certificate validation")
        return capabilities

    def call(self, path, body):
        return self.command("POST", "/session/" + self.session + path, body)

    def execute(self, script, *args):
        return self.call("/execute/sync", {"script": script, "args": list(args)})

    def until(self, script, *args, timeout=30):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if result := self.execute(script, *args):
                return result
            time.sleep(0.1)
        raise AssertionError("Native Safari component readiness exceeded its budget")

    def close(self):
        try:
            if self.session is not None:
                self.command("DELETE", "/session/" + self.session)
        finally:
            self.http.close()


DEEP = """
const roots = [document];
for (let n = 0; n < roots.length; n++) {
  for (const element of roots[n].querySelectorAll('*')) {
    if (element.shadowRoot) roots.push(element.shadowRoot);
    if (MATCH) return element;
  }
}
return null;
"""
SLIDER = DEEP.replace("MATCH", "element.getAttribute('role') === 'slider'")
EDITOR = DEEP.replace("MATCH", "element.classList.contains('cm-content')")
RESULT = DEEP.replace(
    "MATCH", "element.textContent.trim() === arguments[0] && element.getClientRects().length > 0"
)


def probe(urls, token, endpoint):
    if len(urls) != 2:
        raise ValueError("Two independent synthetic backends are required")
    for url in urls:
        loopback_url(url)
    driver = Safari(endpoint)
    try:
        capabilities = driver.open()
        windows = []
        for index, url in enumerate(urls):
            if index:
                handle = driver.call("/window/new", {"type": "tab"})["handle"]
                driver.call("/window", {"handle": handle})
            else:
                handle = driver.command("GET", "/session/" + driver.session + "/window")
            windows.append(handle)
            driver.call("/url", {"url": url})
            password = driver.until("return document.querySelector('input[type=password]')")
            key = password["element-6066-11e4-a52e-4f735466cecf"]
            driver.call("/element/" + key + "/value", {"text": token})
            submit = driver.until("return document.querySelector('button[type=submit]')")
            key = submit["element-6066-11e4-a52e-4f735466cecf"]
            driver.call("/element/" + key + "/click", {})
            driver.until(SLIDER, timeout=120)
            driver.until(RESULT, "Result: 4")
            assert driver.execute(EDITOR) is None
        for index, presses, result in [(0, 1, "Result: 9"), (1, 2, "Result: 16")]:
            driver.call("/window", {"handle": windows[index]})
            element = driver.until(SLIDER)
            key = element["element-6066-11e4-a52e-4f735466cecf"]
            driver.execute("arguments[0].focus(); return true", element)
            driver.call("/element/" + key + "/value", {"text": "\ue014" * presses})
            driver.until(RESULT, result)
            peer = 1 - index
            driver.call("/window", {"handle": windows[peer]})
            driver.until(RESULT, "Result: 4" if index == 0 else "Result: 9")
        return {
            "client": client_identity("safari", capabilities["browserVersion"]),
            "authenticated_run_mode": True,
            "actual_widget_recomputation": True,
            "separate_viewer_backends": True,
            "independent_widget_state": True,
            "no_editor_rendered": True,
            "websocket_frames_received": None,
            "websocket_evidence": "widget round trips; frame counts unavailable",
        }
    finally:
        driver.close()
