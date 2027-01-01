"""Managed client opening, authority snapshots and credential-free handoff."""

from __future__ import annotations

import time
from types import SimpleNamespace

import httpx
import pytest
from typer.testing import CliRunner

from ctl import workspace
from ctl.main import app
from ctl.startup import context, notebook
from ctl.startup.local import Local
from tests.test_host.test_startup import (
    authenticated,
    authorized,
    configured,
    invoke,
    target,
)
from tests.test_host.test_startup import (
    settings_home as settings_home,
)

JUPYTER = b'<html><script id="jupyter-config-data">{}</script></html>'
PROCESS_SLEEP = time.sleep
MARIMO = (
    b'<html><marimo-version data-version="qualified"></marimo-version><div id="root"></div></html>'
)


class Hub:
    def __init__(self, selected):
        self.target = selected
        self.requests = []
        self.ready = True
        self.policy = "c" * 64
        self.page_status = []
        self.redirect = None
        self.page_body = None
        self.server_url = None
        self.after_page = None
        self.starts = 0
        self.metadata_status = 200

    def handle(self, request):
        self.requests.append(request)
        token = request.headers.get("Authorization")
        actor = {
            "token private-token-canary": "alice",
            "token replacement-private-canary": "bob",
        }.get(token)
        if actor is None:
            return httpx.Response(401)
        if request.url.path == "/hub/api/workspaces":
            value = authorized(self.target, ready=self.ready)
            value["username"] = actor
            value["context"]["policy_fingerprint"] = self.policy
            value["server"]["url"] = (
                self.server_url or f"https://{actor}.hub.example.invalid/user/{actor}/"
            )
            return httpx.Response(self.metadata_status, json=value)
        if request.method == "POST" and request.url.path == f"/hub/api/users/{actor}/server":
            self.ready = True
            self.starts += 1
            return httpx.Response(201, json={"state": "starting"})
        assert request.method == "GET", "client opening must not create terminals or stop work"
        assert request.url.host == actor + ".hub.example.invalid"
        assert request.url.path in {
            f"/user/{actor}/lab",
            f"/user/{actor}/lab/",
            f"/user/{actor}/marimo/",
            f"/user/{actor}/marimo",
        }
        if self.redirect is not None:
            location = self.redirect
            self.redirect = None
            return httpx.Response(302, headers={"location": location})
        status = self.page_status.pop(0) if self.page_status else 200
        body = self.page_body
        if body is None:
            body = MARIMO if request.url.path.rstrip("/").endswith("marimo") else JUPYTER
        if self.after_page:
            self.after_page()
        return httpx.Response(status, content=body, headers={"content-type": "text/html"})

    @property
    def pages(self):
        return [r for r in self.requests if not r.url.path.startswith("/hub/api/")]


@pytest.fixture
def hub(settings_home, monkeypatch):
    selected = target()
    authenticated(settings_home, selected)
    service = Hub(selected)
    transport = httpx.MockTransport(service.handle)
    original_client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda **kwargs: original_client(transport=transport, **kwargs)
    )

    def request(method, url, **kwargs):
        return transport.handle_request(
            httpx.Request(method, url, headers=kwargs.get("headers"), json=kwargs.get("json"))
        )

    monkeypatch.setattr(workspace.httpx, "request", request)
    monkeypatch.setattr(notebook, "open_browser", lambda url: True)
    monkeypatch.setattr(
        notebook, "time", SimpleNamespace(monotonic=time.monotonic, sleep=lambda delay: None)
    )
    return service


@pytest.mark.parametrize("client,suffix", [("jupyter", "lab"), ("marimo", "marimo/")])
def test_headless_open_reuses_workspace_without_tty_or_browser(hub, monkeypatch, client, suffix):
    monkeypatch.setattr(
        notebook, "open_browser", lambda url: pytest.fail("headless browser launch")
    )
    monkeypatch.setattr(Local, "run", lambda *a, **kw: pytest.fail("managed opening used Docker"))
    result, value = invoke("start", "--open", client, "--json")
    assert result.exit_code == 0, value
    assert value["operation"] == "open" and value["result"]["client"] == client
    assert value["result"]["state"] == "client_ready" and value["result"]["reused"]
    assert value["result"]["browser_opened"] is False
    assert value["result"]["url"] == "https://hub.example.invalid/hub/user/alice/" + suffix
    assert hub.starts == 0 and hub.pages
    assert "private-token-canary" not in result.output
    assert all(request.url.query == b"" for request in hub.pages)


def test_first_client_start_then_other_client_reuses_same_workspace(hub):
    hub.ready = False
    first, value = invoke("start", "--open", "jupyter", "--json")
    assert first.exit_code == 0 and not value["result"]["reused"]
    second, next_value = invoke("start", "--open", "marimo", "--json")
    assert second.exit_code == 0 and next_value["result"]["reused"]
    assert next_value["result"]["workspace"] == value["result"]["workspace"]
    assert hub.starts == 1


def test_browser_open_receives_only_protected_credential_free_handoff(hub, monkeypatch):
    opened = []
    monkeypatch.setattr(notebook, "open_browser", lambda url: opened.append(url) or True)
    result = CliRunner().invoke(app, ["start", "--open", "marimo"])
    assert result.exit_code == 0, result.exception
    assert opened == ["https://hub.example.invalid/hub/user/alice/marimo/"]
    assert "client_opened" in result.output and "alpha | dev" in result.output
    assert "private-token-canary" not in result.output


def test_no_browser_returns_url_in_human_output(hub, monkeypatch):
    monkeypatch.setattr(
        notebook, "open_browser", lambda url: pytest.fail("no-browser launched GUI")
    )
    result = CliRunner().invoke(app, ["start", "--open", "jupyter", "--no-browser"])
    assert (
        result.exit_code == 0 and "https://hub.example.invalid/hub/user/alice/lab" in result.output
    )
    assert "client_ready" in result.output


def test_browser_failure_is_nonzero_and_retains_ready_url(hub, monkeypatch):
    monkeypatch.setattr(notebook, "open_browser", lambda url: False)
    result = CliRunner().invoke(app, ["start", "--open", "jupyter"])
    assert result.exit_code == 1 and "browser_unavailable" in result.output
    assert "https://hub.example.invalid/hub/user/alice/lab" in result.output
    assert hub.ready and hub.starts == 0


@pytest.mark.parametrize("flag", ["--dry-run", "--doctor"])
def test_read_only_modes_do_not_start_lazy_client_or_browser(hub, monkeypatch, flag):
    hub.ready = False
    monkeypatch.setattr(
        notebook, "open_browser", lambda url: pytest.fail("read-only browser launch")
    )
    result, value = invoke("start", "--open", "marimo", flag, "--json")
    assert result.exit_code == 0, value
    assert value["result"]["client_readiness_checked"] is False
    assert not hub.pages and hub.starts == 0


@pytest.mark.parametrize("flag", [[], ["--dry-run"], ["--doctor"]])
def test_production_client_request_fails_before_any_api_or_runtime_mutation(
    settings_home, monkeypatch, flag
):
    configured(settings_home, target("prod"))
    monkeypatch.setattr(
        workspace.httpx, "request", lambda *a, **kw: pytest.fail("production client API access")
    )
    result, value = invoke("start", "prod", "--open", "jupyter", *flag, "--json")
    assert result.exit_code == 1 and value["error"]["code"] == "production_read_only"
    assert not (settings_home / "intents").exists()


def test_unsupported_local_client_never_creates_or_switches_targets(settings_home, monkeypatch):
    configured(settings_home, target(local=True), target())
    monkeypatch.setattr(Local, "ensure", lambda *a: pytest.fail("local client created workspace"))
    monkeypatch.setattr(
        workspace.httpx, "request", lambda *a, **kw: pytest.fail("local client silently fell back")
    )
    result, value = invoke("start", "--open", "marimo", "--json")
    assert result.exit_code == 1 and value["error"]["code"] == "client_target_unsupported"
    assert "--remote" in value["error"]["repair"]


@pytest.mark.parametrize(
    "redirect",
    [
        "https://attacker.invalid/user/alice/lab",
        "https://bob.hub.example.invalid/user/alice/lab",
        "/user/bob/lab",
        "/hub/login?token=private-canary",
        "/user/alice/lab?token=private-canary",
        "/user/alice/lab#private-canary",
        "http://alice.hub.example.invalid/user/alice/lab",
        "https://user:private-canary@alice.hub.example.invalid/user/alice/lab",
    ],
)
def test_unsafe_redirect_is_not_followed_or_printed(hub, redirect):
    hub.redirect = redirect
    result, value = invoke("start", "--open", "jupyter", "--json")
    assert result.exit_code == 1 and value["error"]["code"] == "unsafe_client_redirect"
    assert len(hub.pages) == 1 and "private-canary" not in result.output


@pytest.mark.parametrize("client,suffix", [("jupyter", "lab/"), ("marimo", "marimo")])
def test_same_client_canonical_redirect_is_followed_with_current_authority(hub, client, suffix):
    hub.redirect = "/user/alice/" + suffix
    result, value = invoke("start", "--open", client, "--json")
    assert result.exit_code == 0 and value["result"]["state"] == "client_ready"
    assert len(hub.pages) == 2 and hub.starts == 0


@pytest.mark.parametrize("status", [401, 403])
def test_client_authority_denial_never_opens_browser(hub, monkeypatch, status):
    hub.page_status = [status]
    monkeypatch.setattr(notebook, "open_browser", lambda url: pytest.fail("denied browser"))
    result, value = invoke("start", "--open", "marimo", "--json")
    assert result.exit_code == 1 and value["error"]["code"] == "client_permission_denied"
    assert len(hub.pages) == 1 and hub.starts == 0


@pytest.mark.parametrize(
    "body",
    [
        b"<html><title>Hub login</title></html>",
        b"private-app-canary",
        b"x" * (notebook.MAX_BYTES + 1),
    ],
    ids=["login-page", "wrong-client", "oversized-page"],
)
def test_wrong_or_oversized_app_is_not_readiness(hub, body, request):
    # Pytest exports this ID to every child process; payloads must not become IDs.
    assert len(request.node.nodeid) < 8192
    hub.page_body = body
    result, value = invoke("start", "--open", "jupyter", "--json")
    assert result.exit_code == 1 and value["error"]["code"] == "invalid_client_response"
    assert "private-app-canary" not in result.output


def test_transient_client_readiness_does_not_resubmit_workspace(hub):
    assert time.sleep is PROCESS_SLEEP, "retry fixture changed the native process clock"
    hub.page_status = [503, 502, 200]
    result, value = invoke("start", "--open", "marimo", "--json")
    assert result.exit_code == 0 and value["result"]["reused"]
    assert len(hub.pages) == 3 and hub.starts == 0


def test_bounded_not_ready_failure_preserves_workspace(hub):
    hub.page_status = [503] * 20
    result, value = invoke("start", "--open", "marimo", "--json")
    assert result.exit_code == 1 and value["error"]["code"] == "client_not_ready"
    assert len(hub.pages) == 12 and hub.ready and hub.starts == 0


def test_policy_change_during_readiness_prevents_browser(hub, monkeypatch):
    hub.after_page = lambda: setattr(hub, "policy", "d" * 64)
    monkeypatch.setattr(
        notebook, "open_browser", lambda url: pytest.fail("stale-authority browser opening")
    )
    result, value = invoke("start", "--open", "jupyter", "--json")
    assert result.exit_code == 1 and value["error"]["code"] == "policy_changed"


def test_credential_rotation_during_probe_uses_one_identity_snapshot(hub, settings_home):
    path = settings_home / "credentials" / hub.target.credential_key
    hub.after_page = lambda: context.atomic_write(path, b"replacement-private-canary")
    result, value = invoke("start", "--open", "jupyter", "--json")
    assert result.exit_code == 0 and value["result"]["actor"] == "alice"
    assert all(
        request.headers["Authorization"] == "token private-token-canary" for request in hub.requests
    )
    assert "replacement-private-canary" not in result.output


def test_login_change_before_probe_never_sends_new_identity_to_prior_user(
    hub, settings_home, monkeypatch
):
    original = notebook.Notebook.prepare

    def replaced(instance):
        context.atomic_write(
            settings_home / "credentials" / hub.target.credential_key, b"replacement-private-canary"
        )
        return original(instance)

    monkeypatch.setattr(notebook.Notebook, "prepare", replaced)
    result, value = invoke("start", "--open", "jupyter", "--json")
    assert result.exit_code == 1 and value["error"]["code"] == "policy_changed"
    assert not hub.pages


def test_client_options_require_explicit_valid_client(settings_home):
    result, value = invoke("start", "--no-browser", "--json")
    assert result.exit_code == 2 and value["error"]["code"] == "client_required"
    result = CliRunner().invoke(app, ["start", "--open", "unsupported"])
    assert result.exit_code == 2
