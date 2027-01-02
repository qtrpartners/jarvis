"""Real HTTPS Hub, PAM browser sign-in and CLI notebook handoff; owned fixture only."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import platform
import signal
import subprocess
import sys
from contextlib import suppress
from pathlib import Path

import httpx
import pytest

pytestmark = [
    pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True),
    pytest.mark.skipif(
        os.environ.get("JARVIS_TEST_WORKSPACE_NATIVE") != "1",
        reason="requires owned root Linux Hub/browser fixture",
    ),
]


def test_managed_notebooks_reuse_owned_workspace_and_browser_auth(workspace, tmp_path, monkeypatch):
    assert platform.system() == "Linux" and os.geteuid() == 0
    import pwd

    import certifi
    from docker.errors import NotFound
    from jupyterhub.utils import subdomain_hook_idna
    from playwright.sync_api import sync_playwright
    from typer.testing import CliRunner

    import docker
    from ctl.main import app
    from jobs.common.private_files import secure_file
    from jobs.common.workspaces.broker import Broker
    from jobs.common.workspaces.store import Registry
    from tests.test_workspaces.test_linux import mint_token, port, safe_diagnostics, wait_for

    f, users = workspace, workspace["workspace_users"]
    ports = set()
    while len(ports) < 4:
        candidate = port()
        if all(abs(candidate - other) > 1 for other in ports):
            ports.add(candidate)
    inner, api, front, front_api = sorted(ports)
    origin = f"https://hub.rex006.test:{front}"
    config = f["config"].model_copy(
        update={"port": inner, "api_port": api, "public_url": origin, "subdomain_host": origin}
    )
    config.root.mkdir(mode=0o700)
    config_file = tmp_path / "hub-config.json"
    config_file.write_text(config.model_dump_json())
    config_file.chmod(0o600)
    key, certificate = tmp_path / "fixture.key", tmp_path / "fixture.crt"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=hub.rex006.test",
            "-addext",
            "subjectAltName=DNS:hub.rex006.test,DNS:*.hub.rex006.test",
            "-keyout",
            str(key),
            "-out",
            str(certificate),
        ],
        check=True,
        capture_output=True,
    )
    key.chmod(0o600)
    ca_bundle = tmp_path / "fixture-ca.pem"
    ca_bundle.write_bytes(Path(certifi.where()).read_bytes() + b"\n" + certificate.read_bytes())
    # Preserve real HTTPX certificate/hostname verification for every CLI request.
    monkeypatch.setattr(certifi, "where", lambda: str(ca_bundle))
    public_key = subprocess.check_output(
        ["openssl", "x509", "-in", str(certificate), "-pubkey", "-noout"]
    )
    der = subprocess.run(
        ["openssl", "pkey", "-pubin", "-outform", "DER"],
        input=public_key,
        capture_output=True,
        check=True,
    ).stdout
    pin = base64.b64encode(hashlib.sha256(der).digest()).decode()
    domains = ["hub.rex006.test", "rex006.test"] + [
        subdomain_hook_idna(u.username, "hub.rex006.test", kind="user") for u in users.values()
    ]
    hosts, accounts, processes = Path("/etc/hosts"), [], []
    original_hosts = hosts.read_bytes()
    env = (
        dict(os.environ)
        | f["controller_env"]
        | {
            "NO_PROXY": ",".join(domains),
            "no_proxy": ",".join(domains),
            "CONFIGPROXY_AUTH_TOKEN": os.urandom(32).hex(),
        }
    )
    client = docker.from_env()
    controller = Broker(config, env)
    log = tmp_path / "private-hub.log"
    monkeypatch.setenv("JARVIS_HOME", str(tmp_path / "cli"))
    runner = CliRunner()
    evidence = {"schema_version": 1, "qualified": False, "provider_acceptance": False}

    def cli(*args):
        result = runner.invoke(app, list(args))
        value = json.loads(result.output)
        assert result.exit_code == 0, value
        return value

    try:
        for actor, user in users.items():
            with pytest.raises(KeyError):
                pwd.getpwnam(user.username)
            subprocess.run(
                ["useradd", "--no-create-home", "--shell", "/usr/sbin/nologin", user.username],
                check=True,
                capture_output=True,
            )
            accounts.append(user.username)
            subprocess.run(
                ["chpasswd"],
                input=user.username + ":fixture-" + actor + "-only\n",
                text=True,
                check=True,
                capture_output=True,
            )
        hosts.write_bytes(original_hosts + ("\n127.0.0.1 " + " ".join(domains) + "\n").encode())
        for command in (
            [
                sys.executable,
                "-m",
                "tests.test_workspaces.checkpoint_hub",
                "--config",
                str(config_file),
            ],
            [
                "configurable-http-proxy",
                "--ip",
                "127.0.0.1",
                "--port",
                str(front),
                "--api-ip",
                "127.0.0.1",
                "--api-port",
                str(front_api),
                "--default-target",
                f"http://127.0.0.1:{inner}",
                "--ssl-key",
                str(key),
                "--ssl-cert",
                str(certificate),
            ],
        ):
            with log.open("ab") as output:
                processes.append(
                    subprocess.Popen(
                        command,
                        env=env,
                        stdout=output,
                        stderr=subprocess.STDOUT,
                        start_new_session=True,
                    )
                )
        with httpx.Client(trust_env=False, timeout=5) as public:

            def ready():
                assert all(p.poll() is None for p in processes), "fixture process stopped"
                return public.get(origin + "/hub/login").status_code == 200

            wait_for(ready)
        bundle = tmp_path / "targets.json"
        bundle.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "targets": [
                        {
                            "project": config.project,
                            "environment": "dev",
                            "kind": "remote",
                            "provider": f["workspace_policy"].profile.cloud,
                            "profile": f["workspace_policy"].profile.profile,
                            "image": f["workspace_policy"].image,
                            "origin": origin,
                            "hub": config.hub,
                        }
                    ],
                }
            )
        )
        cli("setup", "--bundle", str(bundle), "--json")
        with sync_playwright() as playwright:
            # Trust only this fixture's exact key, never globally ignore TLS errors.
            browser = playwright.chromium.launch(
                headless=True, args=["--no-sandbox", "--ignore-certificate-errors-spki-list=" + pin]
            )
            contexts, pages, tokens = {}, {}, {}
            try:
                for actor, user in users.items():
                    contexts[actor] = browser.new_context()
                    page = pages[actor] = contexts[actor].new_page()
                    page.goto(origin + "/hub/login?next=%2Fhub%2Fhome")
                    page.locator('input[name="username"]').fill(user.username)
                    page.locator('input[name="password"]').fill("fixture-" + actor + "-only")
                    page.locator('input[type="submit"],button[type="submit"]').first.click()
                    page.wait_for_url("**/hub/home", timeout=30000)
                    tokens[actor] = mint_token(
                        "sqlite:///" + str(config.root / "hub.sqlite"), user.username
                    )
                token_file = tmp_path / "private-token"
                token_file.write_text(tokens["alice"])
                secure_file(token_file)
                cli("login", "--token-file", str(token_file), "--json")
                first_session = None
                for name, selector in (("jupyter", ".jp-LabShell"), ("marimo", "marimo-version")):
                    opened = cli("start", "--open", name, "--json")
                    result = opened["result"]
                    assert result["actor"] == users["alice"].username
                    assert result["state"] == "client_ready" and not result["browser_opened"]
                    assert all(t not in json.dumps(opened) for t in tokens.values())
                    assert "?" not in result["url"]
                    with Registry(config, env) as registry:
                        sessions = [
                            s
                            for s in registry.sessions()
                            if s["username"] == users["alice"].username
                        ]
                    assert len(sessions) == 1
                    if first_session is None:
                        first_session = sessions[0]["id"]
                        assert result["reused"] is False
                    else:
                        assert sessions[0]["id"] == first_session and result["reused"]
                    pages["alice"].goto(result["url"], wait_until="domcontentloaded")
                    pages["alice"].wait_for_selector(selector, state="attached", timeout=90000)
                    assert "/user/" + users["alice"].username + "/" in pages["alice"].url
                    assert all(t not in pages["alice"].url for t in tokens.values())
                    denied = pages["bob"].goto(result["url"], wait_until="domcontentloaded")
                    assert denied is not None
                    assert denied.status in {401, 403, 404}, denied.status
                    # A fresh browser still follows ordinary Hub sign-in, without a CLI token.
                    with browser.new_context() as fresh:
                        login_page = fresh.new_page()
                        login_page.goto(result["url"])
                        login_page.wait_for_selector('input[name="username"]', timeout=30000)
                evidence.update(
                    qualified=True,
                    https_cli_verified=True,
                    browser_key_pinned=True,
                    normal_pam_oauth_sign_in=True,
                    clients=["jupyter", "marimo"],
                    same_owned_session_reused=True,
                    peer_handoff_denied=True,
                    credential_free_urls=True,
                    fresh_browser_requires_login=True,
                )
            finally:
                browser.close()
    finally:
        if not evidence["qualified"] and log.exists():
            print(safe_diagnostics(log.read_text()))
        for process in reversed(processes):
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=5)
        errors = []
        try:
            for user in users.values():
                owned = {
                    "label": [
                        "jarvis.workspace.hub=" + config.hub,
                        "jarvis.workspace.user=" + user.username,
                    ]
                }
                for container in client.containers.list(all=True, filters=owned):
                    container.remove(force=True)
                try:
                    with suppress(NotFound):
                        controller.networks.remove(user)
                    if controller.homes.path(user).parent.exists():
                        controller.homes.destroy_fixture(user, f["workspace_policy"].home_bytes)
                except Exception:
                    errors.append("owned_storage_or_network_cleanup")
        finally:
            hosts.write_bytes(original_hosts)
            for name in accounts:
                if subprocess.run(["userdel", name], capture_output=True).returncode:
                    errors.append("owned_account_cleanup")
        evidence["cleanup_errors"] = errors
        directory = Path(os.environ["JARVIS_REX006_EVIDENCE_DIRECTORY"])
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        (directory / "notebook-opening.json").write_text(json.dumps(evidence, indent=2) + "\n")
        assert not errors
