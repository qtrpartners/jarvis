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
import threading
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


def execute(server, token, code, *, keep_kernel=False):
    with httpx.Client(
        trust_env=False, timeout=30, headers={"Authorization": "token " + token}
    ) as client:
        response = client.post(server.rstrip("/") + "/api/kernels", json={"name": "python3"})
        assert response.status_code == 201, response.status_code
        kernel = response.json()["id"]
        try:
            return execute_kernel(server, token, code, kernel)
        finally:
            # Ordinary probes own and remove their kernels. The two explicit
            # lifetime probes keep theirs under the original container lease.
            original_failure = sys.exc_info()[0] is not None
            if not keep_kernel or original_failure:
                try:
                    stopped = client.delete(server.rstrip("/") + "/api/kernels/" + kernel)
                    if not original_failure:
                        assert stopped.status_code in {204, 404}, stopped.status_code
                except httpx.HTTPError:
                    if not original_failure:
                        raise


def execute_kernel(server, token, code, kernel):
    import websocket

    from tests.test_workspaces.kernel_readiness import KernelReadiness

    identifier = uuid.uuid4().hex
    completion = "REX006_COMPLETE_" + identifier
    address = (
        server.replace("http://", "ws://").rstrip("/")
        + "/api/kernels/"
        + kernel
        + "/channels?session_id="
    )

    def connect(session, timeout):
        return websocket.create_connection(
            address + session,
            timeout=timeout,
            header=["Authorization: token " + token],
            origin=server.rstrip("/"),
            http_no_proxy=["*"],
        )

    connection = connect(identifier, 45)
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
            "code": code + "\nprint(" + repr(completion) + ", flush=True)",
            "silent": False,
            "store_history": True,
            "user_expressions": {},
            "allow_stdin": False,
            "stop_on_error": True,
        },
        "buffers": [],
    }
    output = []
    replied = ready = False
    connection.settimeout(1)

    def receive():
        try:
            return json.loads(connection.recv())
        except websocket.WebSocketTimeoutException:
            return None

    try:
        # HTTP creation precedes kernel readiness. Establish both shell and
        # IOPub channels before sending user code; metadata probes are safe to retry.
        deadline = time.monotonic() + 45
        opened_at = deadline - 45
        reconnected = False
        last_probe = 0.0
        readiness = KernelReadiness()
        while not ready:
            now = time.monotonic()
            if now >= deadline:
                state = {"readiness": readiness.diagnostic()}
                from tests.test_workspaces.kernel_diagnostic import capture_failure

                observed = capture_failure(server, token, kernel)
                if observed is not None:
                    state["active_observer"] = observed
                try:
                    with httpx.Client(
                        trust_env=False, timeout=3, headers={"Authorization": "token " + token}
                    ) as client:
                        response = client.get(server.rstrip("/") + "/api/kernels/" + kernel)
                    state["kernel_http_status"] = response.status_code
                    if response.status_code == 200:
                        value = response.json()
                        execution = value.get("execution_state")
                        state["execution_state"] = (
                            execution
                            if execution in {"starting", "busy", "idle", "dead"}
                            else "other"
                        )
                        count = value.get("connections")
                        state["connections"] = count if isinstance(count, int) else None
                except (httpx.HTTPError, ValueError) as error:
                    state["diagnostic_error"] = type(error).__name__
                raise AssertionError(
                    "native kernel readiness exceeded its budget: "
                    + json.dumps(state, sort_keys=True)
                )
            if not reconnected and now - opened_at >= 5:
                # A live kernel can have one stalled WebSocket bridge. Replace
                # that metadata-only connection once, without restarting the
                # kernel, extending this deadline, or replaying user execution.
                connection.close(timeout=min(1, deadline - now))
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    continue
                from tests.test_workspaces.kernel_diagnostic import record_transport

                reconnected = True
                record_transport("reconnect_before_execute")
                session = uuid.uuid4().hex
                connection = connect(session, remaining)
                connection.settimeout(1)
                message["header"]["session"] = session
                readiness = KernelReadiness()
                last_probe = 0.0
                continue
            if now - last_probe >= 2:
                probe = uuid.uuid4().hex
                connection.send(
                    json.dumps(
                        message
                        | {
                            "header": message["header"]
                            | {"msg_id": probe, "msg_type": "kernel_info_request"},
                            "content": {},
                        }
                    )
                )
                readiness.probes.add(probe)
                last_probe = now
            value = receive()
            if value is None:
                continue
            if time.monotonic() >= deadline:
                continue
            ready = readiness.observe(value)
        if reconnected:
            from tests.test_workspaces.kernel_diagnostic import record_transport

            record_transport("ready_after_reconnect")
        connection.send(json.dumps(message))
        deadline = time.monotonic() + 45
        while True:
            if time.monotonic() >= deadline:
                raise AssertionError("native kernel completion exceeded its budget")
            value = receive()
            if value is None:
                continue
            if value.get("parent_header", {}).get("msg_id") != identifier:
                continue
            if value["header"]["msg_type"] == "stream":
                output.append(value["content"]["text"])
                assert sum(map(len, output)) <= 65536, "fixture output byte ceiling"
            if value["header"]["msg_type"] == "error":
                name = value["content"].get("ename", "error")
                reason = value["content"].get("evalue", "")
                if name == "AnalysisDenied" and (
                    re.fullmatch(r"research governance denied: [a-z_]+", reason)
                    or reason
                    in {
                        "analysis audit initialization failed",
                        "analysis audit unavailable; query cannot complete",
                        "query exceeds its approved analysis limits",
                        "dataset is not granted by analysis policy",
                    }
                ):
                    name += ": " + reason
                raise AssertionError("native kernel code failed: " + name)
            if value["header"]["msg_type"] == "execute_reply":
                assert value["content"]["status"] == "ok"
                replied = True
            if replied and completion in "".join(output):
                break
    except websocket.WebSocketConnectionClosedException:
        raise AssertionError(
            f"native kernel channel closed: ready={ready}, replied={replied}"
        ) from None
    finally:
        connection.close()
    return "".join(output).replace(completion + "\n", "")


def qualify_projection(client, image, bundle, uid):
    """Real unprivileged/read-only mount; no provider request or database read."""
    from datetime import UTC, datetime, timedelta

    from jobs.common.data_access.models import Source

    bundle.mkdir(mode=0o755)
    bundle.chmod(0o755)
    source = Source(
        plugin="postgresql",
        host="db.rex006.test",
        database="projection_probe",
        user="projection_probe",
        credential_env="REX006_PROBE",
    )
    raw = json.dumps({"password": "synthetic-projection-only"})
    metadata = {
        "schema_version": 1,
        "uid": uid,
        "environment": "prod",
        "project": "test_project",
        "principal": "alice",
        "provider": "gcp",
        "expires_at": (datetime.now(UTC) + timedelta(minutes=10)).isoformat(),
        "sources": [hashlib.sha256(source.model_dump_json().encode()).hexdigest()],
        "credentials": {
            "REX006_PROBE": {
                "reference": "synthetic/no-provider-request",
                "sha256": hashlib.sha256(raw.encode()).hexdigest(),
            }
        },
    }
    marker = bundle / "projection.json"
    marker.write_text(json.dumps(metadata))
    marker.chmod(0o444)
    env = {
        "RP_ENV": "prod",
        "RP_COST_PROJECT": "test_project",
        "RP_COST_OWNER": "alice",
        "REX006_PROBE": raw,
        "REX006_PROBE_SOURCE": source.model_dump_json(),
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "POLARS_MAX_THREADS": "1",
        "NUMEXPR_NUM_THREADS": "1",
    }
    code = """import os,json
from jobs.common.data_access.models import Source,ConfigurationError
from jobs.common.data_access.adapters import _credentials
source=Source.model_validate_json(os.environ['REX006_PROBE_SOURCE']);env=dict(os.environ)
assert _credentials(source,env)==json.loads(env['REX006_PROBE'])
for changed in [env|{'REX006_PROBE':'{\"password\":\"tampered\"}'},env|{'RP_COST_OWNER':'bob'}]:
 try:_credentials(source,changed)
 except ConfigurationError:pass
 else:raise AssertionError('unverified production credential accepted')
try:_credentials(source.model_copy(update={'user':'unregistered'}),env)
except ConfigurationError:pass
else:raise AssertionError('unregistered source accepted')
print('VERIFIED_PROJECTION')
"""
    args = dict(
        entrypoint="python",
        user=f"{uid}:{uid}",
        working_dir="/tmp",
        network_mode="none",
        read_only=True,
        cap_drop=["ALL"],
        security_opt=["no-new-privileges:true"],
        mem_limit="256m",
        pids_limit=32,
        nano_cpus=1000000000,
        volumes={str(bundle): {"bind": "/run/workspace", "mode": "ro"}},
        environment=env,
        remove=True,
        labels={"jarvis.workspace.hub": "rex006", "jarvis.workspace.probe": "projection"},
    )
    assert b"VERIFIED_PROJECTION" in client.containers.run(image, ["-c", code], **args)
    metadata["uid"] = uid + 1
    marker.chmod(0o600)
    marker.write_text(json.dumps(metadata))
    marker.chmod(0o444)
    denied = """import os
from jobs.common.data_access.models import Source,ConfigurationError
from jobs.common.data_access.adapters import _credentials
try:_credentials(Source.model_validate_json(os.environ['REX006_PROBE_SOURCE']),os.environ)
except ConfigurationError:print('FOREIGN_PROJECTION_DENIED')
else:raise AssertionError('foreign UID accepted')
"""
    assert b"FOREIGN_PROJECTION_DENIED" in client.containers.run(image, ["-c", denied], **args)
    return {
        "production_projection_verified": True,
        "tamper_and_foreign_source_denied": True,
        "foreign_uid_denied": True,
        "provider_requests": 0,
    }


def qualify_lifecycle(f, config, env, api, token, controller, restart, stop_hub):
    """Actual restart adoption, watchdog expiry without Hub, idle, and authority loss."""
    from docker.errors import NotFound

    from jobs.common.workspaces import admin
    from jobs.common.workspaces.store import Registry

    username = f["workspace_users"]["alice"].username
    endpoint = config.public_url + "/hub/api/users/" + username
    assert api.post(config.public_url + "/hub/api/workspaces", json={"action": "stop"}).is_success
    home = f["workspace_users"]["alice"]
    controller.homes.unmount(home, f["workspace_policy"].home_bytes)
    path, fresh = controller.homes.ensure(home, f["workspace_policy"].home_bytes)
    assert not fresh and "answer =" in (path / "study.py").read_text()

    def policy(identifier, ttl, idle):
        selected = f["workspace_policy"].model_copy(
            update={"id": identifier, "ttl_seconds": ttl, "idle_seconds": idle}
        )
        admin.policy(f["owner"], selected)
        admin.assign_policy(f["owner"], username, identifier)
        f["owner"].commit()

    def start():
        response = api.post(endpoint + "/server", json={})
        assert response.status_code in {201, 202}, response.status_code

        def ready():
            value = api.get(endpoint).json().get("servers", {}).get("", {})
            return value if value.get("ready") else None

        server = wait_for(ready)["full_url"]
        with Registry(config, env) as registry:
            session = next(s for s in registry.sessions() if s["username"] == username)
        return server, session

    policy("workspace_source_v1", 60, 8)
    server, source_session = start()
    assert "SOURCE_ACTIVITY" in execute(
        server,
        token,
        "import subprocess,sys;subprocess.Popen([sys.executable,'-c',"
        "'import pathlib,time\\nfor n in range(20):\\n "
        'pathlib.Path("/home/workspace/activity.py").write_text(str(n));time.sleep(1)\'],'
        "stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True);"
        "print('SOURCE_ACTIVITY')",
        keep_kernel=True,
    )
    time.sleep(12)
    source_container = controller.client.containers.get(source_session["container_id"])
    source_container.reload()
    assert source_container.attrs["State"]["Running"]
    assert api.post(config.public_url + "/hub/api/workspaces", json={"action": "stop"}).is_success
    policy("workspace_ttl_v1", 60, 20)
    server, session = start()
    # Prove adoption of the same live kernel, rather than spend the unchanged
    # absolute lease starting an unrelated replacement kernel under CPU load.
    created = api.post(server.rstrip("/") + "/api/kernels", json={"name": "python3"})
    assert created.status_code == 201
    retained_kernel = created.json()["id"]
    assert "BUSY_CHILD" in execute_kernel(
        server,
        token,
        "restart_marker='rex006-live-kernel';"
        "import subprocess,sys;subprocess.Popen([sys.executable,'-c',"
        "'import time;end=time.monotonic()+100\\nwhile time.monotonic()<end:pass'],"
        "stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True);"
        "print('BUSY_CHILD')",
        retained_kernel,
    )
    restart()
    with Registry(config, env) as registry:
        adopted = next(s for s in registry.sessions() if s["username"] == username)
        assert adopted["id"] == session["id"] and adopted["deadline"] == session["deadline"]
    assert "RESTART_ADOPTED" in execute_kernel(
        server,
        token,
        "assert restart_marker=='rex006-live-kernel';"
        "from pathlib import Path;stats=dict(line.split() for line in "
        "Path('/sys/fs/cgroup/cpu.stat').read_text().splitlines());"
        "assert int(stats['nr_throttled'])>0;print('RESTART_ADOPTED')",
        retained_kernel,
    )
    container = controller.client.containers.get(session["container_id"])
    stop_hub()
    assert container.wait(timeout=80)["StatusCode"] == 124
    restart()

    def ended(identifier, reason):
        row = (
            f["owner"]
            .execute("SELECT status FROM workspace_session WHERE id=%s", (identifier,))
            .fetchone()
        )
        f["owner"].commit()
        return row == (reason,)

    wait_for(lambda: ended(session["id"], "ttl"))
    with pytest.raises(NotFound):
        controller.client.containers.get(session["container_id"])
    policy("workspace_idle_v1", 90, 8)
    _, idle = start()
    # No CPU-heavy kernel or source writes: the protected watchdog must stop it.
    wait_for(lambda: ended(idle["id"], "idle"), timeout=110)
    with pytest.raises(NotFound):
        controller.client.containers.get(idle["container_id"])

    policy("workspace_outage_v1", 90, 30)
    _, outage = start()
    f["owner"].execute("UPDATE workspace_controller SET enabled=FALSE")
    f["owner"].commit()
    try:

        def removed():
            try:
                controller.client.containers.get(outage["container_id"])
            except NotFound:
                return True
            return False

        wait_for(removed)
        assert api.get(config.public_url + "/hub/api/workspaces").status_code in {401, 403}
        response = api.post(endpoint + "/server", json={})
        assert response.status_code in {400, 403, 500, 503}
    finally:
        f["owner"].execute("UPDATE workspace_controller SET enabled=TRUE")
        f["owner"].commit()
    wait_for(lambda: ended(outage["id"], "failed"))
    for item in (session, idle, outage):
        row = (
            f["owner"]
            .execute(
                "SELECT status,cpu_seconds FROM resource_attempt WHERE id=%s", (item["attempt_id"],)
            )
            .fetchone()
        )
        f["owner"].commit()
        assert row and row[0] in {"ttl", "idle", "failed"} and row[1] > 0
        assert not (config.root / "sessions" / item["id"]).exists()
    return {
        "private_home_remounted": True,
        "source_saves_extend_idle_with_private_home": True,
        "restart_kept_session_and_deadline": True,
        "same_kernel_and_state_survived_restart": True,
        "watchdog_ttl_without_hub": True,
        "native_cpu_throttling_observed": True,
        "idle_expiry": True,
        "authority_loss_stops_server_and_denies_admission": True,
        "concurrency_released_charges_retained": True,
        "credential_bundles_removed": True,
    }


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
            "subdomain_host": f"http://hub.rex006.test:{config.port}",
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
        subdomain_hook_idna(u.username, "hub.rex006.test", kind="user") for u in users.values()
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
        "runtime": {
            "image": f["workspace_policy"].image,
            "profile_hash": f["workspace_policy"].profile.policy_hash,
            "lock_hash": f["workspace_policy"].profile.lock_hash,
            "inventory_hash": f["workspace_policy"].profile.inventory_hash,
            "source_sha": client.images.get(f["workspace_policy"].image).attrs["Config"]["Labels"][
                "org.opencontainers.image.revision"
            ],
        },
    }
    from tests.test_workspaces.kernel_diagnostic import (
        RESOURCE_SNAPSHOT,
        failure_observer,
        metadata_probe,
        transport_observer,
    )

    def observe_kernel_failure(server, token, kernel):
        from urllib.parse import urlsplit

        actor = next(name for name, value in servers.items() if value == server)
        owned = client.containers.list(
            filters={
                "label": [
                    "jarvis.workspace.hub=" + config.hub,
                    "jarvis.workspace.kind=server",
                    "jarvis.workspace.user=" + users[actor].username,
                ],
            }
        )
        assert len(owned) == 1, "ambiguous owned diagnostic backend"
        container = owned[0]
        container.reload()
        observation = {"actor": actor, "original_readiness_failed": True}
        evidence["kernel_readiness_failure"] = observation
        result = container.exec_run(["python", "-c", RESOURCE_SNAPSHOT])
        observation["resource_exit_code"] = result.exit_code
        if result.exit_code == 0:
            assert len(result.output) <= 16384
            observation["resources"] = json.loads(result.output)
        networks = container.attrs["NetworkSettings"]["Networks"]
        assert len(networks) == 1, "ambiguous owned diagnostic network"
        address = next(iter(networks.values()))["IPAddress"]
        assert urlsplit(server).scheme == "http", "synthetic HTTP fixture only"
        # Both probes precede deletion of the failed kernel. Neither executes
        # user code, retries the operation, nor changes the required failure.
        observation["fresh_hub_connection"] = metadata_probe(server, token, kernel)
        observation["direct_owned_backend"] = metadata_probe(
            server,
            token,
            kernel,
            backend=address + ":8888",
        )

    observer_token = failure_observer.set(observe_kernel_failure)
    evidence["kernel_transport"] = {"reconnect_before_execute": 0, "ready_after_reconnect": 0}

    def observe_transport(event):
        evidence["kernel_transport"][event] += 1

    transport_token = transport_observer.set(observe_transport)
    log = tmp_path / "hub.log"
    diagnostic_stop = threading.Event()
    container_diagnostics = {}

    def watch_diagnostics():
        while not diagnostic_stop.wait(0.2):
            with suppress(Exception):
                for item in client.containers.list(
                    all=True, filters={"label": "jarvis.workspace.hub=" + config.hub}
                ):
                    with suppress(Exception):
                        filtered = safe_diagnostics(item.logs(tail=100).decode(errors="replace"))
                        if filtered:
                            container_diagnostics[item.id] = filtered

    diagnostic_thread = threading.Thread(target=watch_diagnostics, daemon=True)
    diagnostic_thread.start()

    def stop_hub():
        nonlocal process
        if process is not None and process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=20)

    def restart():
        nonlocal process
        stop_hub()
        with log.open("ab") as output:
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "tests.test_workspaces.checkpoint_hub",
                    "--config",
                    str(config_file),
                ],
                env=env,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        with httpx.Client(trust_env=False, timeout=5) as public:
            wait_for(lambda: public.get(config.public_url + "/hub/login").status_code == 200)

    try:
        evidence["credentials"] = qualify_projection(
            client, f["workspace_policy"].image, tmp_path / "projection-probe", users["alice"].uid
        )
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
                [
                    sys.executable,
                    "-m",
                    "tests.test_workspaces.checkpoint_hub",
                    "--config",
                    str(config_file),
                ],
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
                if actor == "alice":
                    from tests.test_workspaces.ingress_qualification import qualify

                    evidence["request_ingress"] = qualify(
                        f,
                        config,
                        tokens[actor],
                        backend_host=Broker(config, env, client).networks.hub_address(),
                    )
                with httpx.Client(
                    trust_env=False, timeout=45, headers={"Authorization": "token " + tokens[actor]}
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
                    # The installed startup facade must validate this current
                    # authority/context before any start or terminal request.
                    legacy_status = api.get(config.public_url + "/hub/api/workspaces").json()
                    assert "context" not in legacy_status and "server" not in legacy_status
                    startup = api.get(config.public_url + "/hub/api/workspaces?startup=1").json()
                    assert startup["username"] == user.username
                    assert startup["context"]["schema_version"] == 1
                    assert startup["context"]["project"] == config.project
                    assert startup["context"]["environment"] == config.environment
                    assert startup["context"]["hub"] == config.hub
                    assert startup["server"]["ready"] is True
                    assert startup["server"]["url"] == servers[actor]
                page.goto(servers[actor] + "lab", wait_until="domcontentloaded")
                page.wait_for_selector(".jp-LabShell", timeout=60000)
                evidence["users"][actor] = {
                    "hub_login": True,
                    "jupyter_browser": True,
                    "uid": user.uid,
                }
            # Kernel identity and database access remain individual; the watchdog is protected.
            for actor, user in users.items():
                code = """import os,json,pathlib,signal,httpx
from jobs.common.analysis import client
from jobs.common.analysis import AnalysisPolicy
from jobs.common.data_access.adapters import PostgreSQLAdapter
from datetime import date,datetime,timezone
p=pathlib.Path('/home/workspace/private.txt');p.write_text('private synthetic source')
pathlib.Path('/home/workspace/study.py').write_text('answer = sum(x*x for x in range(5))\\n')
assert os.access('/run/workspace/ca.pem',os.R_OK)
policy=AnalysisPolicy.from_env()
with PostgreSQLAdapter().connect(policy.governance.authority,os.environ) as connection:
 tls=connection.execute('SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()').fetchone()
 assert tls==(True,)
table,evidence=client().read_partition('ohlcv_hourly',date(2026,12,20),snapshot='bars1',
    as_of=datetime(2026,12,20,23,59,tzinfo=timezone.utc))
assert os.getuid()==EXPECTED_UID
assert 'REX006_CONTROLLER' not in os.environ
assert not pathlib.Path('/var/run/docker.sock').exists()
response=httpx.post(os.environ['JUPYTERHUB_API_URL']+'/workspaces',
    headers={'Authorization':'token '+os.environ['JUPYTERHUB_API_TOKEN']},
    json={'action':'checkpoint'},trust_env=False,timeout=5)
assert response.status_code==403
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
    'database_tls':True,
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
                # The maintained Hub hides a foreign scoped resource with 404.
                assert spoof.status_code in {403, 404}
            evidence["negative_checks"]["peer_route_token_and_revoke_denied"] = True
            with Registry(config, env) as registry:
                sessions = {s["username"]: s for s in registry.sessions()}
            peer = client.containers.get(sessions[users["bob"].username]["container_id"])
            peer.reload()
            assert peer.labels["cost_owner"] == users["bob"].analysis.principal
            assert peer.labels["cost_project"] == config.project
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
            pids_code = """import subprocess,errno
children=[];blocked=False
try:
 for _ in range(160):children.append(subprocess.Popen(['/bin/sleep','30']))
except OSError as error:
 assert error.errno==errno.EAGAIN;blocked=True
finally:
 for child in children:child.terminate()
 for child in children:child.wait(timeout=5)
assert blocked
print('REX006_PIDS_ENFORCED')
"""
            assert "REX006_PIDS_ENFORCED" in execute(servers["alice"], tokens["alice"], pids_code)
            evidence["negative_checks"]["native_pid_exhaustion_enforced"] = True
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
                shared_url = config.public_url + "/hub/api/workspaces/shares/team_notes"
                shared = api.post(
                    shared_url,
                    json={
                        "checkpoint": checkpoint_id,
                        "expected_version": 0,
                        "files": ["study.py"],
                    },
                )
                assert shared.status_code == 200 and shared.json()["version"] == 1
                with httpx.Client(
                    trust_env=False, timeout=15, headers={"Authorization": "token " + tokens["bob"]}
                ) as bob_api:
                    assert bob_api.get(shared_url).status_code == 403
                    from jobs.common.workspaces import admin

                    admin.share_grant(f["owner"], "team_notes", users["bob"].username, "read")
                    f["owner"].commit()
                    downloaded = bob_api.get(shared_url)
                    assert downloaded.status_code == 200
                    assert set(downloaded.json()["files"]) == {"study.py"}
                    assert (
                        api.post(
                            shared_url,
                            json={
                                "checkpoint": checkpoint_id,
                                "expected_version": 0,
                                "files": ["study.py"],
                            },
                        ).status_code
                        == 409
                    )
                    admin.share_grant(f["owner"], "team_notes", users["bob"].username, "revoke")
                    f["owner"].commit()
                    assert bob_api.get(shared_url).status_code == 403
                evidence["negative_checks"]["explicit_selected_source_grants_and_cas"] = True
                stopped = api.post(
                    config.public_url + "/hub/api/workspaces", json={"action": "stop"}
                )
                assert stopped.status_code == 200, stopped.status_code
                controller = Broker(config, env)
                failed = Broker(
                    config, env | {"RP_WORKSPACE_DATABASE_CA_FILE": str(tmp_path / "absent-ca")}
                )
                with pytest.raises(FileNotFoundError):
                    failed.prepare(users["alice"].username)
                with Registry(config, env) as registry:
                    assert all(
                        s["username"] != users["alice"].username for s in registry.sessions()
                    )
                failed_session = (
                    f["owner"]
                    .execute(
                        "SELECT id,attempt_id,status FROM workspace_session WHERE username=%s "
                        "ORDER BY created_at DESC LIMIT 1",
                        (users["alice"].username,),
                    )
                    .fetchone()
                )
                assert failed_session[2] == "failed"
                assert not (config.root / "sessions" / failed_session[0]).exists()
                charge = (
                    f["owner"]
                    .execute(
                        "SELECT status,cpu_seconds FROM resource_attempt WHERE id=%s",
                        (failed_session[1],),
                    )
                    .fetchone()
                )
                f["owner"].commit()
                assert charge[0] == "failed" and charge[1] > 0
                assert "BOB_SURVIVED_FAILED_PROVISION" in execute(
                    servers["bob"], tokens["bob"], "print('BOB_SURVIVED_FAILED_PROVISION')"
                )
                evidence["negative_checks"][
                    "failed_provision_removes_secrets_and_keeps_charge_and_peer"
                ] = True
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
                with Registry(config, env) as registry:
                    lost_mount = next(
                        s for s in registry.sessions() if s["username"] == users["alice"].username
                    )
                controller.homes.unmount(users["alice"], f["workspace_policy"].home_bytes)

                def storage_failure_stopped():
                    row = (
                        f["owner"]
                        .execute(
                            "SELECT status FROM workspace_session WHERE id=%s", (lost_mount["id"],)
                        )
                        .fetchone()
                    )
                    f["owner"].commit()
                    model = api.get(
                        config.public_url + "/hub/api/users/" + users["alice"].username
                    ).json()
                    return row == ("failed",) and not model.get("servers", {}).get("", {}).get(
                        "ready"
                    )

                wait_for(storage_failure_stopped)
                assert "BOB_SURVIVED_MISSING_MOUNT" in execute(
                    servers["bob"], tokens["bob"], "print('BOB_SURVIVED_MISSING_MOUNT')"
                )
                restarted = api.post(
                    config.public_url + "/hub/api/users/" + users["alice"].username + "/server",
                    json={},
                )
                assert restarted.status_code in {201, 202}
                servers["alice"] = wait_for(recovered_ready)["full_url"]
                assert "REMOUNTED_30" in execute(
                    servers["alice"],
                    tokens["alice"],
                    "exec(open('/home/workspace/study.py').read());"
                    "assert answer==30;print('REMOUNTED_30')",
                )
                evidence["negative_checks"]["missing_mount_stops_only_owner_and_recovers"] = True
                revoked = api.post(
                    config.public_url + "/hub/api/workspaces",
                    json={"action": "revoke", "target": users["bob"].username},
                )
                assert revoked.status_code == 200, revoked.status_code
                old_server = api.get(
                    servers["bob"] + "api/kernels",
                    headers={"Authorization": "token " + tokens["bob"]},
                )
                from docker.errors import NotFound

                with pytest.raises(NotFound):
                    client.containers.get(peer.id)
                if old_server.status_code == 302:
                    from urllib.parse import urljoin, urlparse

                    location = old_server.headers["location"]
                    redirect = urlparse(urljoin(servers["bob"], location))
                    assert redirect.netloc in {
                        urlparse(config.public_url).netloc,
                        urlparse(servers["bob"]).netloc,
                    }
                    assert redirect.path.startswith("/hub/")
                    assert tokens["bob"] not in location
                else:
                    assert old_server.status_code in {401, 403, 404, 503}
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
                denied_context = browser.new_context()
                denied_page = denied_context.new_page()
                denied_page.goto(config.public_url + "/hub/login?next=%2Fhub%2Fhome")
                denied_page.locator('input[name="username"]').fill(users["bob"].username)
                denied_page.locator('input[name="password"]').fill("fixture-bob-only")
                denied_page.locator('input[type="submit"],button[type="submit"]').first.click()
                denied_page.wait_for_selector(".login_error", timeout=30000)
                denied_context.close()
                evidence["negative_checks"]["fresh_login_after_revocation_denied"] = True
                evidence["lifecycle"] = qualify_lifecycle(
                    f, config, env, api, tokens["alice"], controller, restart, stop_hub
                )
            finally:
                api.close()
            browser.close()
        directory = Path(os.environ["JARVIS_REX006_EVIDENCE_DIRECTORY"])
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        (directory / "qualification.json").write_text(json.dumps(evidence, indent=2) + "\n")
    finally:
        qualified = bool(evidence.get("lifecycle"))
        with suppress(Exception):
            rows = (
                f["owner"]
                .execute(
                    "SELECT status,policy_id,count(*) FROM workspace_session WHERE hub=%s "
                    "GROUP BY status,policy_id ORDER BY policy_id,status",
                    (config.hub,),
                )
                .fetchall()
            )
            f["owner"].commit()
            evidence["session_outcomes"] = [
                {"status": status, "policy": policy, "count": count}
                for status, policy, count in rows
            ]
        if not qualified:
            if log.exists():
                print(safe_diagnostics(log.read_text()))
            for container in client.containers.list(
                all=True, filters={"label": "jarvis.workspace.hub=" + config.hub}
            ):
                with suppress(Exception):
                    print(safe_diagnostics(container.logs(tail=100).decode(errors="replace")))
            for filtered in container_diagnostics.values():
                print(filtered)
        diagnostic_stop.set()
        diagnostic_thread.join(timeout=5)
        failure_observer.reset(observer_token)
        transport_observer.reset(transport_token)
        if process is not None:
            with __import__("contextlib").suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        from docker.errors import NotFound

        from jobs.common.workspaces.broker import Broker

        cleanup_errors = []
        try:
            controller = Broker(config, env)
            for container in client.containers.list(
                all=True, filters={"label": "jarvis.workspace.hub=" + config.hub}
            ):
                container.remove(force=True)
            for user in users.values():
                try:
                    controller.networks.remove(user)
                except NotFound:
                    pass
                except Exception:
                    cleanup_errors.append("network")
                if controller.homes.path(user).parent.exists():
                    try:
                        controller.homes.destroy_fixture(user, f["workspace_policy"].home_bytes)
                    except Exception:
                        cleanup_errors.append("filesystem")
        finally:
            hosts.write_bytes(original_hosts)
            for name in accounts:
                result = subprocess.run(["userdel", name], capture_output=True, check=False)
                if result.returncode:
                    cleanup_errors.append("account")
        owned = {"label": "jarvis.workspace.hub=" + config.hub}
        remaining_containers = len(client.containers.list(all=True, filters=owned))
        remaining_networks = len(client.networks.list(filters=owned))
        remaining_homes = sum(controller.homes.path(u).parent.exists() for u in users.values())
        evidence["qualified"] = qualified
        evidence["cleanup"] = {
            "remaining_containers": remaining_containers,
            "remaining_networks": remaining_networks,
            "remaining_home_images": remaining_homes,
            "errors": cleanup_errors,
        }
        directory = Path(os.environ["JARVIS_REX006_EVIDENCE_DIRECTORY"])
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        (directory / "qualification.json").write_text(json.dumps(evidence, indent=2) + "\n")
        if qualified:
            assert (
                not cleanup_errors
                and remaining_containers == remaining_networks == remaining_homes == 0
            )
        # Diagnostics stay private. The CI bundle contains controlled aggregates and hashes only.
