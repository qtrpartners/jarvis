import json
from datetime import datetime, timezone

import pytest

import diagnostic_policy as policy
import monitor
from test_diagnostic_policy import PLAN


@pytest.mark.parametrize("gap_at", [None, 5])
def test_monitor_requires_ten_spaced_absent_samples_and_resets_on_read_gap(
    monkeypatch, tmp_path, gap_at
):
    monkeypatch.setattr(monitor, "__file__", str(tmp_path / "monitor.py"))
    monkeypatch.setattr(policy, "verify_frozen", lambda p: None)
    (tmp_path / "plan-private.json").write_text(json.dumps(PLAN))
    (tmp_path / "phase-intent.json").write_text(
        json.dumps(
            {
                "plan_sha256": policy.sha(PLAN),
                "started_at": datetime.now(timezone.utc).isoformat(),
            }
        )
    )
    (tmp_path / "FORWARD-CLOSED.json").write_text("{}")
    monkeypatch.setattr(monitor.time, "sleep", lambda n: None)
    ticks = iter(range(0, 10000, 61))
    monkeypatch.setattr(monitor.time, "monotonic", lambda: next(ticks))
    calls = []

    def observe(p, ledger, **kwargs):
        calls.append(len(calls))
        if len(calls) == gap_at:
            raise TimeoutError("read gap")
        return {
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "new_namespace": {"vm/small": None},
            "mutations": 0,
        }

    monkeypatch.setattr(monitor.diagnostic_guard, "observe", observe)
    assert monitor.main() == 0
    result = json.loads((tmp_path / "monitor/RESULT.json").read_text())
    assert result["streak"] == 10 and result["old_acceptance_unresolved"] is True
    assert (
        result["full_cleanup_certainty_claimed"] is False and result["mutations"] == 0
    )
    assert len(calls) == (10 if gap_at is None else 15)
    assert (tmp_path / "FORWARD-FAILURE.json").exists() == (gap_at is not None)
