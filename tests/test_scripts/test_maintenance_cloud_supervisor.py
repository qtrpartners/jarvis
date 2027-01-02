import json
import os
import signal
import subprocess
import sys
import time

import pytest

from scripts.maintenance_cloud_adapter import CloudAdapter
from scripts.maintenance_cloud_io import FileState, digest
from scripts.maintenance_supervisor import Supervisor, pulse
from tests.test_scripts.maintenance_http_fixture import Server, client
from tests.test_scripts.test_maintenance_cloud_adapter import Clock, Hosts, scope_fixture


def approval(scope):
    return {
        "owner": "joshuamyers22",
        "scope_sha256": digest(scope),
        "one_attempt_authorized": True,
        "original_production_changes_authorized": False,
        "review": "https://github.com/qtrpartners/jarvis/blob/" + "a" * 40 + "/docs/fixture.md",
    }


def test_actual_worker_sigkill_leaves_independent_process_to_contain_over_http(tmp_path):
    clock = Clock()
    scope = scope_fixture(clock)
    state = tmp_path / "shared"
    state.mkdir(mode=0o700)
    journal = FileState(state)
    with Server(scope) as server:
        a = CloudAdapter(
            scope,
            approval(scope),
            client(server.url),
            journal,
            Hosts(scope),
            clock=clock.time,
            sleep=clock.sleep,
        )
        pulse(a, "999", "heartbeat")
        values = {
            "scope": scope,
            "approval": approval(scope),
            "url": server.url,
            "clock": clock.time(),
            "state": str(state),
            "journal": str(tmp_path / "attempt.jsonl"),
            "marker": str(tmp_path / "worker-started"),
            "fallback": str(tmp_path / "emergency"),
            "result": str(tmp_path / "observed.json"),
        }
        config = tmp_path / "fixture.json"
        config.write_text(json.dumps(values))
        argv = [sys.executable, "-m", "tests.test_scripts.maintenance_http_fixture"]
        worker = subprocess.Popen(
            [*argv, "worker", str(config)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        try:
            deadline = time.monotonic() + 15
            while not (tmp_path / "worker-started").exists():
                if worker.poll() is not None:
                    raise AssertionError(worker.communicate())
                if time.monotonic() > deadline:
                    raise TimeoutError("worker fixture did not enter accepted start")
                time.sleep(0.02)
            os.killpg(worker.pid, signal.SIGKILL)
            assert worker.wait(timeout=5) == -signal.SIGKILL
            supervisor = subprocess.run(
                [*argv, "supervisor", str(config)], capture_output=True, text=True, timeout=20
            )
            assert supervisor.returncode == 0, supervisor.stderr
            report = json.loads((tmp_path / "observed.json").read_text())
            assert report["reason"] == "worker-heartbeat-expired" and report["containment_verified"]
            assert (
                report["observation"]["elapsed_seconds"] >= 180
            )  # accelerated policy clock, not wall time
            assert all(x["status"] == "TERMINATED" for x in server.api.vms.values())
            mutations = [x for x in server.api.calls if x[1] != "GET"]
            assert sum(x[2].endswith("/start") for x in mutations) == 1
            assert not any(x[2].endswith(":run") for x in mutations)
        finally:
            if worker.poll() is None:
                os.killpg(worker.pid, signal.SIGKILL)
                worker.wait(timeout=5)
            worker.communicate(timeout=5)


def test_shared_state_outage_still_attempts_every_owned_stop_and_never_claims_proof(tmp_path):
    clock = Clock()
    scope = scope_fixture(clock)
    from tests.test_scripts.test_maintenance_cloud_adapter import API

    api = API(scope)
    for vm in api.vms.values():
        vm["status"] = "RUNNING"

    class Unavailable:
        def get(self, *_):
            raise OSError("shared journal unavailable")

        def create(self, *_):
            raise OSError("shared journal unavailable")

    a = CloudAdapter(
        scope, approval(scope), api, Unavailable(), None, clock=clock.time, sleep=clock.sleep
    )
    root = tmp_path / "fallback"
    root.mkdir(mode=0o700)
    result = Supervisor(a, "999", fallback=FileState(root)).contain("state-outage")
    assert not result["containment_verified"]
    assert all(x["status"] == "TERMINATED" for x in api.vms.values())
    assert (root / "supervisor-result.json").exists()
    assert len([x for x in api.calls if x[1] == "POST" and x[2].endswith("/stop")]) == 3


def test_provider_read_failure_does_not_skip_unaffected_stops(tmp_path):
    clock = Clock()
    scope = scope_fixture(clock)
    from tests.test_scripts.test_maintenance_cloud_adapter import API

    api = API(scope)
    for vm in api.vms.values():
        vm["status"] = "RUNNING"
    api.fail_before = (
        "GET",
        "compute/v1/projects/qtr-jarvis-prod/zones/us-central1-a/instances/"
        + scope["vms"]["control"]["name"],
    )
    state = tmp_path / "shared"
    state.mkdir(mode=0o700)
    a = CloudAdapter(
        scope, approval(scope), api, FileState(state), None, clock=clock.time, sleep=clock.sleep
    )
    result = Supervisor(a, "999").contain("read-failure")
    assert not result["containment_verified"]
    assert api.vms[scope["vms"]["control"]["name"]]["status"] == "RUNNING"
    assert all(
        api.vms[scope["vms"][r]["name"]]["status"] == "TERMINATED" for r in ["feed", "notebook"]
    )


def test_wrong_supervisor_identity_cannot_arm_or_mutate(tmp_path):
    clock = Clock()
    scope = scope_fixture(clock)
    from tests.test_scripts.test_maintenance_cloud_adapter import API

    api = API(scope)
    root = tmp_path / "state"
    root.mkdir(mode=0o700)
    a = CloudAdapter(
        scope, approval(scope), api, FileState(root), None, clock=clock.time, sleep=clock.sleep
    )
    with pytest.raises(ValueError, match="separately bound"):
        Supervisor(a, scope["vms"]["control"]["id"])
    assert not api.calls and not list(root.iterdir())
