from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

from scripts import notebook_pilot_collect as collector
from scripts import notebook_pilot_observe as observer


def test_unapproved_date_never_contacts_a_host(tmp_path, monkeypatch):
    monkeypatch.setattr(observer.subprocess, "check_output", lambda *a, **k: pytest.fail("network"))
    result = observer.observe({"working_dates": []}, tmp_path / "observations")
    assert result["collected"] is False
    assert result["reason"] == "outside_approved_working_dates"
    assert not (tmp_path / "observations").exists()


def test_plan_pins_all_observer_files_and_rejects_tampering(tmp_path):
    names = ["notebook_pilot_observe.py", "notebook_pilot_collect.py", "notebook_browser.py"]
    plan = {
        "project": "qtr-jarvis-stage",
        "host": "research-stage-notebook",
        "owned_directory": "/mnt/jarvis-notebooks/jarvis-qualification-synthetic",
        "runner_sha256": {
            name: hashlib.sha256((Path(observer.__file__).parent / name).read_bytes()).hexdigest()
            for name in names
        },
    }
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan))
    assert observer.read_plan(path) == plan
    plan["runner_sha256"][names[0]] = "0" * 64
    path.write_text(json.dumps(plan))
    with pytest.raises(ValueError, match="implementation changed"):
        observer.read_plan(path)
    plan["runner_sha256"] = {}
    path.write_text(json.dumps(plan))
    with pytest.raises(ValueError, match="all observer source"):
        observer.read_plan(path)


def test_browser_probe_is_valid_python_and_cannot_overwrite_source(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["probe", str(tmp_path), "owned-probe"])
    exec(observer.PROBE, {})
    source = tmp_path / "owned-probe/browser.py"
    compile(source.read_text(), str(source), "exec")
    original = source.read_bytes()
    with pytest.raises(FileExistsError):
        exec(observer.PROBE, {})
    assert source.read_bytes() == original


def test_budget_breaches_remain_explicit():
    measurement = {
        "readiness_seconds": 121,
        "idle_samples": [{"rss_mib": 1024}],
        "candidate_jupyter_seconds": [1.2] * 5,
        "baseline_jupyter_seconds": [1.0] * 5,
        "candidate_image_bytes": 1160,
        "baseline_image_bytes": 1000,
        "checks": {"both_editors_ready": False},
    }
    assert set(observer.budget_failures(measurement)) == {
        "readiness_budget_exceeded",
        "idle_memory_budget_exceeded",
        "jupyter_regression_budget_exceeded",
        "image_growth_budget_exceeded",
        "daily_safety_check_failed",
    }


@pytest.mark.parametrize("changed", [False, True])
def test_host_collector_retains_real_timing_and_rejects_container_change(
    tmp_path, monkeypatch, changed
):
    clock = [0.0]
    count = [0]

    def inspect():
        count[0] += 1
        return {
            "Id": "replacement" if changed and count[0] > 3 else "original",
            "Config": {
                "Image": "registry/image@sha256:synthetic",
                "Env": ["RP_CONFIG_FINGERPRINT=expected"],
            },
            "HostConfig": {"NanoCpus": 2_000_000_000, "Memory": 4096 * 1024 * 1024},
            "State": {"Running": True, "Pid": 123},
        }

    real_read = Path.read_text

    def read(path, *args, **kwargs):
        return (
            {
                "/proc/123/cgroup": "0::/synthetic\n",
                "/sys/fs/cgroup/synthetic/cgroup.procs": "123\n",
                "/proc/123/status": "VmRSS:\t131072 kB\n",
            }.get(str(path), "")
            if str(path).startswith(("/proc/", "/sys/"))
            else real_read(path, *args, **kwargs)
        )

    monkeypatch.setattr(collector, "inspect", inspect)
    monkeypatch.setattr(collector.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(
        collector.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds)
    )
    monkeypatch.setattr(Path, "read_text", read)
    destination = tmp_path / "memory"
    if changed:
        with pytest.raises(ValueError, match="container changed"):
            collector.collect(destination, "sha256:synthetic", "expected")
        assert not json.loads((destination / "status.json").read_text())["complete"]
    else:
        collector.collect(destination, "sha256:synthetic", "expected")
        samples = [
            json.loads(line) for line in (destination / "samples.jsonl").read_text().splitlines()
        ]
        assert len(samples) == 31
        assert samples[0]["elapsed_seconds"] == 0
        assert samples[-1]["elapsed_seconds"] == 1800
        assert {sample["rss_mib"] for sample in samples} == {128}
        assert json.loads((destination / "status.json").read_text())["complete"]
