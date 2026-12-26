"""Synthetic packet fixtures never represent real observations or approvals."""

import copy
import json
import sys

from scripts import notebook_pilot_packet as packet
from scripts.notebook_pilot_packet import assemble
from tests.test_scripts.test_notebook_pilot import NOW, fixture


def prepare(tmp_path):
    raw = fixture()
    plan = {
        key: raw[key]
        for key in (
            "project",
            "subject",
            "baseline_image_digest",
            "baseline_configuration_sha256",
            "expected_result_sha256",
            "working_dates",
        )
    }
    plan.update(
        {
            "excluded_working_dates": [],
            "saved_files_sha256": {
                "browser.ipynb": raw["files_sha256"]["jupyter"],
                "browser.py": raw["files_sha256"]["marimo"],
            },
            "operating_reviewer": "Joshua Myers",
            "research_reviewer": "Joshua Myers",
            "reviewer_alias": "joshuamyers22",
        }
    )
    for row in raw["observations"]:
        measurement = {key: value for key, value in row.items() if key != "reviewer"}
        day = row["observed_at"][:10].replace("-", "")
        directory = tmp_path / day
        directory.mkdir()
        (directory / "measurement.json").write_text(
            json.dumps(
                {
                    "kind": "pilot_day",
                    "budget_failures": [],
                    "review_status": "pending",
                    "measurement": measurement,
                }
            )
        )
    drills = [
        {key: value for key, value in row.items() if key != "reviewer"} for row in raw["drills"]
    ]
    return plan, drills


def test_completed_measurements_do_not_approve_themselves(tmp_path):
    plan, drills = prepare(tmp_path)
    status, draft, accepted = assemble(plan, tmp_path, drills, now=NOW)
    assert status["measurements_qualified"] is True
    assert status["accepted"] is False and accepted is None
    assert status["operating_review"] == status["research_review"] == "pending"
    assert all("reviewer" not in row for row in draft["observations"] + draft["drills"])


def test_missing_days_and_preparation_cannot_be_backfilled(tmp_path):
    plan, drills = prepare(tmp_path)
    first = tmp_path / plan["working_dates"][0].replace("-", "") / "measurement.json"
    first.unlink()
    status, _, _ = assemble(plan, tmp_path, drills, now=NOW)
    assert status["missing_dates"] == [plan["working_dates"][0]]
    assert status["accepted"] is False
    another = tmp_path / plan["working_dates"][1].replace("-", "") / "measurement.json"
    preparation = json.loads(another.read_text())
    preparation["kind"] = "preparation"
    first.write_text(json.dumps(preparation))
    status, _, _ = assemble(plan, tmp_path, drills, now=NOW)
    assert not status["measurements_qualified"]
    assert "invalid_or_failed_day:" + plan["working_dates"][0] in status["measurement_blockers"]


def test_explicit_review_binds_the_exact_completed_bundle_and_roles(tmp_path):
    plan, drills = prepare(tmp_path)
    status, _, _ = assemble(plan, tmp_path, drills, now=NOW)
    review = {
        "decision": "accept",
        "bundle_sha256": status["bundle_sha256"],
        "operating_reviewer": "Joshua Myers",
        "research_reviewer": "Joshua Myers",
        "reviewer_alias": "joshuamyers22",
        "reviewed_at": NOW.isoformat(),
    }
    status, _, accepted = assemble(plan, tmp_path, drills, review, now=NOW)
    assert status["accepted"] and accepted is not None
    assert {x["reviewer"] for x in accepted["observations"]} == {"joshuamyers22"}
    stale = copy.deepcopy(review)
    stale["bundle_sha256"] = "0" * 64
    status, _, accepted = assemble(plan, tmp_path, drills, stale, now=NOW)
    assert status["accepted"] is False and accepted is None
    assert status["review_error"] == "invalid_or_stale_acceptance"
    review["reviewed_at"] = "2027-01-05T12:00:00+00:00"
    status, _, accepted = assemble(plan, tmp_path, drills, review, now=NOW)
    assert status["accepted"] is False and accepted is None


def test_refresh_removes_a_stale_accepted_artifact(tmp_path, monkeypatch, capsys):
    observations = tmp_path / "observations"
    observations.mkdir()
    plan, drills = prepare(observations)
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(plan))
    drill_path = tmp_path / "drills.json"
    drill_path.write_text(json.dumps(drills))
    output = tmp_path / "review"
    output.mkdir()
    stale = output / "accepted-evidence.json"
    stale.write_text('{"synthetic_stale_artifact": true}')
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "packet",
            "--plan",
            str(plan_path),
            "--observations",
            str(observations),
            "--drills",
            str(drill_path),
            "--output",
            str(output),
        ],
    )
    packet.main()
    assert json.loads(capsys.readouterr().out)["accepted"] is False
    assert not stale.exists()
