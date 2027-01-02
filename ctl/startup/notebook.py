"""Bounded managed notebook readiness and credential-free browser handoff."""

from __future__ import annotations

import json
import time
import webbrowser
from typing import Literal
from urllib.parse import quote, urljoin, urlparse

import httpx

from ctl import workspace
from ctl.startup.context import StartupError
from ctl.startup.remote import Remote
from jobs.common.workspaces.models import WorkspaceError

Client = Literal["jupyter", "marimo"]
ROUTES: dict[Client, str] = {"jupyter": "/lab", "marimo": "/marimo/"}
MAX_BYTES = 1048576
READY_SECONDS = 60
REQUEST_SECONDS = 5


class Pending(Exception):
    """The authorized client is not ready yet; retain its workspace."""


def endpoint(remote: Remote, value: dict) -> str:
    try:
        return remote.terminal_endpoint(value)
    except StartupError as error:
        if error.code == "production_read_only":
            raise
        raise StartupError(
            "unsafe_client_endpoint",
            "The Hub returned an invalid owned-client endpoint.",
            "Check the selected Hub's user routing; no client was opened.",
        ) from None


def handoff(remote: Remote, value: dict, client: Client) -> str:
    endpoint(remote, value)  # Validate the owned server independently of the browser route.
    return (
        str(remote.target.origin)
        + "/hub/user/"
        + quote(value["username"], safe="")
        + ROUTES[client]
    )


class Notebook:
    def __init__(self, remote: Remote, client: Client, expected: dict):
        self.remote, self.client, self.expected = remote, client, expected
        if remote.target.environment == "prod":
            raise StartupError(
                "production_read_only",
                "Production notebook editors are disabled.",
                "Use jarvis prod for authorized inspection.",
            )

    def current(self, connection: httpx.Client, deadline: float) -> dict:
        origin = str(self.remote.target.origin)
        code, _, body = self.read(connection, origin + "/hub/api/workspaces?startup=1", deadline)
        if code != 200:
            name = {
                401: "login_expired",
                403: "permission_denied",
                429: "capacity_unavailable",
            }.get(code, "endpoint_unavailable")
            raise StartupError(
                name,
                "Current workspace authority could not be verified.",
                "Run ctl login for this target, then ctl start --doctor.",
            )
        try:
            value = self.remote.checked_status(json.loads(body))
        except (ValueError, TypeError):
            raise StartupError(
                "context_mismatch",
                "The Hub returned invalid startup metadata.",
                "Run ctl start --doctor for the selected target.",
            ) from None
        if (
            value["username"] != self.expected["actor"]
            or value["context"]["policy_fingerprint"] != self.expected["policy_fingerprint"]
        ):
            raise StartupError(
                "policy_changed",
                "Workspace identity or authority changed before opening.",
                "Retry startup with the current approved project login and target.",
            )
        if not value["server"]["ready"]:
            raise Pending
        endpoint(self.remote, value)
        return value

    def read(self, connection: httpx.Client, url: str, deadline: float):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise Pending
        try:
            with connection.stream(
                "GET",
                url,
                timeout=min(REQUEST_SECONDS, remaining),
                extensions={"trace": workspace.private_trace},
            ) as response:
                headers = dict(response.headers)
                if response.status_code != 200:
                    return response.status_code, headers, b""
                body = bytearray()
                for chunk in response.iter_bytes():
                    if time.monotonic() >= deadline:
                        raise Pending
                    if len(body) + len(chunk) > MAX_BYTES:
                        raise StartupError(
                            "invalid_client_response",
                            "The client response exceeds its bound.",
                            "Ask the operator to check the qualified client route/image.",
                        )
                    body.extend(chunk)
                return response.status_code, headers, bytes(body)
        except httpx.HTTPError:
            raise Pending from None

    def probe(self, connection: httpx.Client, base: str, deadline: float):
        url = base + ROUTES[self.client]
        path = urlparse(url).path.rstrip("/")
        approved_paths = {path, path + "/"}
        for _ in range(3):
            code, headers, body = self.read(connection, url, deadline)
            if code in {301, 302, 303, 307, 308}:
                redirected = urljoin(url, headers.get("location", ""))
                source, destination = urlparse(base), urlparse(redirected)
                if (
                    destination.scheme != source.scheme
                    or destination.netloc != source.netloc
                    or destination.username
                    or destination.password
                    or destination.query
                    or destination.fragment
                    or destination.path not in approved_paths
                    or redirected == url
                ):
                    raise StartupError(
                        "unsafe_client_redirect",
                        "The client redirected outside its approved route.",
                        "Check Hub login, authorization and routing; no browser was opened.",
                    )
                url = redirected
                continue
            if code in {401, 403}:
                raise StartupError(
                    "client_permission_denied",
                    "The current login cannot access this client.",
                    "Renew the approved workspace login and check client access with the operator.",
                )
            if code in {408, 425, 429, 502, 503, 504}:
                raise Pending
            if code != 200:
                raise StartupError(
                    "client_unavailable",
                    "The selected notebook client route is unavailable.",
                    "Check that the reviewed workspace image and Hub support this client.",
                )
            markers = (
                (b"jupyter-config-data",)
                if self.client == "jupyter"
                else (b"<marimo-version", b'id="root"')
            )
            if "text/html" not in headers.get("content-type", "").lower() or not all(
                marker in body for marker in markers
            ):
                raise StartupError(
                    "invalid_client_response",
                    "The response is not the selected notebook client.",
                    "Check Hub authentication/routing and the qualified runtime image.",
                )
            return
        raise StartupError(
            "unsafe_client_redirect",
            "The client exceeded its redirect bound.",
            "Ask the operator to check the configured client route.",
        )

    def prepare(self) -> dict:
        try:
            origin, token = workspace.credentials(
                self.remote.target.origin, str(self.remote.token_file)
            )
        except (WorkspaceError, OSError, ValueError):
            raise StartupError(
                "login_required",
                "A valid private login is required to open a client.",
                "Run ctl login for the selected project/environment.",
            ) from None
        deadline = time.monotonic() + READY_SECONDS
        # Keep one bearer snapshot across authority checks and app probes. Never
        # mix an old actor/endpoint with a newly rotated credential file.
        with httpx.Client(
            headers={"Authorization": "token " + token},
            follow_redirects=False,
            trust_env=False,
            timeout=REQUEST_SECONDS,
        ) as connection:
            for _ in range(12):
                try:
                    value = self.current(connection, deadline)
                    base = endpoint(self.remote, value)
                    self.probe(connection, base, deadline)
                    current = self.current(connection, deadline)
                    if endpoint(self.remote, current) != base:
                        raise StartupError(
                            "policy_changed",
                            "The owned workspace endpoint changed while opening.",
                            "Retry startup for the current authorized workspace.",
                        )
                    return {
                        **self.expected,
                        "state": "client_ready",
                        "client": self.client,
                        "url": handoff(self.remote, current, self.client),
                        "browser_opened": False,
                    }
                except Pending:
                    if time.monotonic() >= deadline:
                        break
                    time.sleep(min(1, max(0, deadline - time.monotonic())))
        raise StartupError(
            "client_not_ready",
            "The selected notebook client did not become ready in time.",
            "Retry the same --open command; the owned workspace and saved files are retained.",
        )


def open_browser(url: str) -> bool:
    try:
        return bool(webbrowser.open(url, new=2, autoraise=True))
    except (webbrowser.Error, OSError):
        return False
