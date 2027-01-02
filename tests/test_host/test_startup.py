"""Installed startup context, lifecycle and failure boundaries on native hosts."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from ctl import workspace
from ctl.main import app
from ctl.startup import context
from ctl.startup.context import Settings, StartupError, Target
from ctl.startup.local import Local
from ctl.startup.remote import Remote
from jobs.common.private_files import secure_file
from jobs.common.profiles import POLICY, digest

IMAGE = "registry.example.invalid/jarvis@sha256:" + "a" * 64


def identity():
    inventory = {"numpy": "fixture", "polars": "fixture", "pyarrow": "fixture"}
    return {
        "profile": "core",
        "cloud": "gcp",
        "architecture": "amd64",
        "policy_hash": digest(POLICY),
        "lock_hash": "b" * 64,
        "inventory": inventory,
        "inventory_hash": digest(inventory),
    }


def target(
    environment="dev", *, local=False, project="alpha", origin="https://hub.example.invalid"
):
    return Target.model_validate(
        {
            "project": project,
            "environment": environment,
            "kind": "local" if local else "remote",
            "provider": "gcp",
            "profile": "core",
            "image": IMAGE,
            **({"identity": identity()} if local else {"origin": origin, "hub": "research"}),
        }
    )


@pytest.fixture
def settings_home(tmp_path, monkeypatch):
    path = tmp_path / "Private user étude"
    monkeypatch.setenv("JARVIS_HOME", str(path))
    monkeypatch.chdir(tmp_path)
    return path


def configured(settings_home, *targets, default="alpha"):
    settings = Settings(owner=uuid.uuid4().hex, targets=targets, default_project=default)
    context.atomic_write(settings_home / "settings.json", settings.model_dump_json().encode())
    return settings


def invoke(*arguments):
    result = CliRunner().invoke(app, list(arguments))
    try:
        value = json.loads(result.output)
    except ValueError:
        pytest.fail("CLI did not produce one JSON document: " + result.output)
    assert value["schema_version"] == 1
    return result, value


class Docker:
    """Stateful external daemon fixture; never handles ACL helper subprocesses."""

    def __init__(self, monkeypatch):
        self.calls, self.containers = [], {}
        self.image_present = True
        self.actual = subprocess.run
        self.monkeypatch = monkeypatch
        monkeypatch.setattr(subprocess, "run", self.run)

    def run(self, args, **kwargs):
        if args[0] != "docker":
            return self.actual(args, **kwargs)
        args = args[1:]
        self.calls.append(args)
        status, value = 0, ""
        if args[:2] == ["context", "inspect"]:
            value = "unix:///synthetic/docker.sock"
        elif args[0] == "info":
            value = {"OSType": "linux", "Architecture": "x86_64"}
        elif args[:2] == ["image", "inspect"]:
            status = 0 if self.image_present else 1
            value = {"Id": "sha256:" + "a" * 64, "Architecture": "amd64", "RepoDigests": [IMAGE]}
        elif args[0] == "pull":
            self.image_present = True
        elif args[0] == "ps":
            return subprocess.CompletedProcess(
                args, 0, "\n".join(value["Id"] for value in self.containers.values()), ""
            )
        elif args[0] == "run":
            value = target(local=True).identity.model_dump(mode="json")
        elif args[:2] == ["container", "inspect"]:
            value = self.containers.get(args[-1])
            status = 0 if value else 1
        elif args[0] == "create":
            name = args[args.index("--name") + 1]
            if name in self.containers:
                status = 1
            else:
                labels = dict(
                    args[i + 1].split("=", 1) for i, x in enumerate(args) if x == "--label"
                )
                self.containers[name] = {
                    "Id": name + "-id",
                    "Image": "sha256:" + "a" * 64,
                    "Config": {"Image": IMAGE, "Labels": labels},
                    "State": {"Status": "created", "Running": False},
                }
        elif args[0] in {"start", "stop", "rm"}:
            name = next(
                (name for name, item in self.containers.items() if item["Id"] == args[-1]), None
            )
            assert name is not None, "lifecycle must target the inspected container ID"
            if args[0] == "rm":
                del self.containers[name]
            else:
                self.containers[name]["State"] = {
                    "Running": args[0] == "start",
                    "Status": "running" if args[0] == "start" else "exited",
                }
        elif args[0] == "exec":
            status = 42
        else:
            raise AssertionError("unexpected Docker operation")
        return subprocess.CompletedProcess(
            args, status, json.dumps(value), "private-provider-canary"
        )


@pytest.mark.parametrize(
    "environment", ["prod", "production", "stage", "staging", "testing", "dev", "development"]
)
def test_explicit_environment_never_changes_development_default(settings_home, environment):
    settings = configured(settings_home, target("dev"), target("stage"), target("prod"))
    assert (
        context.resolve(settings, environment, None).environment
        == context.ENVIRONMENTS[environment]
    )
    assert context.resolve(context.load(), "dev", None).environment == "dev"


def test_setup_rerun_is_private_preserves_defaults_and_rejects_authority_in_repo(
    settings_home, tmp_path
):
    bundle = tmp_path / "targets.json"
    bundle.write_text(
        json.dumps({"schema_version": 1, "targets": [target(local=True).model_dump(mode="json")]})
    )
    result, value = invoke("setup", "--bundle", str(bundle), "--json")
    assert result.exit_code == 0, result.exception
    original = context.load()
    invoke("setup", "--bundle", str(bundle), "--json")
    assert context.load() == original
    if os.name != "nt":
        assert (settings_home / "settings.json").stat().st_mode & 0o077 == 0
    (tmp_path / ".jarvis.json").write_text(
        '{"schema_version":1,"project":"alpha","environment":"prod"}'
    )
    result, value = invoke("start", "--dry-run", "--json")
    assert result.exit_code == 1 and value["error"]["code"] == "invalid_project"
    result, value = invoke("start", "--project", "alpha", "--dry-run", "--json")
    assert result.exit_code == 0 and value["context"]["environment"] == "dev"


def test_dry_run_ignores_ambient_production_and_does_not_create_workspace(
    settings_home, monkeypatch
):
    configured(settings_home, target(local=True))
    monkeypatch.setenv("RP_ENV", "prod")
    monkeypatch.setattr(Local, "run", lambda *a, **kw: pytest.fail("offline plan called Docker"))
    result, value = invoke("start", "--dry-run", "--json")
    assert result.exit_code == 0 and value["result"]["mutation"] is False
    assert value["context"]["environment"] == "dev"
    assert not (settings_home / "workspaces").exists()


def test_no_tty_fails_before_any_runtime_mutation(settings_home, monkeypatch):
    configured(settings_home, target(local=True))
    monkeypatch.setattr(Local, "ensure", lambda *a: pytest.fail("created before checking TTY"))
    result = CliRunner().invoke(app, ["start", "--no-input"])
    assert result.exit_code == 2 and "tty_required" in result.output


@pytest.mark.parametrize(
    "arguments,code",
    [
        (["--local", "--remote"], "conflicting_target"),
        (["stage"], "target_unavailable"),
        (["unknown"], "unknown_environment"),
        (["--profile", "ml"], "profile_mismatch"),
    ],
)
def test_invalid_selection_never_falls_back(settings_home, arguments, code):
    configured(settings_home, target(local=True))
    result, value = invoke("start", *arguments, "--json")
    assert result.exit_code != 0 and value["error"]["code"] == code


def test_local_reconnect_stop_and_missing_image_retain_files(settings_home, monkeypatch):
    configured(settings_home, target(local=True))
    daemon = Docker(monkeypatch)
    daemon.image_present = False
    result, first = invoke("start", "--json")
    assert result.exit_code == 0, first
    assert not first["result"]["reused"]
    folder = Path(first["result"]["saved_files"])
    (folder / "saved.py").write_text("# retained\n")
    result, second = invoke("start", "--json")
    assert result.exit_code == 0 and second["result"]["reused"]
    assert first["result"]["workspace"] == second["result"]["workspace"]
    assert sum(call[0] == "create" for call in daemon.calls) == 1
    create = next(call for call in daemon.calls if call[0] == "create")
    assert "--read-only" in create and "--cpus" in create and "--memory" in create
    assert "--pids-limit" in create and "--network" in create
    assert "--publish" not in create and not any("socket" in arg for arg in create)
    result, stopped = invoke("stop", "--json")
    assert result.exit_code == 0 and stopped["result"]["state"] == "stopped"
    assert (folder / "saved.py").read_text() == "# retained\n"
    result, third = invoke("start", "--json")
    assert result.exit_code == 0 and not third["result"]["reused"]
    assert folder == Path(third["result"]["saved_files"])


def test_owned_stale_target_can_be_stopped_but_other_owner_cannot(settings_home, monkeypatch):
    settings = configured(settings_home, target(local=True))
    daemon = Docker(monkeypatch)
    assert invoke("start", "--json")[0].exit_code == 0
    container = next(iter(daemon.containers.values()))
    container["Config"]["Labels"]["jarvis.start.target"] = "stale"
    assert invoke("start", "--json")[1]["error"]["code"] == "workspace_incompatible"
    assert invoke("stop", "--json")[0].exit_code == 0
    invoke("start", "--json")
    container = next(iter(daemon.containers.values()))
    container["Config"]["Labels"]["jarvis.start.owner"] = "another-owner"
    assert invoke("stop", "--json")[1]["error"]["code"] == "workspace_not_owned"
    assert Local(settings, target(local=True)).name in daemon.containers


def authorized(value: Target, *, ready=True, pending=False):
    return {
        "username": "alice",
        "sessions": [{"id": "owned"}] if ready or pending else [],
        "context": {
            "schema_version": 1,
            "hub": value.hub,
            "project": value.project,
            "environment": value.environment,
            "provider": value.provider,
            "profile": value.profile,
            "image": value.image,
            "policy_fingerprint": "c" * 64,
        },
        "server": {
            "ready": ready,
            "pending": pending,
            "url": "https://alice.hub.example.invalid/user/alice/",
        },
    }


def authenticated(settings_home, value):
    configured(settings_home, value)
    context.atomic_write(
        settings_home / "credentials" / value.credential_key, b"private-token-canary"
    )


def test_remote_reuse_needs_no_docker_and_keeps_tokens_out_of_json(settings_home, monkeypatch):
    selected = target()
    authenticated(settings_home, selected)
    calls = []

    def request(method, address, **kwargs):
        calls.append((method, address, kwargs))
        return httpx.Response(200, json=authorized(selected))

    monkeypatch.setattr(workspace.httpx, "request", request)
    monkeypatch.setattr(Local, "run", lambda *a, **kw: pytest.fail("remote target used Docker"))
    result, value = invoke("start", "--json")
    assert result.exit_code == 0 and value["result"]["reused"]
    assert all(method == "GET" for method, _, _ in calls)
    assert all(address.endswith("/hub/api/workspaces?startup=1") for _, address, _ in calls)
    assert "private-token-canary" not in result.output
    assert all(
        call[2]["follow_redirects"] is False and call[2]["trust_env"] is False for call in calls
    )


def test_remote_first_start_lost_response_reconciles_without_resubmission(
    settings_home, monkeypatch
):
    selected = target()
    authenticated(settings_home, selected)
    state = {"ready": False, "posts": 0}

    def request(method, address, **kwargs):
        if method == "POST":
            state.update(ready=True, posts=state["posts"] + 1)
            raise httpx.ReadTimeout("private-provider-canary")
        return httpx.Response(200, json=authorized(selected, ready=state["ready"]))

    monkeypatch.setattr(workspace.httpx, "request", request)
    result, value = invoke("start", "--json")
    assert result.exit_code == 0 and not value["result"]["reused"]
    assert invoke("start", "--json")[0].exit_code == 0
    assert state["posts"] == 1


def test_unresolved_remote_submission_never_blindly_repeats(settings_home, monkeypatch):
    selected = target()
    authenticated(settings_home, selected)
    calls = []

    def request(method, address, **kwargs):
        calls.append(method)
        if method == "POST":
            raise httpx.ReadTimeout("private-provider-canary")
        return httpx.Response(200, json=authorized(selected, ready=False))

    monkeypatch.setattr(workspace.httpx, "request", request)
    for _ in range(2):
        result, value = invoke("start", "--json")
        assert result.exit_code == 1 and value["error"]["code"] == "submission_unresolved"
        assert "private-provider-canary" not in result.output
    assert calls.count("POST") == 1


@pytest.mark.parametrize("environment", ["prod", "production"])
def test_production_is_authorized_inspection_only_even_with_tty(
    settings_home, monkeypatch, environment
):
    selected = target("prod")
    authenticated(settings_home, selected)
    calls = []

    def request(method, address, **kwargs):
        calls.append(method)
        assert method == "GET"
        return httpx.Response(200, json=authorized(selected))

    monkeypatch.setattr(workspace.httpx, "request", request)
    monkeypatch.setattr(Remote, "attach", lambda *a: pytest.fail("production attachment"))
    result, value = invoke("start", environment, "--json")
    assert result.exit_code == 0 and value["result"]["state"] == "inspection"
    assert invoke("stop", environment, "--json")[1]["error"]["code"] == "production_read_only"
    assert calls and set(calls) == {"GET"}


@pytest.mark.parametrize(
    "status,code",
    [
        (401, "login_expired"),
        (403, "permission_denied"),
        (409, "workspace_busy"),
        (429, "capacity_unavailable"),
        (302, "request_denied"),
    ],
)
def test_safe_http_diagnostics(settings_home, monkeypatch, status, code):
    selected = target()
    authenticated(settings_home, selected)
    monkeypatch.setattr(
        workspace.httpx,
        "request",
        lambda *a, **kw: httpx.Response(status, text="private-provider-canary"),
    )
    result, value = invoke("start", "--doctor", "--json")
    assert result.exit_code == 1 and value["error"]["code"] == code
    assert "private-provider-canary" not in result.output


@pytest.mark.parametrize("damage", ["project", "environment", "profile", "image", "hub"])
def test_wrong_remote_context_fails_before_creation(settings_home, monkeypatch, damage):
    selected = target()
    authenticated(settings_home, selected)
    value = authorized(selected, ready=False)
    value["context"][damage] = "wrong"
    monkeypatch.setattr(
        workspace.httpx, "request", lambda *a, **kw: httpx.Response(200, json=value)
    )
    assert invoke("start", "--json")[1]["error"]["code"] == "context_mismatch"
    assert not Remote(selected).intent.exists()


def test_remote_terminal_rejects_cross_user_redirect_and_credential_urls(settings_home):
    selected = target()
    remote = Remote(selected)
    value = authorized(selected)
    assert remote.terminal_endpoint(value) == "https://alice.hub.example.invalid/user/alice"
    for url in (
        "https://bob.hub.example.invalid/user/alice/",
        "https://attacker.invalid/user/alice/",
        "https://alice.hub.example.invalid/user/alice/?token=private",
        "//attacker.invalid/",
    ):
        value["server"]["url"] = url
        with pytest.raises(StartupError, match="invalid terminal endpoint"):
            remote.terminal_endpoint(value)


def test_failed_login_preserves_prior_credential(settings_home, monkeypatch, tmp_path):
    selected = target()
    authenticated(settings_home, selected)
    supplied = tmp_path / "candidate-token"
    supplied.write_text("new-private-canary")
    secure_file(supplied)
    monkeypatch.setattr(workspace.httpx, "request", lambda *a, **kw: httpx.Response(401))
    result, value = invoke("login", "--token-file", str(supplied), "--json")
    assert result.exit_code == 1 and value["error"]["code"] == "login_expired"
    assert (
        settings_home / "credentials" / selected.credential_key
    ).read_text() == "private-token-canary"
    assert not list((settings_home / "credentials").glob(".pending-*"))
    assert "new-private-canary" not in result.output


def test_origin_change_does_not_reuse_old_credential(settings_home):
    selected = target()
    authenticated(settings_home, selected)
    changed = target(origin="https://other.example.invalid")
    assert Remote(changed).token_file != Remote(selected).token_file
    with pytest.raises(StartupError) as error:
        Remote(changed).status()
    assert error.value.code == "login_required"


def test_concurrent_local_starts_converge_on_one_workspace(settings_home, monkeypatch):
    selected = target(local=True)
    settings = configured(settings_home, selected)
    daemon = Docker(monkeypatch)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(Local(settings, selected).ensure) for _ in range(2)]
        results = [future.result(timeout=30) for future in futures]
    assert len({value["workspace"] for value in results}) == 1
    assert sorted(value["reused"] for value in results) == [False, True]
    assert len(daemon.containers) == 1
    assert sum(call[0] == "create" for call in daemon.calls) == 1


def test_local_count_limit_is_shared_across_projects(settings_home, monkeypatch):
    targets = tuple(target(local=True, project="alpha" + str(i)) for i in range(5))
    settings = configured(settings_home, *targets, default="alpha0")
    daemon = Docker(monkeypatch)
    for selected in targets[:4]:
        Local(settings, selected).ensure()
    with pytest.raises(StartupError) as error:
        Local(settings, targets[4]).ensure()
    assert error.value.code == "capacity_unavailable" and len(daemon.containers) == 4


def test_interrupted_creation_reuses_the_same_container_on_retry(settings_home, monkeypatch):
    configured(settings_home, target(local=True))
    daemon = Docker(monkeypatch)
    original = daemon.run
    interrupted = False

    def run(args, **kwargs):
        nonlocal interrupted
        value = original(args, **kwargs)
        if args[:2] == ["docker", "create"] and not interrupted:
            interrupted = True
            raise KeyboardInterrupt
        return value

    monkeypatch.setattr(subprocess, "run", run)
    result, value = invoke("start", "--json")
    assert result.exit_code == 130 and value["error"]["code"] == "interrupted"
    result, value = invoke("start", "--json")
    assert result.exit_code == 0 and value["result"]["reused"]
    assert len(daemon.containers) == 1


def test_hub_compatible_escaped_username_route(settings_home):
    selected = target()
    value = authorized(selected)
    value["username"] = "r6_alice_fixture"
    import hashlib

    label = "u-r6alicef--" + hashlib.sha256(value["username"].encode()).hexdigest()[:7]
    value["server"]["url"] = "https://" + label + ".hub.example.invalid/user/r6_alice_fixture/"
    assert Remote(selected).terminal_endpoint(value).endswith("/user/r6_alice_fixture")


def test_local_lifetime_does_not_expand_after_clock_moves_back(settings_home, monkeypatch):
    selected = target(local=True)
    settings = configured(settings_home, selected)
    daemon = Docker(monkeypatch)
    Local(settings, selected).ensure()
    launch = next(call for call in daemon.calls if call[0] == "create")[-1]
    probe = (
        "import time; time.time=lambda: 0; time.sleep=lambda seconds: print(seconds); exec("
        + repr(launch)
        + ")"
    )
    result = daemon.actual(
        [sys.executable, "-c", probe], capture_output=True, text=True, check=True, timeout=10
    )
    assert float(result.stdout) == selected.ttl_seconds


def test_missing_saved_owner_is_rejected_instead_of_regenerated(settings_home):
    configured(settings_home, target(local=True))
    path = settings_home / "settings.json"
    saved = json.loads(path.read_text())
    del saved["owner"]
    path.write_text(json.dumps(saved))
    result, value = invoke("start", "--dry-run", "--json")
    assert result.exit_code == 1 and value["error"]["code"] == "invalid_settings"
    assert not (settings_home / "workspaces").exists()
