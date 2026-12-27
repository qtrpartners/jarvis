import importlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from jobs.common.analysis import AnalysisPolicy
from jobs.common.data_access.models import DataAccessError
from jobs.common.point_in_time.fixture import DAY
from jobs.common.point_in_time.models import TemporalError
from jobs.common.research.api import prepare
from jobs.common.research.models import ResearchRequest
from jobs.common.research.project import source_contract
from jobs.common.research.runner import evaluate
from tests.test_point_in_time.conftest import replace_snapshot

IMAGE = "sha256:" + "a" * 64


def test_original_corrections_holidays_and_historical_universe(study):
    project, _ = study
    request = prepare(project, DAY, image_digest=IMAGE)
    pins = {p.role: p for p in request.inputs}
    assert pins["prices"].snapshot_id == "prices_v1"
    assert pins["universe"].snapshot_id == "members_original"
    assert pins["universe"].partition.isoformat() == "2026-11-27"
    assert pins["history_universe"].partition.isoformat() == "2026-11-25"
    assert request.point_in_time.session("XTEST", pins["history"].partition).closes_at.hour == 18
    receipt = {}
    assert evaluate(request, project, source_contract(project), temporal_receipt=receipt) == {
        "mean_close": 70,
        "historical_members": 2,
        "split_adjusted_history_a": 100,
    }
    assert len(receipt["memberships"]) == 2 and receipt["corporate_actions"] == 4
    assert receipt["operations"] == ["split_adjustment_v1:history"]
    later = datetime(2026, 12, 1, 13, tzinfo=UTC)
    restated = prepare(project, DAY, image_digest=IMAGE, known_at=later, mode="restatement")
    assert (
        next(p for p in restated.inputs if p.role == "prices").source_revision
        == "prices_correction"
    )
    assert evaluate(restated, project, source_contract(project))["mean_close"] == 72
    original = prepare(
        project,
        DAY,
        image_digest=IMAGE,
        known_at=later,
        mode="restatement",
        selections={"prices": {"snapshot_id": "prices_v1", "source_revision": "prices_original"}},
    )
    assert evaluate(original, project, source_contract(project))["mean_close"] == 70
    with pytest.raises(TemporalError, match="restatement"):
        prepare(project, DAY, image_digest=IMAGE, known_at=later)
    with pytest.raises(DataAccessError):
        prepare(
            project,
            DAY,
            image_digest=IMAGE,
            selections={
                "prices": {"snapshot_id": "prices_v2", "source_revision": "prices_correction"}
            },
        )
    with pytest.raises(DataAccessError, match="correction revision"):
        prepare(
            project,
            DAY,
            image_digest=IMAGE,
            selections={
                "prices": {"snapshot_id": "prices_v1", "source_revision": "wrong_revision"}
            },
        )


@pytest.mark.parametrize(
    "fault",
    [
        "future_observation",
        "after_early_close",
        "future_member",
        "overlap",
        "calendar_gap",
        "calendar_version",
        "ambiguous_action_version",
        "missing_delisting_cash",
        "future_announcement",
        "pre_adjusted",
    ],
)
def test_semantic_leakage_rejected_before_research_function(study, monkeypatch, fault):
    project, env = study

    def change(rows):
        if fault == "future_observation":
            rows[0]["observed_at"] = datetime(2026, 11, 30, 21, 1, tzinfo=UTC)
        elif fault == "after_early_close":
            rows[0]["observed_at"] = datetime(2026, 11, 27, 19, tzinfo=UTC)
        elif fault == "future_member":
            rows[0]["instrument_id"] = "PERM_C"
        elif fault == "overlap":
            duplicate = dict(rows[0])
            duplicate["valid_from"] += timedelta(days=1)
            rows.append(duplicate)
        elif fault == "calendar_gap":
            rows.pop(1)
        elif fault == "calendar_version":
            rows[0]["calendar_version"] = "unknown_revision"
        elif fault == "ambiguous_action_version":
            duplicate = dict(rows[0])
            duplicate["action_version"] = 2
            duplicate["action_id"] = rows[0]["action_id"]
            rows.append(duplicate)
        elif fault == "missing_delisting_cash":
            next(r for r in rows if r["kind"] == "cash_delisting")["cash_amount"] = None
        elif fault == "future_announcement":
            rows[0]["announced_at"] = datetime(2026, 12, 1, tzinfo=UTC)

    if fault == "pre_adjusted":
        policy = json.loads(env["RP_ANALYSIS_CONFIG"])
        policy["catalog"]["prices"]["adjustments"] = "point_in_time_adjusted"
        env["RP_ANALYSIS_CONFIG"] = json.dumps(policy)
        monkeypatch.setenv("RP_ANALYSIS_CONFIG", env["RP_ANALYSIS_CONFIG"])
    elif fault in ("calendar_gap", "calendar_version"):
        replace_snapshot(env, "sessions", "calendar_v1", change)
    elif fault in ("overlap",):
        replace_snapshot(env, "universe", "members_original", change)
    elif fault in ("ambiguous_action_version", "missing_delisting_cash", "future_announcement"):
        replace_snapshot(env, "actions", "actions_v1", change)
    elif fault == "after_early_close":
        replace_snapshot(env, "prices", "history_v1", change)
    else:
        replace_snapshot(env, "prices", "prices_v1", change)
    original = importlib.import_module
    entered = []

    def import_module(name, *args, **kwargs):
        if name == "rp_pit.study":
            entered.append(name)
        return original(name, *args, **kwargs)

    monkeypatch.setattr(importlib, "import_module", import_module)
    with pytest.raises((DataAccessError, ValidationError, ValueError)):
        request = prepare(project, DAY, image_digest=IMAGE)
        evaluate(request, project, source_contract(project))
    assert not entered


def test_wrong_environment_policy_revision_and_future_decision_rejected(study, monkeypatch):
    project, env = study
    request = prepare(project, DAY, image_digest=IMAGE)
    raw = request.model_dump(mode="json")
    raw["environment"] = "stage"
    with pytest.raises(DataAccessError, match="environment"):
        evaluate(ResearchRequest.model_validate(raw), project, source_contract(project))
    raw = request.model_dump(mode="json")
    raw["point_in_time"]["policy_hash"] = "0" * 64
    with pytest.raises(TemporalError, match="policy"):
        evaluate(ResearchRequest.model_validate(raw), project, source_contract(project))
    with pytest.raises((ValidationError, TemporalError)):
        prepare(
            project,
            DAY,
            image_digest=IMAGE,
            known_at=datetime.now(UTC) + timedelta(days=1),
            mode="restatement",
        )
    policy = json.loads(env["RP_ANALYSIS_CONFIG"])
    policy["temporal_policy"]["datasets"]["prices"]["owner"] = "different_owner"
    with pytest.raises(ValidationError):
        AnalysisPolicy.model_validate(policy)


def test_detached_harness_publishes_temporal_evidence_and_rejects_bad_window(study, tmp_path):
    project, env = study
    request = prepare(project, DAY, image_digest=IMAGE)
    build = tmp_path / "build.json"
    build.write_text(source_contract(project).model_dump_json())
    worker = (
        os.environ
        | env
        | {
            "RP_RESEARCH_REQUEST": request.model_dump_json(),
            "RP_IMAGE_DIGEST": IMAGE,
            "RP_RESOURCE_CLASS": "medium",
            "RP_RESEARCH_PROJECT_ROOT": str(project),
            "RP_RESEARCH_BUILD_FILE": str(build),
            "RP_RESEARCH_PLATFORM_LOCK": str(project / "environment/uv.lock"),
            "RP_ANALYSIS_MODE": "governed",
        }
    )
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "jobs.common.resources",
            "exec",
            "research",
            "--date",
            str(DAY),
            "--run-id",
            request.run_id,
        ],
        env=worker,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    path = Path(env["RP_LOCAL_ROOT"]) / "artifacts/research" / request.run_id
    manifest = json.loads((path / "run-manifest.json").read_text())
    assert manifest["point_in_time"]["policy_hash"] == request.point_in_time.policy_hash
    assert manifest["point_in_time"]["tzdata_version"] == "2026.4"
    assert manifest["point_in_time"]["operations"] == ["split_adjustment_v1:history"]
    assert (path / "_SUCCESS").is_file()
    from ctl.research.service import from_manifest

    _, verified = from_manifest(str(path / "run-manifest.json"))
    assert verified.metrics["mean_close"] == 70
    raw = request.model_dump(mode="json")
    raw["point_in_time"]["sessions"][0]["opens_at"] = "2026-11-27T15:30:00Z"
    modified = ResearchRequest.model_validate(raw)
    with pytest.raises(TemporalError, match="session"):
        evaluate(modified, project, source_contract(project))
    import uuid

    raw["run_id"] = uuid.uuid4().hex
    failed = ResearchRequest.model_validate(raw)
    original_marker = (path / "_SUCCESS").read_bytes()
    rejected = subprocess.run(
        [
            sys.executable,
            "-m",
            "jobs.common.resources",
            "exec",
            "research",
            "--date",
            str(DAY),
            "--run-id",
            failed.run_id,
        ],
        env=worker | {"RP_RESEARCH_REQUEST": failed.model_dump_json()},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert rejected.returncode != 0
    assert not (path.parent / failed.run_id / "_SUCCESS").exists()
    assert (path / "_SUCCESS").read_bytes() == original_marker


def test_replay_revalidates_calendar_knowledge_and_committed_input_roles(study):
    project, _ = study
    request = prepare(project, DAY, image_digest=IMAGE)
    raw = request.model_dump(mode="json")
    next(p for p in raw["inputs"] if p["role"] == "session_calendar")["known_at"] = (
        request.known_at.isoformat()
    )
    with pytest.raises(TemporalError, match="calendar information"):
        evaluate(ResearchRequest.model_validate(raw), project, source_contract(project))
    raw = request.model_dump(mode="json")
    raw["corporate_actions_role"] = "history"
    with pytest.raises(DataAccessError, match="committed research project"):
        evaluate(ResearchRequest.model_validate(raw), project, source_contract(project))
    raw = request.model_dump(mode="json")
    next(p for p in raw["inputs"] if p["role"] == "history")["universe_role"] = "universe"
    with pytest.raises(DataAccessError, match="committed research project"):
        evaluate(ResearchRequest.model_validate(raw), project, source_contract(project))


def test_current_membership_cannot_replace_historical_snapshot(study):
    project, _ = study
    with pytest.raises(DataAccessError):
        prepare(
            project,
            DAY,
            image_digest=IMAGE,
            selections={
                "universe": {"snapshot_id": "members_current", "source_revision": "members_current"}
            },
        )


def test_temporal_project_executes_both_notebooks_from_the_same_function(study):
    project, _ = study
    from jobs.common.research.project import check_notebooks, execute_notebooks

    check_notebooks(project)
    execute_notebooks(project)
    check_notebooks(project)
