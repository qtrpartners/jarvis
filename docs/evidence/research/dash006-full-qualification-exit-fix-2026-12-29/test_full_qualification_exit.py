"""Full-journey completion must agree with the worker's process exit status."""

import json
import sys

import pytest

import execute_candidate as plan

GATES = (
    "qualified_phase",
    "cleanup_verified",
    "snapshot_readiness_verified",
    "resource_cleanup_verified",
)


@pytest.mark.parametrize(
    "missing,value",
    [(None, None)]
    + [(gate, value) for gate in GATES for value in (False, None, 1)],
)
def test_exit_status_requires_all_full_qualification_gates(
    tmp_path, monkeypatch, capsys, missing, value
):
    state = dict.fromkeys(GATES, True)
    if missing is not None:
        if value is None:
            state.pop(missing)
        else:
            state[missing] = value
    # A diagnostic success is deliberately insufficient for a full run.
    if missing is not None:
        state["diagnostic_completed"] = True
    events = []

    class Run:
        def __init__(self, phase):
            assert phase == "macos"
            self.state = state

        def start(self):
            events.append("start")

        def linux(self):
            events.append("full_clients")

        def cleanup(self):
            events.append("cleanup")

        def save(self):
            events.append("save")

    (tmp_path / "candidate-manifest.json").write_text("{}")
    monkeypatch.setattr(plan, "ROOT", tmp_path)
    monkeypatch.setattr(plan, "CandidateRun", Run)
    monkeypatch.setattr(plan, "require_plan", lambda _: None)
    monkeypatch.setattr(sys, "argv", ["execute_candidate.py"])
    code = plan.main()
    assert events == ["start", "full_clients", "cleanup", "save"]
    assert json.loads(capsys.readouterr().out)["completed_at"]
    assert code == (0 if missing is None else 1)


def test_start_failure_still_cleans_and_cannot_be_full_success(
    tmp_path, monkeypatch, capsys
):
    events = []

    class Run:
        def __init__(self, _):
            self.state = dict.fromkeys(GATES, True)

        def start(self):
            raise RuntimeError("SyntheticStartupFailure")

        def linux(self):
            pytest.fail("must not run browsers after failed startup")

        def cleanup(self):
            events.append("cleanup")

        def save(self):
            events.append("save")

    (tmp_path / "candidate-manifest.json").write_text("{}")
    monkeypatch.setattr(plan, "ROOT", tmp_path)
    monkeypatch.setattr(plan, "CandidateRun", Run)
    monkeypatch.setattr(plan, "require_plan", lambda _: None)
    monkeypatch.setattr(sys, "argv", ["execute_candidate.py"])
    assert plan.main() == 1
    assert events == ["cleanup", "save"]
    assert json.loads(capsys.readouterr().out)["error_type"] == "RuntimeError"
