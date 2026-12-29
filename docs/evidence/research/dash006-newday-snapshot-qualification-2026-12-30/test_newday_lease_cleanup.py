"""Fresh authority, UTC timing and failed-snapshot cleanup are independently gated."""

import json
import shlex
from datetime import UTC, datetime

import pytest

import coordinator_base as base
import execute_candidate as plan
import resource_lease as lease


@pytest.mark.parametrize(
    "when",
    [
        datetime(2026, 12, 29, 23, 59, 59, tzinfo=UTC),
        datetime(2026, 12, 30, 0, 0, 4, tzinfo=UTC),
        datetime(2026, 12, 30, 2, 0, tzinfo=UTC),
        datetime(2026, 12, 31, tzinfo=UTC),
    ],
)
def test_local_clock_cannot_start_before_or_after_exact_reviewed_window(when):
    with pytest.raises(RuntimeError, match="ApprovedNewUTCDayStartWindowRequired"):
        lease.require_time(when)


def test_local_clock_allows_only_reviewed_new_day_window():
    lease.require_time(datetime(2026, 12, 30, 0, 1, tzinfo=UTC))


@pytest.mark.parametrize(
    "field,value",
    [
        ("snapshot_dump_limit_bytes", 50_000_000),
        ("snapshot_policy_change_explicitly_approved", False),
        ("incremental_cap_usd", 2.35),
        ("approved_node_seconds_ceiling", 9000),
        ("maximum_starts", 2),
        ("client_order", ["chrome"]),
        ("local_one_shot_schedule_approved", False),
    ],
)
def test_prior_limits_or_missing_snapshot_schedule_authority_cannot_start(
    tmp_path, field, value
):
    receipt = lease.expected_receipt("a" * 64)
    receipt[field] = value
    (tmp_path / "owner-client-plan.json").write_text(json.dumps(receipt))
    with pytest.raises(RuntimeError, match="OwnerClientPlanRequired"):
        lease.require_receipt(tmp_path, "a" * 64)
    assert not (tmp_path / "runs").exists()


def test_early_even_approved_main_does_not_construct_run_or_touch_cloud(
    tmp_path, monkeypatch
):
    import hashlib
    import sys

    monkeypatch.setattr(plan, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["execute_candidate.py"])
    path = tmp_path / "candidate-manifest.json"
    path.write_text("{}")
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    (tmp_path / "owner-client-plan.json").write_text(
        json.dumps(lease.expected_receipt(sha))
    )
    monkeypatch.setattr(
        lease,
        "require_time",
        lambda: lease.require_time_real(datetime(2026, 12, 29, tzinfo=UTC)),
    )
    monkeypatch.setattr(
        plan, "CandidateRun", lambda *_: pytest.fail("early cloud/run construction")
    )
    with pytest.raises(RuntimeError, match="ApprovedNewUTCDayStartWindowRequired"):
        plan.main()
    assert (
        not (tmp_path / "runs").exists()
        and not (tmp_path / "one-start-macos.json").exists()
    )


@pytest.mark.parametrize(
    "preflight,failure",
    [
        (True, None),
        (True, "snapshot"),
        (False, None),
        (True, "viewer"),
        (True, "guard"),
    ],
)
def test_snapshot_or_viewer_failure_cannot_skip_owned_directory_cleanup_and_stop(
    tmp_path, monkeypatch, preflight, failure
):
    events = []
    run = base.Run.__new__(base.Run)
    run.operation = "a" * 32
    run.remote = "/opt/jarvis-dash005/dash006-client-" + run.operation
    run.output = tmp_path
    run.proxy = run.proxy_thread = run.tunnel = None
    run.state = {
        "vm_start_attempted": True,
        "snapshot_readiness_verified_before_publication": preflight,
    }
    vm = {
        "id": "6192284370663884062",
        "status": "TERMINATED",
        "scheduling": {"maxRunDuration": {"seconds": "2100"}},
    }
    run.vm = lambda: vm

    def guard(_):
        if failure == "guard":
            raise RuntimeError("ForeignVM")

    def clean():
        events.append("viewers")
        if failure == "viewer":
            raise RuntimeError("NativeCleanupFailure")
        return {"live_registry_sessions": 0}

    def snapshot(_):
        events.append("snapshot")
        if failure == "snapshot":
            raise RuntimeError("NativeSnapshotFailure")

    def ssh(command, timeout=90):
        words = shlex.split(command)
        if "-c" in words:
            script = words[words.index("-c") + 1]
            compile(script, "<actual-owned-cleanup-rpc>", "exec")
            assert run.remote in script and "shutil.rmtree(root)" in script
            assert "resource_attempt" not in script and "backups" not in script
            events.append("operation")
            return json.dumps(
                {
                    "owned_client_containers": 0,
                    "owned_client_networks": 0,
                    "operation_directory_removed": True,
                }
            )
        return "{}"

    run.guard, run.clean_app, run.snapshot, run.ssh = guard, clean, snapshot, ssh
    run.run = lambda args, *_: events.append("stop")
    monkeypatch.setattr(base, "stop_process", lambda *_: None)
    run.cleanup()
    if failure == "guard":
        assert events == [] and run.state["cleanup_verified"] is False
        return
    assert events.index("operation") < events.index("stop")
    assert run.state["owned_operation_cleanup_verified"] is True
    assert ("snapshot" in events) is preflight
    assert run.state["cleanup_verified"] is (failure is None)
    if failure == "snapshot":
        assert run.state["owned_viewer_cleanup_verified"] is True
        assert any(x.startswith("FinalSnapshot:") for x in run.state["cleanup_errors"])


def test_full_qualification_dispatch_never_calls_initial_only_diagnostic(monkeypatch):
    run = plan.CandidateRun.__new__(plan.CandidateRun)
    run.client_phase = "macos"
    import mac_clients

    called = []
    monkeypatch.setattr(mac_clients, "qualify", lambda value: called.append(value))
    run.linux()
    assert called == [run]


# Keep a stable real function for the early-main test's explicit clock injection.
lease.require_time_real = lease.require_time
