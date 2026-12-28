"""Bounded form/navigation observations; never retain URLs, bodies or credentials."""

import asyncio
import re
import time
from collections import Counter
from urllib.parse import urlsplit


def route_kind(value):
    url = urlsplit(value)
    if url.scheme == "about":
        return "browser_page"
    path = url.path
    if path == "/hub/api/oauth2/authorize":
        return "oauth"
    if path == "/hub/home":
        return "home"
    if path == "/hub/login":
        return "login"
    if path.startswith("/hub/dashboards/"):
        return "dashboard_form"
    if path.endswith("/dashboard/"):
        return "dashboard"
    return "other"


def network_failure_code(value):
    # Preserve only the engine's symbolic code, never arbitrary exception text.
    return (
        value
        if re.fullmatch(r"(?:NS_[A-Z0-9_]{1,80}|net::ERR_[A-Z0-9_]{1,80})", value or "")
        else "other"
    )


class NavigationProbe:
    def __init__(self, evidence):
        self.evidence = evidence
        self.started = time.monotonic()
        evidence.update(counts={}, events=[])

    def note(self, kind, route=None, status=None, method=None, failure=None):
        key = ":".join(str(v) for v in (kind, route, status, method, failure) if v is not None)
        counts = self.evidence["counts"]
        counts[key] = counts.get(key, 0) + 1
        events = self.evidence["events"]
        if len(events) < 32:
            event = {"kind": kind, "seconds": round(time.monotonic() - self.started, 3)}
            for name, value in [
                ("route", route),
                ("status", status),
                ("method", method),
                ("failure", failure),
            ]:
                if value is not None:
                    event[name] = value
            events.append(event)

    async def install(self, page):
        def document(request):
            return request.is_navigation_request() and request.frame == page.main_frame

        def requested(request):
            if document(request):
                method = request.method if request.method in {"GET", "POST"} else "other"
                self.note("request", route_kind(request.url), method=method)

        def responded(response):
            if document(response.request):
                self.note("response", route_kind(response.url), status=response.status)

        def failed(request):
            if document(request):
                self.note(
                    "request_failed",
                    route_kind(request.url),
                    failure=network_failure_code(request.failure),
                )

        def navigated(frame):
            if frame == page.main_frame:
                self.note("committed", route_kind(frame.url))

        def console(message):
            permitted = {
                "jarvis-dashboard:trusted-click": "trusted_click",
                "jarvis-dashboard:untrusted-click": "untrusted_click",
                "jarvis-dashboard:trusted-submit": "trusted_submit",
                "jarvis-dashboard:untrusted-submit": "untrusted_submit",
                "jarvis-dashboard:csp-form-action": "csp_form_action",
                "jarvis-dashboard:csp-other": "csp_other",
            }
            if kind := permitted.get(message.text):
                self.note(kind, "dashboard_form")

        page.on("request", requested)
        page.on("response", responded)
        page.on("requestfailed", failed)
        page.on("framenavigated", navigated)
        page.on("console", console)
        await page.add_init_script("""(() => {
          const active = () => location.pathname.startsWith('/hub/dashboards/');
          document.addEventListener('click', event => {
            const button = event.target instanceof Element ? event.target.closest('button') : null;
            if (active() && button && button.type === 'submit' &&
                button.textContent.trim() === 'Open dashboard') {
              console.debug(event.isTrusted ? 'jarvis-dashboard:trusted-click' :
                                             'jarvis-dashboard:untrusted-click');
            }
          }, true);
          document.addEventListener('submit', event => {
            if (active()) console.debug(event.isTrusted ? 'jarvis-dashboard:trusted-submit' :
                                                         'jarvis-dashboard:untrusted-submit');
          }, true);
          document.addEventListener('securitypolicyviolation', event => {
            console.debug(event.violatedDirective === 'form-action' ?
              'jarvis-dashboard:csp-form-action' : 'jarvis-dashboard:csp-other');
          });
        })();""")

    async def snapshot(self, page):
        try:
            async with asyncio.timeout(2):
                self.evidence["final_route"] = route_kind(page.url)
                self.evidence["document_ready_state"] = await page.evaluate("document.readyState")
                self.evidence["open_button_count"] = await page.get_by_role(
                    "button", name="Open dashboard", exact=True
                ).count()
        except Exception as error:
            self.evidence["snapshot_error"] = type(error).__name__


def hub_post_counts(text):
    return dict(
        Counter(re.findall(r"dash_nav:(prepare|post)_(enter|exit) status=([0-9]{3})", text))
    )


def serialized_hub_post_counts(text):
    return {":".join(key): value for key, value in hub_post_counts(text).items()}


def serialized_hub_redirect_counts(text):
    entries = re.findall(
        r"dash_redirect:route=(dashboard|oauth|other) scheme=(http|https|other) same_port=([01])",
        text,
    )
    return {":".join(key): value for key, value in Counter(entries).items()}
