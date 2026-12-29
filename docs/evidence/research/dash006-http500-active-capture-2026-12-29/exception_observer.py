"""Diagnostic-only exception metadata; call and rethrow the original handler."""

import json
import re
import traceback
from functools import wraps
from pathlib import Path


def observed(original, destination):
    @wraps(original)
    async def call(handler, *args, **kwargs):
        try:
            return await original(handler, *args, **kwargs)
        except Exception as error:
            frames = []
            for frame in traceback.extract_tb(error.__traceback__)[-16:]:
                name = Path(frame.filename).name
                if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*\.py", name) and re.fullmatch(
                    r"[A-Za-z_][A-Za-z0-9_]*", frame.name
                ):
                    role = "library"
                    if "/overlay/dashboard/" in frame.filename:
                        role = "candidate_dashboard"
                    elif "/overlay/workspaces/" in frame.filename:
                        role = "candidate_workspace"
                    elif "/jupyterhub/" in frame.filename:
                        role = "jupyterhub"
                    frames.append(
                        {
                            "file": name,
                            "line": frame.lineno,
                            "function": frame.name,
                            "role": role,
                        }
                    )
            kind = type(error).__name__
            record = {
                "type": kind
                if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", kind)
                else "other",
                "frames": frames,
                "pending_stop_runtime_error": isinstance(error, RuntimeError)
                and str(error).endswith(" pending stop"),
                "pending_spawn_runtime_error": isinstance(error, RuntimeError)
                and str(error).endswith(" pending spawn"),
            }
            if hasattr(error, "status_code") and type(error.status_code) is int:
                record["http_status"] = error.status_code
            try:
                existing = (
                    json.loads(destination.read_text()) if destination.exists() else []
                )
                if len(existing) < 8:
                    existing.append(record)
                    temporary = destination.with_suffix(".tmp")
                    temporary.write_text(json.dumps(existing) + "\n")
                    temporary.replace(destination)
            except (OSError, ValueError, TypeError):
                pass
            raise

    return call


CANARY_PATH = "/hub/dash006-capture-canary"


class CaptureCanaryError(RuntimeError):
    pass


def canary_handler():
    from tornado.web import HTTPError, RequestHandler

    class DiagnosticCaptureCanary(RequestHandler):
        used = False

        def get(self):
            if type(self).used:
                raise HTTPError(503)
            type(self).used = True
            raise CaptureCanaryError("synthetic capture check")

        def write_error(self, status_code, **kwargs):
            self.finish("Diagnostic capture check")

    return DiagnosticCaptureCanary


def install_required(manifest, destination, workspace_hub=None):
    if (
        manifest.get("exception_observer") is not True
        or manifest.get("diagnostic_canary") is not True
    ):
        raise RuntimeError("RequiredExceptionObserverDisabled")
    if workspace_hub is None:
        from jobs.common.workspaces.hub import WorkspaceHub

        workspace_hub = WorkspaceHub
    ready = install(destination)
    original = workspace_hub.init_handlers
    handler = canary_handler()

    @wraps(original)
    def init_handlers(hub):
        original(hub)
        hub.handlers.insert(0, (CANARY_PATH + "$", handler))

    workspace_hub.init_handlers = init_handlers
    ready["canary_route_registered"] = True
    destination.with_name("exception-observer-ready.json").write_text(
        json.dumps(ready) + "\n"
    )


def install(destination):
    import hashlib
    import os
    import time

    from jupyterhub.handlers.base import BaseHandler
    from tornado.web import RequestHandler

    original = RequestHandler.send_error
    if BaseHandler.send_error is not original:
        raise RuntimeError("HubErrorDispatcherOverridden")
    started = time.monotonic()

    @wraps(original)
    def send_error(handler, status_code=500, **kwargs):
        if status_code == 500:
            info = kwargs.get("exc_info")
            error = info[1] if info else None
            frames = []
            if info and info[2]:
                for frame in traceback.extract_tb(info[2])[-16:]:
                    name = Path(frame.filename).name
                    if re.fullmatch(
                        r"[A-Za-z_][A-Za-z0-9_]*\.py", name
                    ) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", frame.name):
                        role = "library"
                        if "/overlay/dashboard/" in frame.filename:
                            role = "candidate_dashboard"
                        elif "/overlay/workspaces/" in frame.filename:
                            role = "candidate_workspace"
                        elif "/jupyterhub/" in frame.filename:
                            role = "jupyterhub"
                        frames.append(
                            {
                                "file": name,
                                "line": frame.lineno,
                                "function": frame.name,
                                "role": role,
                            }
                        )
            kind = type(error).__name__ if error is not None else "NoExceptionMetadata"
            cls = type(handler).__name__
            method = handler.request.method
            path = handler.request.path
            route = (
                "canary"
                if path == CANARY_PATH
                else "managed"
                if path == "/hub/dashboards/demo"
                else "oauth"
                if path == "/hub/api/oauth2/authorize"
                else "viewer"
                if "/dashboard" in path and path.startswith("/user/")
                else "hub"
                if path.startswith("/hub/")
                else "other"
            )
            record = {
                "type": kind
                if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", kind)
                else "other",
                "frames": frames,
                "http_status": 500,
                "method": method
                if method
                in {"GET", "POST", "HEAD", "PUT", "DELETE", "PATCH", "OPTIONS"}
                else "other",
                "handler": cls
                if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", cls)
                else "other",
                "route": route,
                "canary": isinstance(error, CaptureCanaryError),
                "seconds_since_install": round(time.monotonic() - started, 6),
            }
            try:
                existing = (
                    json.loads(destination.read_text()) if destination.exists() else []
                )
                if len(existing) < 8:
                    existing.append(record)
                    temporary = destination.with_suffix(".tmp")
                    temporary.write_text(json.dumps(existing) + "\n")
                    temporary.replace(destination)
            except (OSError, ValueError, TypeError):
                pass
        return original(handler, status_code, **kwargs)

    RequestHandler.send_error = send_error
    ready = {
        "installed": True,
        "hook": "tornado.send_error",
        "pid": os.getpid(),
        "observer_source_sha256": hashlib.sha256(
            Path(__file__).read_bytes()
        ).hexdigest(),
        "hub_dispatch_inherited": BaseHandler.send_error is send_error,
        "status": 500,
        "maximum_records": 8,
        "canary_route_registered": False,
        "messages_paths_urls_headers_locals_excluded": True,
    }
    destination.with_name("exception-observer-ready.json").write_text(
        json.dumps(ready) + "\n"
    )
    return ready
