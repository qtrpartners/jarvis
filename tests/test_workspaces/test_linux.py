"""Actual Linux/PAM/Hub/containers/quotas/kernels; only task-owned synthetic users."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import pwd
import re
import signal
import socket
import subprocess
import sys
import time
import uuid
from contextlib import suppress
from pathlib import Path

import httpx
import pytest

pytestmark = [
    pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True),
    pytest.mark.skipif(
        os.environ.get("JARVIS_TEST_WORKSPACE_NATIVE") != "1",
        reason="requires owned root Linux fixture",
    ),
]


def wait_for(fn, timeout=120):
    end = time.monotonic() + timeout
    last = None
    while time.monotonic() < end:
        try:
            result = fn()
            if result:
                return result
        except (httpx.HTTPError, ConnectionError):
            pass
        time.sleep(0.5)
    raise AssertionError("native workspace operation did not complete within its budget") from last


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def safe_diagnostics(text):
    selected = []
    for line in text.splitlines():
        if any(
            term in line
            for term in (
                "ERROR",
                "Error",
                "Exception",
                "WARNING",
                "Traceback",
                'File "',
                "CRITICAL",
            )
        ):
            line = re.sub(r"(?i)(token|password|code|state)=\S+", r"\1=[redacted]", line)
            line = re.sub(r"[a-zA-Z0-9_-]{32,}", "[identifier]", line)
            selected.append(line[:500])
    return "\n".join(selected[-50:])


def mint_token(database, username):
    from jupyterhub import orm

    db = orm.new_session_factory(url=database)()
    try:
        user = orm.User.find(db, username)
        assert user is not None
        return orm.APIToken.new(
            user=user, scopes=["self"], note="synthetic native qualification", expires_in=1800
        )
    finally:
        db.close()


def execute(server, token, code):
    import websocket

    with httpx.Client(
        trust_env=False, timeout=30, headers={"Authorization": "token " + token}
    ) as client:
        response = client.post(server.rstrip("/") + "/api/kernels", json={"name": "python3"})
        assert response.status_code == 201, response.status_code
        kernel = response.json()["id"]
    identifier = uuid.uuid4().hex
    address = (
        server.replace("http://", "ws://").rstrip("/")
        + "/api/kernels/"
        + kernel
        + "/channels?session_id="
        + identifier
    )
    connection = websocket.create_connection(
        address, timeout=45, header=["Authorization: token " + token], origin=server.rstrip("/")
    )
    message = {
        "header": {
            "msg_id": identifier,
            "username": "fixture",
            "session": identifier,
            "msg_type": "execute_request",
            "version": "5.3",
            "date": "2026-12-27T00:00:00Z",
        },
        "parent_header": {},
        "metadata": {},
        "channel": "shell",
        "content": {
            "code": code,
            "silent": False,
            "store_history": True,
            "user_expressions": {},
            "allow_stdin": False,
            "stop_on_error": True,
        },
        "buffers": [],
    }
    output = []
    replied = idle = False
    try:
        connection.send(json.dumps(message))
        while True:
            value = json.loads(connection.recv())
            if value.get("parent_header", {}).get("msg_id") != identifier:
                continue
            if value["header"]["msg_type"] == "stream":
                output.append(value["content"]["text"])
            if value["header"]["msg_type"] == "error":
                raise AssertionError(
                    "native kernel code failed: " + value["content"].get("ename", "error")
                )
            if value["header"]["msg_type"] == "execute_reply":
                assert value["content"]["status"] == "ok"
                replied = True
            if value["header"]["msg_type"] == "status":
                idle = value["content"].get("execution_state") == "idle"
            if replied and idle:
                break
    finally:
        connection.close()
    return "".join(output)


def test_two_real_users_private_kernels_native_quotas_revocation_and_home_recovery(
    workspace, tmp_path
):
    assert platform.system() == "Linux" and os.geteuid() == 0
    from jupyterhub.utils import subdomain_hook_idna
    from playwright.sync_api import sync_playwright

    import docker
    from jobs.common.workspaces.broker import Broker
    from jobs.common.workspaces.store import Registry

    f = workspace
    users = f["workspace_users"]
    config = f["config"].model_copy(update={"port": port(), "api_port": port()})
    config = config.model_copy(
        update={
            "public_url": f"http://hub.rex006.test:{config.port}",
            "subdomain_host": f"http://rex006.test:{config.port}",
        }
    )
    root = config.root
    root.mkdir(mode=0o700)
    config_file = tmp_path / "hub-config.json"
    config_file.write_text(config.model_dump_json())
    config_file.chmod(0o600)
    client = docker.from_env()
    accounts = []
    process = None
    contexts = []
    domains = ["hub.rex006.test", "rex006.test"] + [
        subdomain_hook_idna(u.username, "rex006.test", kind="user") for u in users.values()
    ]
    hosts = Path("/etc/hosts")
    original_hosts = hosts.read_bytes()
    env = (
        dict(os.environ)
        | f["controller_env"]
        | {"NO_PROXY": ",".join(domains), "no_proxy": ",".join(domains)}
    )
    evidence = {
        "schema_version": 1,
        "scope": "synthetic native Linux; no provider IAM/deployment claim",
        "users": {},
        "negative_checks": {},
    }
    log = tmp_path / "hub.log"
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
        with log.open("wb") as output:
            process = subprocess.Popen(
                [sys.executable, "-m", "jobs.common.workspaces.hub", "--config", str(config_file)],
                env=env,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        with httpx.Client(trust_env=False, timeout=5, follow_redirects=False) as public:

            def ready():
                if process.poll() is not None:
                    raise AssertionError("Hub failed startup; inspect task-private diagnostic log")
                return public.get(config.public_url + "/hub/login").status_code == 200

            wait_for(ready)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True, args=["--no-sandbox"])
            tokens = {}
            servers = {}
            for actor, user in users.items():
                context = browser.new_context()
                contexts.append(context)
                page = context.new_page()
                page.goto(config.public_url + "/hub/login?next=%2Fhub%2Fhome")
                page.locator('input[name="username"]').fill(user.username)
                page.locator('input[name="password"]').fill("fixture-" + actor + "-only")
                page.locator('input[type="submit"],button[type="submit"]').first.click()
                page.wait_for_url("**/hub/home", timeout=30000)
                tokens[actor] = mint_token("sqlite:///" + str(root / "hub.sqlite"), user.username)
                with httpx.Client(
                    trust_env=False, timeout=10, headers={"Authorization": "token " + tokens[actor]}
                ) as api:
                    response = api.post(
                        config.public_url + "/hub/api/users/" + user.username + "/server", json={}
                    )
                    assert response.status_code in {201, 202}, response.status_code

                    def server_ready(username=user.username):
                        model = api.get(config.public_url + "/hub/api/users/" + username).json()
                        value = model.get("servers", {}).get("", {})
                        return value if value.get("ready") else None

                    servers[actor] = wait_for(server_ready)["full_url"]
                page.goto(servers[actor] + "lab", wait_until="domcontentloaded")
                page.wait_for_selector(".jp-LabShell", timeout=60000)
                evidence["users"][actor] = {
                    "hub_login": True,
                    "jupyter_browser": True,
                    "uid": user.uid,
                }
            # Kernel identity and database access remain individual; the watchdog is protected.
            for actor, user in users.items():
                code = """import os,json,pathlib,signal
from jobs.common.analysis import client
from datetime import date,datetime,timezone
p=pathlib.Path('/home/workspace/private.txt');p.write_text('private synthetic source')
pathlib.Path('/home/workspace/study.py').write_text('answer = sum(x*x for x in range(5))\\n')
table,evidence=client().read_partition('ohlcv_hourly',date(2026,12,20),snapshot='bars1',
    as_of=datetime(2026,12,20,23,59,tzinfo=timezone.utc))
assert os.getuid()==EXPECTED_UID
assert 'REX006_CONTROLLER' not in os.environ
assert not pathlib.Path('/var/run/docker.sock').exists()
try:os.kill(1,signal.SIGSTOP)
except PermissionError:protected=True
else:raise AssertionError('user could signal watchdog')
try:os.setuid(OTHER_UID)
except PermissionError:pass
else:raise AssertionError('user could assume peer UID')
assert pathlib.Path('/sys/fs/cgroup/pids.max').read_text().strip()=='128'
assert pathlib.Path('/sys/fs/cgroup/memory.max').read_text().strip()==str(2*1024**3)
print('REX006_RESULT '+json.dumps({'uid':os.getuid(),'rows':table.num_rows,
    'source_verified':evidence['contract_validation']['verified'],
    'watchdog_protected':protected}))
""".replace("EXPECTED_UID", str(user.uid)).replace(
                    "OTHER_UID", str(users["bob" if actor == "alice" else "alice"].uid)
                )
                result = execute(servers[actor], tokens[actor], code)
                payload = json.loads(result.split("REX006_RESULT ", 1)[1].splitlines()[0])
                assert payload["rows"] == 3 and payload["source_verified"]
                evidence["users"][actor].update(payload)
            # A copied route or a token scoped to Bob cannot read Alice's server.
            forbidden = contexts[1].request.get(servers["alice"] + "api/contents/private.txt")
            assert forbidden.status in {401, 403, 404}, forbidden.status
            with httpx.Client(
                trust_env=False, timeout=15, headers={"Authorization": "token " + tokens["bob"]}
            ) as api:
                assert api.get(servers["alice"] + "api/contents/private.txt").status_code in {
                    401,
                    403,
                    404,
                }
                denied = api.post(
                    config.public_url + "/hub/api/workspaces",
                    json={"action": "revoke", "target": users["alice"].username},
                )
                assert denied.status_code == 403
                spoof = api.post(
                    config.public_url + "/hub/api/users/" + users["alice"].username + "/server",
                    json={},
                )
                assert spoof.status_code == 403
            evidence["negative_checks"]["peer_route_token_and_revoke_denied"] = True
            with Registry(config, env) as registry:
                sessions = {s["username"]: s for s in registry.sessions()}
            peer = client.containers.get(sessions[users["bob"].username]["container_id"])
            peer.reload()
            peer_ip = next(iter(peer.attrs["NetworkSettings"]["Networks"].values()))["IPAddress"]
            network_code = """import socket,json
for host,port in [('PEER',8888),('169.254.169.254',80)]:
 s=socket.socket();s.settimeout(1)
 try:s.connect((host,port))
 except OSError:pass
 else:raise AssertionError('unapproved network path reachable')
 finally:s.close()
print('REX006_NETWORK_DENIED')
""".replace("PEER", peer_ip)
            assert "REX006_NETWORK_DENIED" in execute(
                servers["alice"], tokens["alice"], network_code
            )
            evidence["negative_checks"]["peer_network_and_metadata_denied"] = True
            # Native home and scratch limits, with Bob's server remaining available.
            quota_code = """import pathlib,errno
for folder,maximum in [('/home/workspace',80),('/scratch',3)]:
 p=pathlib.Path(folder)/'quota-probe';blocked=False
 try:
  with p.open('wb') as out:
   for _ in range(maximum):out.write(b'x'*1048576);out.flush()
 except OSError as e:
  assert e.errno==errno.ENOSPC;blocked=True
 finally:
  if p.exists():p.unlink()
 assert blocked
print('REX006_QUOTAS_ENFORCED')
"""
            assert "REX006_QUOTAS_ENFORCED" in execute(
                servers["alice"], tokens["alice"], quota_code
            )
            assert "BOB_ALIVE" in execute(servers["bob"], tokens["bob"], "print('BOB_ALIVE')")
            evidence["negative_checks"]["home_and_scratch_enospc"] = True
            # Marimo is reachable only behind the same user's authenticated Hub server.
            page = contexts[0].new_page()
            page.goto(servers["alice"] + "marimo/", wait_until="domcontentloaded")
            page.wait_for_selector("marimo-header, #root, marimo-app", timeout=60000)
            assert contexts[1].request.get(servers["alice"] + "marimo/").status in {401, 403, 404}
            evidence["users"]["alice"]["marimo_authenticated_browser"] = True
            api = httpx.Client(
                trust_env=False, timeout=45, headers={"Authorization": "token " + tokens["alice"]}
            )
            try:
                checkpoint = api.post(
                    config.public_url + "/hub/api/workspaces", json={"action": "checkpoint"}
                )
                assert checkpoint.status_code == 200, checkpoint.status_code
                checkpoint_id = checkpoint.json()["checkpoint_id"]
                stopped = api.post(
                    config.public_url + "/hub/api/workspaces", json={"action": "stop"}
                )
                assert stopped.status_code == 200, stopped.status_code
                controller = Broker(config, env)
                controller.homes.destroy_fixture(users["alice"], f["workspace_policy"].home_bytes)
                recovered = api.post(
                    config.public_url + "/hub/api/workspaces", json={"action": "recover"}
                )
                assert recovered.status_code == 200, recovered.status_code
                assert (
                    recovered.json()["files"]["study.py"]
                    == hashlib.sha256(b"answer = sum(x*x for x in range(5))\n").hexdigest()
                )
                response = api.post(
                    config.public_url + "/hub/api/users/" + users["alice"].username + "/server",
                    json={},
                )
                assert response.status_code in {201, 202}

                def recovered_ready():
                    value = (
                        api.get(config.public_url + "/hub/api/users/" + users["alice"].username)
                        .json()
                        .get("servers", {})
                        .get("", {})
                    )
                    return value if value.get("ready") else None

                servers["alice"] = wait_for(recovered_ready)["full_url"]
                assert "RECOVERED_30" in execute(
                    servers["alice"],
                    tokens["alice"],
                    "exec(open('/home/workspace/study.py').read());"
                    "assert answer==30;print('RECOVERED_30')",
                )
                evidence["recovery"] = {
                    "checkpoint_id": checkpoint_id,
                    "source_hashes": recovered.json()["files"],
                    "actual_kernel_result": 30,
                    "bob_continued": True,
                }
                revoked = api.post(
                    config.public_url + "/hub/api/workspaces",
                    json={"action": "revoke", "target": users["bob"].username},
                )
                assert revoked.status_code == 200, revoked.status_code
                assert api.get(
                    servers["bob"] + "api/kernels",
                    headers={"Authorization": "token " + tokens["bob"]},
                ).status_code in {401, 403, 404, 503}
                with httpx.Client(
                    trust_env=False, timeout=10, headers={"Authorization": "token " + tokens["bob"]}
                ) as revoked_api:
                    assert revoked_api.get(
                        config.public_url + "/hub/api/workspaces"
                    ).status_code in {401, 403}
                assert "ALICE_ALIVE" in execute(
                    servers["alice"], tokens["alice"], "print('ALICE_ALIVE')"
                )
                evidence["negative_checks"]["revocation_stops_peer_and_invalidates_tokens"] = True
            finally:
                api.close()
            browser.close()
        directory = Path(os.environ["JARVIS_REX006_EVIDENCE_DIRECTORY"])
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        (directory / "qualification.json").write_text(json.dumps(evidence, indent=2) + "\n")
    finally:
        if not evidence.get("negative_checks", {}).get(
            "revocation_stops_peer_and_invalidates_tokens"
        ):
            if log.exists():
                print(safe_diagnostics(log.read_text()))
            for container in client.containers.list(
                all=True, filters={"label": "jarvis.workspace.hub=" + config.hub}
            ):
                with suppress(Exception):
                    print(safe_diagnostics(container.logs(tail=100).decode(errors="replace")))
        if process is not None:
            with __import__("contextlib").suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        from jobs.common.workspaces.broker import Broker

        try:
            controller = Broker(config, env)
            for container in client.containers.list(
                all=True, filters={"label": "jarvis.workspace.hub=" + config.hub}
            ):
                container.remove(force=True)
            for user in users.values():
                with suppress(Exception):
                    controller.networks.remove(user)
                with suppress(Exception):
                    controller.homes.destroy_fixture(user, f["workspace_policy"].home_bytes)
        finally:
            hosts.write_bytes(original_hosts)
            for name in accounts:
                subprocess.run(["userdel", name], capture_output=True, check=False)
        # Diagnostics stay private. The CI bundle contains controlled aggregates and hashes only.
