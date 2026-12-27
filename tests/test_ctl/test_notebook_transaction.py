from __future__ import annotations

import fcntl
import hashlib
import json
import os
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path

import pytest

from ctl import notebook_deploy as client
from ctl import notebook_transaction as worker

OPERATION = "a" * 32


@pytest.fixture
def prepared(tmp_path: Path):
    root = tmp_path / "notebook"
    root.mkdir()
    (root / "compose").mkdir()
    (root / "compose/notebook.yml").write_text("accepted-service-set")
    (root / "runtime.env").write_text("RP_CONFIG_FINGERPRINT=accepted\n")
    (root / ".env.tag").write_text("accepted-image")
    (root / ".release-evidence").write_text("accepted-evidence")
    (root / "compose.previous").mkdir()
    (root / "compose.previous/notebook.yml").write_text("older-service-set")
    (root / "runtime.previous.env").write_text("older-config")
    (root / ".env.previous-tag").write_text("older-image")
    directory = worker.operation_directory(root, OPERATION)
    directory.mkdir(parents=True)
    payload = directory / "payload"
    (payload / "compose").mkdir(parents=True)
    (payload / "compose/notebook.yml").write_text("candidate-service-set")
    (payload / "runtime.env").write_text("RP_CONFIG_FINGERPRINT=candidate\n")
    (payload / ".env.tag").write_text("candidate-image")
    (payload / ".release-evidence").write_text("candidate-evidence")
    request = {
        "schema_version": 1,
        "operation": OPERATION,
        "mode": "deploy",
        "runner_sha256": hashlib.sha256(Path(worker.__file__).read_bytes()).hexdigest(),
        "expected_state": worker.identity(root),
        "files": worker.file_hashes(payload),
    }
    worker.write_json(directory / "request.json", request)
    return root, directory, request


def test_success_commits_candidate_and_retains_exact_previous(prepared):
    root, directory, _ = prepared
    transaction = worker.Transaction(root, OPERATION, lambda args, timeout: None)
    assert transaction.execute()["phase"] == "committed"
    assert (root / ".env.tag").read_text() == "candidate-image"
    assert (root / "runtime.env").read_text() == "RP_CONFIG_FINGERPRINT=candidate\n"
    assert (root / "compose/notebook.yml").read_text() == "candidate-service-set"
    assert (root / ".env.previous-tag").read_text() == "accepted-image"
    assert (root / ".release-evidence").read_text() == "candidate-evidence"
    assert (directory / "saved/.release-evidence").read_text() == "accepted-evidence"


def test_explicit_rollback_uses_retained_configuration_and_service_set(prepared):
    root, directory, request = prepared
    import shutil

    shutil.rmtree(directory / "payload")
    request["mode"] = "rollback"
    worker.write_json(directory / "request.json", request)
    assert worker.Transaction(root, OPERATION, lambda *args: None).execute()["phase"] == "committed"
    assert (root / ".env.tag").read_text() == "older-image"
    assert (root / "runtime.env").read_text() == "older-config"
    assert (root / "compose/notebook.yml").read_text() == "older-service-set"
    assert (root / ".env.previous-tag").read_text() == "accepted-image"


@pytest.mark.parametrize("failure", ["health", "restart", "logs", "timeout"])
def test_failure_restores_image_configuration_service_set_and_evidence(prepared, failure):
    root, directory, request = prepared

    def run(args, timeout):
        candidate = (root / ".env.tag").read_text() == "candidate-image"
        if candidate and (
            (failure in {"health", "timeout"} and "wait" in args)
            or (failure == "restart" and "restart" in args)
            or (failure == "logs" and args[0] == "journalctl")
        ):
            if failure == "timeout":
                raise subprocess.TimeoutExpired(args, timeout)
            raise RuntimeError("synthetic failure")

    result = worker.Transaction(root, OPERATION, run).execute()
    assert result["phase"] == "rolled_back"
    assert worker.identity(root) == request["expected_state"]
    assert (root / "compose/notebook.yml").read_text() == "accepted-service-set"
    assert (root / ".release-evidence").read_text() == "accepted-evidence"
    assert '"phase": "rolling_back"' in (directory / "events.jsonl").read_text()


@pytest.mark.parametrize("fault", ["payload", "runner", "stale", "symlink"])
def test_changed_inputs_are_rejected_before_service_mutation(prepared, fault):
    root, directory, request = prepared
    if fault == "payload":
        (directory / "payload/runtime.env").write_text("changed")
    elif fault == "runner":
        request["runner_sha256"] = "0" * 64
        worker.write_json(directory / "request.json", request)
    elif fault == "stale":
        (root / "runtime.env").write_text("changed active state")
    else:
        (directory / "payload/compose/escape").symlink_to(root / "runtime.env")
    calls = []
    assert (
        worker.Transaction(root, OPERATION, lambda *args: calls.append(args)).execute()["phase"]
        == "rejected"
    )
    assert calls == []


def test_retry_does_not_repeat_a_completed_transaction(prepared):
    root, _, _ = prepared
    first = worker.Transaction(root, OPERATION, lambda *args: None).execute()
    calls = []
    assert worker.Transaction(root, OPERATION, lambda *args: calls.append(args)).execute() == first
    assert calls == []


def test_lock_and_unresolved_recovery_block_competing_deployments(prepared):
    root, directory, _ = prepared
    with (root / ".deployment.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(RuntimeError, match="another notebook deployment"):
            worker.Transaction(root, OPERATION).execute()
    worker.write_json(directory / "status.json", {"phase": "recovery_required"})
    second = worker.operation_directory(root, "b" * 32)
    second.mkdir()
    with pytest.raises(RuntimeError, match="unresolved"):
        worker.Transaction(root, "b" * 32).execute()


def test_failed_recovery_is_visible_and_never_claims_rollback(prepared):
    root, _, _ = prepared

    def run(args, timeout):
        if "restart" in args:
            raise RuntimeError("activation unavailable")

    result = worker.Transaction(root, OPERATION, run).execute()
    assert result["phase"] == "recovery_required"
    with pytest.raises(RuntimeError, match="explicit recovery"):
        worker.Transaction(root, OPERATION, lambda *args: None).execute()


@pytest.mark.parametrize(
    "drop_at,unhealthy", [("preflight", False), ("wait", False), ("wait", True)]
)
def test_detached_worker_finishes_after_controller_is_killed(prepared, drop_at, unhealthy):
    root, directory, request = prepared
    worker_source = """
import sys,time
from pathlib import Path
from ctl.notebook_transaction import Transaction
root=Path(sys.argv[1]); operation=sys.argv[2]; drop_at=sys.argv[3]; unhealthy=sys.argv[4]=='True'
def run(args, timeout):
    candidate=(root/'.env.tag').read_text()=='candidate-image'
    if (drop_at=='preflight' and 'candidate-preflight' in args) or (candidate and 'wait' in args):
        (root/'disconnect-now').touch()
        time.sleep(0.8)
    if candidate and unhealthy and 'wait' in args: raise RuntimeError('unhealthy candidate')
Transaction(root,operation,run).execute()
"""
    controller_source = """
import subprocess,sys,time
child=subprocess.Popen([sys.executable,'-c',sys.argv[1],*sys.argv[2:]],
                       start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
print(child.pid,flush=True)
time.sleep(30)
"""
    controller = subprocess.Popen(
        [
            sys.executable,
            "-c",
            controller_source,
            worker_source,
            str(root),
            OPERATION,
            drop_at,
            str(unhealthy),
        ],
        stdout=subprocess.PIPE,
        text=True,
    )
    assert controller.stdout is not None
    pid = int(controller.stdout.readline())
    try:
        deadline = time.monotonic() + 8
        while not (root / "disconnect-now").exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert (root / "disconnect-now").exists()
        controller.kill()
        controller.wait(timeout=5)
        while time.monotonic() < deadline:
            status = json.loads((directory / "status.json").read_text())
            if status["phase"] in worker.TERMINAL:
                break
            time.sleep(0.02)
        assert status["phase"] == ("rolled_back" if unhealthy else "committed")
        if unhealthy:
            assert worker.identity(root) == request["expected_state"]
    finally:
        if controller.poll() is None:
            controller.kill()
            controller.wait(timeout=5)
        controller.stdout.close()
        with suppress(ProcessLookupError):
            os.kill(pid, 15)


def test_child_deadline_terminates_process(prepared):
    with pytest.raises(subprocess.TimeoutExpired):
        worker.command([sys.executable, "-c", "import time; time.sleep(60)"], 1)


def test_lost_submission_response_never_resubmits(monkeypatch, tmp_path):
    from ctl.release import Release

    calls = []

    def remote(host, args, **kwargs):
        calls.append(args)
        if "inspect" in args:
            return json.dumps({"state": "a" * 64})
        if "systemd-run" in args:
            raise subprocess.TimeoutExpired(args, 45)
        return ""

    monkeypatch.setattr(client, "remote", remote)
    def upload(args, **kwargs):
        assert not any(item.startswith("--chmod") for item in args)
        source = Path(args[-2])
        if source.is_dir():
            for path in source.rglob("*"):
                assert path.stat().st_mode & 0o777 == (0o700 if path.is_dir() else 0o600)

    monkeypatch.setattr(client.subprocess, "run", upload)
    with pytest.raises(RuntimeError, match="outcome unknown.*do not resubmit"):
        client.submit("host", {}, Release("candidate", "sha256:" + "a" * 64), "release")
    assert sum("systemd-run" in args for args in calls) == 1


def test_status_rejects_operation_path_injection():
    with pytest.raises(ValueError, match="operation ID"):
        client.status("host", "../../other-service")
