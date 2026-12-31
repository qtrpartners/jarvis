import json
import stat
import subprocess

import pytest

import control_diagnostics as diagnostics


def test_failed_call_retains_stderr_privately_and_runs_only_once(tmp_path, monkeypatch):
    target = tmp_path / "failures.jsonl"
    monkeypatch.setattr(diagnostics, "FAILURES", target)
    calls = []

    def fail(args, **kwargs):
        calls.append(args)
        return subprocess.CompletedProcess(args, 1, "partial", "precise failure stage")

    monkeypatch.setattr(diagnostics.subprocess, "run", fail)
    with pytest.raises(subprocess.CalledProcessError):
        diagnostics.run_control(["gh", "api", "owned-run"], timeout=30)
    assert len(calls) == 1
    item = json.loads(target.read_text())
    assert item["stderr_tail"] == "precise failure stage"
    assert item["returncode"] == 1 and item["automatic_retry"] is False
    assert item["duration_is_resource_runtime"] is False
    assert stat.S_IMODE(target.stat().st_mode) == 0o600


def test_timeout_retains_partial_bytes_and_does_not_retry(tmp_path, monkeypatch):
    target = tmp_path / "failures.jsonl"
    monkeypatch.setattr(diagnostics, "FAILURES", target)
    calls = []

    def fail(args, **kwargs):
        calls.append(args)
        raise subprocess.TimeoutExpired(
            args, 30, output=b"partial", stderr=b"timed out"
        )

    monkeypatch.setattr(diagnostics.subprocess, "run", fail)
    with pytest.raises(subprocess.TimeoutExpired):
        diagnostics.run_control(["gcloud", "metadata"], timeout=30)
    assert len(calls) == 1
    item = json.loads(target.read_text())
    assert item["stderr_tail"] == "timed out" and item["timeout_seconds"] == 30


def test_success_does_not_write_a_failure_record(tmp_path, monkeypatch):
    target = tmp_path / "failures.jsonl"
    monkeypatch.setattr(diagnostics, "FAILURES", target)
    monkeypatch.setattr(
        diagnostics.subprocess,
        "run",
        lambda args, **kw: subprocess.CompletedProcess(args, 0, "{}", ""),
    )
    assert diagnostics.run_control(["gh", "api"], timeout=30).returncode == 0
    assert not target.exists()
