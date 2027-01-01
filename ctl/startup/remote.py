"""Startup through the existing authenticated, admitted per-user Hub lifecycle."""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from urllib.parse import quote, urlparse

import httpx

from ctl import workspace
from ctl.startup.context import StartupError, Target, atomic_write, home, read_json
from jobs.common.workspaces.models import WorkspaceError


class Remote:
    def __init__(self, target: Target, *, token_file: Path | None = None):
        self.target = target
        self.token_file = token_file or home() / "credentials" / target.credential_key
        self.intent = home() / "intents" / (target.credential_key + ".json")

    def request(self, method: str, path: str, body: dict | None = None):
        try:
            return workspace.request(
                method,
                path,
                body,
                timeout=15,
                origin=self.target.origin,
                token_file=str(self.token_file),
            )
        except workspace.WorkspaceRequestError as error:
            code = error.code
            repair = "Run ctl login for this project/environment, then retry."
            if code in {"endpoint_unavailable", "request_denied"}:
                repair = "Run ctl start --doctor; check the selected Hub endpoint and access."
            elif code in {"workspace_busy", "capacity_unavailable"}:
                repair = "Run ctl start --doctor; retry after workspace capacity is available."
            raise StartupError(
                code, "The selected workspace request could not complete.", repair
            ) from None
        except (WorkspaceError, OSError, ValueError):
            raise StartupError(
                "login_required",
                "A valid private login is required for this target.",
                "Run ctl login for the selected project/environment.",
            ) from None

    def status(self):
        value = self.request("GET", "workspaces?startup=1")
        return self.checked_status(value)

    def checked_status(self, value: dict):
        """Validate a current response, including callers holding one credential snapshot."""
        try:
            context = value["context"]
            expected = {
                "schema_version": 1,
                "project": self.target.project,
                "environment": self.target.environment,
                "hub": self.target.hub,
                "provider": self.target.provider,
                "profile": self.target.profile,
                "image": self.target.image,
            }
            if not isinstance(context, dict) or any(
                context.get(k) != v for k, v in expected.items()
            ):
                raise ValueError
            actor = value["username"]
            if not isinstance(actor, str) or not re.fullmatch(
                r"[A-Za-z_][A-Za-z0-9_]{0,62}", actor
            ):
                raise ValueError
            fingerprint = context["policy_fingerprint"]
            if not isinstance(fingerprint, str) or not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
                raise ValueError
            server = value["server"]
            if type(server["ready"]) is not bool or type(server["pending"]) is not bool:
                raise ValueError
            if not isinstance(value["sessions"], list) or len(value["sessions"]) > 1:
                raise ValueError
            return value
        except (ValueError, KeyError, TypeError):
            raise StartupError(
                "context_mismatch",
                "The Hub context differs from the selected target.",
                "Confirm the project/environment and update the reviewed target bundle or Hub.",
            ) from None

    def summary(self, value: dict, *, reused: bool = True):
        return {
            "actor": value["username"],
            "workspace": str(self.target.hub) + "/" + value["username"],
            "state": "inspection" if self.target.environment == "prod" else "ready",
            "reused": reused,
            "policy_fingerprint": value["context"]["policy_fingerprint"],
            "server_ready": value["server"]["ready"],
        }

    def ensure(self):
        value = self.status()
        if self.target.environment == "prod":
            return self.summary(value)
        initial = (value["username"], value["context"]["policy_fingerprint"])
        ready = value["server"]["ready"]
        active = ready or value["server"]["pending"] or bool(value["sessions"])
        reused = bool(active)
        if self.intent.exists():
            try:
                prior = read_json(self.intent, private=True)
                if prior != {"target": self.target.fingerprint, "actor": initial[0]}:
                    raise ValueError
            except (OSError, ValueError):
                raise StartupError(
                    "intent_mismatch",
                    "A pending startup belongs to another target identity.",
                    "Restore the prior target and use ctl stop to reconcile it.",
                ) from None
            if not active:
                raise StartupError(
                    "submission_unresolved",
                    "A previous startup request remains unresolved.",
                    "Run ctl stop to reconcile the selected owned workspace, then retry.",
                )
        if not active:
            atomic_write(
                self.intent,
                json.dumps({"target": self.target.fingerprint, "actor": initial[0]}).encode(),
            )
            try:
                self.request("POST", "users/" + quote(initial[0], safe="") + "/server", {})
            except StartupError:
                # Do not blindly resubmit after a lost response. Inspect the same account.
                value = self.status()
                if not (
                    value["server"]["ready"] or value["server"]["pending"] or value["sessions"]
                ):
                    raise StartupError(
                        "submission_unresolved",
                        "Workspace startup has an unresolved response.",
                        "Use ctl start --doctor, or ctl stop to reconcile this request.",
                    ) from None
            value = self.status()
        end = time.monotonic() + 120
        while not value["server"]["ready"]:
            if time.monotonic() >= end:
                raise StartupError(
                    "startup_pending",
                    "The workspace is still starting.",
                    "Retry ctl start to reconcile the existing request without resubmission.",
                )
            time.sleep(0.5)
            value = self.status()
            if (value["username"], value["context"]["policy_fingerprint"]) != initial:
                raise StartupError(
                    "policy_changed",
                    "Workspace authority changed during startup.",
                    "Run ctl start --doctor and obtain the current reviewed target.",
                )
        if (value["username"], value["context"]["policy_fingerprint"]) != initial:
            raise StartupError(
                "policy_changed",
                "Workspace authority changed during startup.",
                "Run ctl start --doctor before reconnecting.",
            )
        self.intent.unlink(missing_ok=True)
        return self.summary(value, reused=reused)

    def stop(self):
        if self.target.environment == "prod":
            raise StartupError(
                "production_read_only",
                "Production startup provides inspection only.",
                "Use the existing approved production run/operations controls.",
            )
        value = self.status()
        self.request("POST", "workspaces", {"action": "stop"})
        self.intent.unlink(missing_ok=True)
        return self.summary(value) | {
            "state": "stopped",
            "saved_files": "retained by workspace policy",
        }

    def terminal_endpoint(self, value: dict) -> str:
        if self.target.environment == "prod":
            raise StartupError(
                "production_read_only",
                "Production terminals are disabled.",
                "Use jarvis prod for authorized inspection.",
            )
        try:
            origin = urlparse(self.target.origin or "")
            url = value["server"]["url"]
            if isinstance(url, str) and url.startswith("/") and not url.startswith("//"):
                url = (self.target.origin or "") + url
            endpoint = urlparse(url)
            actor = value["username"]
            if re.fullmatch(r"[A-Za-z][A-Za-z0-9]{0,62}", actor):
                label = actor.lower()
            else:
                # Match the Hub's configured subdomain_hook_idna for its strict
                # ASCII WorkspaceUser names; no JupyterHub runtime on the host.
                stub = "".join(
                    c for c in actor.lower() if c in "abcdefghijklmnopqrstuvwxyz0123456789"
                )[:8]
                label = "u-" + (stub or "x") + "--" + hashlib.sha256(actor.encode()).hexdigest()[:7]
            allowed_hosts = {origin.hostname, label + "." + str(origin.hostname)}
            if (
                endpoint.scheme != origin.scheme
                or endpoint.port != origin.port
                or not endpoint.hostname
                or not origin.hostname
                or endpoint.hostname not in allowed_hosts
                or endpoint.username
                or endpoint.password
                or endpoint.query
                or endpoint.fragment
                or endpoint.path != "/user/" + quote(value["username"], safe="") + "/"
            ):
                raise ValueError
            return url.rstrip("/")
        except (ValueError, TypeError, KeyError):
            raise StartupError(
                "unsafe_terminal_endpoint",
                "The Hub returned an invalid terminal endpoint.",
                "Ask the workspace operator to check the per-user routing configuration.",
            ) from None

    def attach(self) -> int:
        from ctl.startup.terminal import attach

        value = self.status()  # Reauthorize just before using the terminal capability.
        endpoint = self.terminal_endpoint(value)
        _, token = workspace.credentials(self.target.origin, str(self.token_file))
        try:
            response = httpx.post(
                endpoint + "/api/terminals",
                json={},
                headers={"Authorization": "token " + token},
                follow_redirects=False,
                trust_env=False,
                timeout=15,
            )
            if response.status_code not in {200, 201}:
                raise ValueError
            name = response.json()["name"]
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name):
                raise ValueError
            address = endpoint.replace("https://", "wss://", 1).replace("http://", "ws://", 1)
            return attach(address + "/terminals/websocket/" + name, token)
        except (httpx.HTTPError, ValueError, KeyError):
            raise StartupError(
                "terminal_unavailable",
                "The authorized terminal connection is unavailable.",
                "Retry ctl start; the managed workspace remains under its lifetime policy.",
            ) from None
