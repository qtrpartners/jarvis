"""Observe initial viewers only; always leave full qualification false."""

import asyncio
import contextlib
import hashlib
import time
from pathlib import Path
from urllib.parse import urlsplit

import browser_probe as probe


class CapturedInitialHTTP500(RuntimeError):
    pass


class InitialViewersComplete(RuntimeError):
    pass


class Capture:
    def __init__(self, config, report):
        self.report = report
        self.started = time.monotonic()
        self.hosts = {
            urlsplit(config["base_url"]).hostname: "hub",
            **{
                urlsplit(origin).hostname: actor
                for actor, origin in config["origins"].items()
            },
        }
        self.failure = asyncio.Event()
        self.events = []
        report["initial_navigation_events"] = self.events

    def response(self, reply, actor):
        request = reply.request
        method = request.method
        record = {
            "seconds": round(time.monotonic() - self.started, 6),
            "actor": actor,
            "status": int(reply.status),
            "method": method
            if method in {"GET", "POST", "HEAD", "PUT", "DELETE", "PATCH", "OPTIONS"}
            else "other",
            "route": probe.route_kind(reply.url),
            "origin": self.hosts.get(urlsplit(reply.url).hostname, "other"),
            "navigation": bool(request.is_navigation_request()),
            "phase": self.report.get("stage", "unknown"),
        }
        if len(self.events) < 128:
            self.events.append(record)
        if reply.status == 500 and not self.failure.is_set():
            self.report["first_HTTP500"] = record
            self.failure.set()


async def diagnose(args, config, report, *, original=None):
    original = probe.qualify if original is None else original
    login, viewer = probe.login, probe.viewer
    capture = Capture(config, report)
    report.update(
        diagnostic_adapter_sha256=hashlib.sha256(
            Path(__file__).read_bytes()
        ).hexdigest(),
        diagnostic_only=True,
        qualified_client_slice=False,
        full_DASH006_complete=False,
        owner_acceptance=False,
        diagnostic_completed=False,
    )
    report["scope"] = "initial-viewer HTTP500 diagnosis only; no qualification"
    report["initial_viewer_seconds"] = []
    completed = []

    async def observed_login(browser, conf, actor, contexts):
        page = await login(browser, conf, actor, contexts)
        page.on("response", lambda reply: capture.response(reply, actor))
        return page

    async def observed_viewer(page, origin, mean, record=None):
        elapsed = await viewer(page, origin, mean, record=record)
        actor = next((a for a, u in config["origins"].items() if u == origin), "other")
        completed.append(actor)
        report["initial_viewer_seconds"].append({"actor": actor, "seconds": elapsed})
        if completed == ["alice", "bob"]:
            raise InitialViewersComplete("InitialViewersComplete")
        return elapsed

    probe.login, probe.viewer = observed_login, observed_viewer
    work = asyncio.create_task(original(args, config, report))
    failure = asyncio.create_task(capture.failure.wait())
    try:
        _done, _ = await asyncio.wait(
            {work, failure}, return_when=asyncio.FIRST_COMPLETED
        )
        if capture.failure.is_set():
            if not work.done():
                work.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await work
            report.update(diagnostic_completed=True, diagnostic_terminal="http500")
            raise CapturedInitialHTTP500("CapturedInitialHTTP500")
        try:
            await work
        except InitialViewersComplete:
            report.update(
                diagnostic_completed=True,
                diagnostic_terminal="initial_viewers_complete_no_500",
            )
            raise
        raise RuntimeError("DiagnosticEscapedInitialViewers")
    finally:
        for task in [work, failure]:
            if not task.done():
                task.cancel()
        await asyncio.gather(work, failure, return_exceptions=True)
        probe.login, probe.viewer = login, viewer
        report["qualified_client_slice"] = False
        report["full_DASH006_complete"] = False
        report["owner_acceptance"] = False


def main():
    original = probe.qualify

    async def wrapper(args, config, report):
        return await diagnose(args, config, report, original=original)

    probe.qualify = wrapper
    try:
        return probe.main()
    finally:
        probe.qualify = original


if __name__ == "__main__":
    raise SystemExit(main())
