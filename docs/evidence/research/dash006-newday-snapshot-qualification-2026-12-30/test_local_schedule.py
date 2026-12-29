"""One local job, approval-first construction and bounded cancellation."""

import hashlib
import json
import plistlib
import signal
from datetime import UTC, datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

import coordinator_base as base
import local_schedule as schedule
import resource_lease as lease
import scheduled_worker as worker


def test_calendar_is_once_at_new_native_day_in_personal_timezone():
    spec = schedule.specification(ZoneInfo("America/Indiana/Indianapolis"))
    assert spec["StartCalendarInterval"] == {
        "Month": 12,
        "Day": 29,
        "Hour": 19,
        "Minute": 1,
    }
    assert spec["LaunchOnlyOnce"] is True and spec["KeepAlive"] is False
    assert spec["RunAtLoad"] is False and "StartInterval" not in spec
    assert spec["AbandonProcessGroup"] is False
    assert spec["ProgramArguments"][1].endswith("/scheduled_worker.py")
    assert set(spec["EnvironmentVariables"]) == {"PATH", "PYTHONPATH"}
    assert plistlib.loads(plistlib.dumps(spec)) == spec


def test_schedule_cannot_be_installed_without_exact_owner_authority(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(schedule, "ROOT", tmp_path)
    (tmp_path / "candidate-manifest.json").write_text("{}")
    monkeypatch.setattr(
        schedule.subprocess, "run", lambda *a, **k: pytest.fail("unapproved scheduler")
    )
    with pytest.raises(RuntimeError, match="OwnerClientPlanRequired"):
        schedule.install()


def test_future_schedule_validation_does_not_disable_actual_run_time_gate(
    tmp_path, monkeypatch
):
    path = tmp_path / "candidate-manifest.json"
    path.write_text(json.dumps({"files": {}}))
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    (tmp_path / "owner-client-plan.json").write_text(
        json.dumps(lease.expected_receipt(sha))
    )
    monkeypatch.setattr(schedule, "ROOT", tmp_path)
    assert schedule.verify_frozen() == sha
    real = lease.require_time
    monkeypatch.setattr(
        lease, "require_time", lambda: real(datetime(2026, 12, 29, tzinfo=UTC))
    )
    with pytest.raises(RuntimeError, match="ApprovedNewUTCDayStartWindowRequired"):
        lease.require_receipt(tmp_path, sha)


def test_changed_source_blocks_even_approved_scheduling(tmp_path, monkeypatch):
    (tmp_path / "entry.py").write_text("# changed")
    m = {"files": {"entry.py": {"bytes": 0, "sha256": "a" * 64}}}
    path = tmp_path / "candidate-manifest.json"
    path.write_text(json.dumps(m))
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    (tmp_path / "owner-client-plan.json").write_text(
        json.dumps(lease.expected_receipt(sha))
    )
    monkeypatch.setattr(schedule, "ROOT", tmp_path)
    with pytest.raises(RuntimeError, match="ScheduledSourceChanged"):
        schedule.verify_frozen()


def test_worker_cannot_spawn_an_executor_before_utc_gate(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "ROOT", tmp_path)
    monkeypatch.setattr(schedule, "verify_frozen", lambda: "a" * 64)
    monkeypatch.setattr(
        lease,
        "require_receipt",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("EarlyUTC")),
    )
    monkeypatch.setattr(
        worker.subprocess, "Popen", lambda *a, **k: pytest.fail("early executor")
    )
    removed = []
    monkeypatch.setattr(schedule, "remove_owned", lambda: removed.append(True))
    assert worker.main() == 1
    assert removed == [True] and not (tmp_path / "scheduled-worker-claim.json").exists()
    assert (
        json.loads((tmp_path / "scheduled-worker-result.json").read_text())[
            "qualification_completed"
        ]
        is False
    )


def test_worker_exactly_once_then_unloads_its_own_schedule(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "ROOT", tmp_path)
    monkeypatch.setattr(schedule, "verify_frozen", lambda: "a" * 64)
    monkeypatch.setattr(lease, "require_receipt", lambda *a, **k: None)
    spawned, removed = [], []

    def start(args, **kwargs):
        spawned.append(args)
        assert kwargs["start_new_session"] is True
        return SimpleNamespace(
            returncode=0, communicate=lambda timeout: (b'{"synthetic":true}', b"")
        )

    monkeypatch.setattr(worker.subprocess, "Popen", start)
    monkeypatch.setattr(schedule, "remove_owned", lambda: removed.append(True))
    assert worker.main() == 0
    assert len(spawned) == 1 and removed == [True]
    assert worker.main() == 1
    assert len(spawned) == 1


def test_cancelled_command_group_is_stopped_before_outer_cleanup(tmp_path, monkeypatch):
    calls = []

    class Process:
        pid = 12345

        def communicate(self, timeout):
            calls.append(("communicate", timeout))
            if len(calls) == 1:
                raise KeyboardInterrupt
            return b"", b""

    monkeypatch.setattr(base.subprocess, "Popen", lambda *a, **k: Process())
    monkeypatch.setattr(base.os, "killpg", lambda pid, sig: calls.append((pid, sig)))
    run = base.Run.__new__(base.Run)
    run.log_index, run.output = 0, tmp_path
    with pytest.raises(KeyboardInterrupt):
        run.run(["synthetic"], timeout=5)
    assert calls == [("communicate", 5), (12345, signal.SIGTERM), ("communicate", 8)]


def test_scheduled_install_records_ownership_before_bootstrap(tmp_path, monkeypatch):
    monkeypatch.setattr(schedule, "ROOT", tmp_path)
    monkeypatch.setattr(schedule, "verify_frozen", lambda: "a" * 64)
    monkeypatch.setattr(schedule.Path, "home", lambda: tmp_path / "home")
    monkeypatch.setattr(
        schedule,
        "datetime",
        SimpleNamespace(now=lambda _: datetime(2026, 12, 29, 22, tzinfo=UTC)),
    )
    calls = []

    def command(args, **kwargs):
        calls.append(args)
        if "bootstrap" in args:
            assert (tmp_path / "scheduled-start-receipt.json").is_file()
            saved = json.loads((tmp_path / "scheduled-start-receipt.json").read_text())
            assert saved["schedule_installed"] is False
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(schedule.subprocess, "run", command)
    value = schedule.install()
    assert value["schedule_installed"] is True
    assert [args[1] for args in calls] == ["-lint", "bootstrap", "print"]
    spec = plistlib.loads(
        (
            tmp_path / "home/Library/LaunchAgents" / (schedule.LABEL + ".plist")
        ).read_bytes()
    )
    assert spec["KeepAlive"] is False and spec["LaunchOnlyOnce"] is True


def test_worker_watchdog_does_not_turn_interruption_into_qualification(
    tmp_path, monkeypatch
):
    import subprocess

    monkeypatch.setattr(worker, "ROOT", tmp_path)
    monkeypatch.setattr(schedule, "verify_frozen", lambda: "a" * 64)
    monkeypatch.setattr(lease, "require_receipt", lambda *a, **k: None)
    signals = []

    class Process:
        returncode = 0
        calls = 0

        def communicate(self, timeout):
            self.calls += 1
            if self.calls == 1:
                assert timeout == 2700
                raise subprocess.TimeoutExpired("synthetic", timeout)
            assert timeout == 120
            return b"{}", b""

        def send_signal(self, value):
            signals.append(value)

    monkeypatch.setattr(worker.subprocess, "Popen", lambda *a, **k: Process())
    monkeypatch.setattr(schedule, "remove_owned", lambda: None)
    assert worker.main() == 1 and signals == [signal.SIGINT]
    result = json.loads((tmp_path / "scheduled-worker-result.json").read_text())
    assert (
        result["local_watchdog_expired"] is True
        and result["qualification_completed"] is False
    )
