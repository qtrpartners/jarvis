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


def install_required(manifest, destination):
    """Fail closed if the diagnostic capture was shipped but not enabled."""
    if manifest.get("exception_observer") is not True:
        raise RuntimeError("RequiredExceptionObserverDisabled")
    install(destination)


def install(destination):
    """Observe actual Tornado 500s from GET, POST, OAuth and fallback handlers."""
    from tornado.web import RequestHandler

    original = RequestHandler.write_error

    @wraps(original)
    def write_error(handler, status_code, **kwargs):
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
            name = type(error).__name__ if error is not None else "NoExceptionMetadata"
            method = handler.request.method
            record = {
                "type": name
                if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name)
                else "other",
                "frames": frames,
                "http_status": 500,
                "method": method
                if method
                in {"GET", "POST", "HEAD", "PUT", "DELETE", "PATCH", "OPTIONS"}
                else "other",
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

    RequestHandler.write_error = write_error
    ready = destination.with_name("exception-observer-ready.json")
    ready.write_text(
        json.dumps(
            {
                "installed": True,
                "hook": "tornado.write_error",
                "status": 500,
                "maximum_records": 8,
                "messages_paths_urls_headers_locals_excluded": True,
            }
        )
        + "\n"
    )
