"""Assemble actual pilot measurements; human acceptance is a separate input."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

if __package__:
    from scripts.notebook_pilot import Evidence, evaluate
else:
    from notebook_pilot import Evidence, evaluate


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def assemble(
    plan: dict,
    observations: Path,
    drills: list[dict],
    review: dict | None = None,
    *,
    now: datetime | None = None,
) -> tuple[dict, dict, dict | None]:
    now = now or datetime.now(UTC)
    missing = []
    measurements = []
    errors = []
    for day in plan["working_dates"]:
        path = observations / day.replace("-", "") / "measurement.json"
        if not path.exists():
            missing.append(day)
            continue
        report = json.loads(path.read_text())
        if report.get("kind") != "pilot_day" or report.get("budget_failures"):
            errors.append("invalid_or_failed_day:" + day)
            continue
        measurement = report["measurement"]
        if (
            datetime.fromisoformat(measurement["observed_at"]).astimezone(UTC).date().isoformat()
            != day
        ):
            errors.append("observation_date_mismatch:" + day)
            continue
        if "reviewer" in measurement:
            errors.append("unexpected_review_claim:" + day)
            continue
        measurements.append(measurement)
    draft = {
        "schema_version": 1,
        "project": plan["project"],
        "subject": plan["subject"],
        "baseline_image_digest": plan["baseline_image_digest"],
        "baseline_configuration_sha256": plan["baseline_configuration_sha256"],
        "rollback_image_digest": plan["subject"]["image_digest"],
        "rollback_configuration_sha256": plan["subject"]["configuration_sha256"],
        "expected_result_sha256": plan["expected_result_sha256"],
        "files_sha256": {
            "jupyter": plan["saved_files_sha256"]["browser.ipynb"],
            "marimo": plan["saved_files_sha256"]["browser.py"],
        },
        "working_dates": plan["working_dates"],
        "excluded_working_dates": plan["excluded_working_dates"],
        "observations": measurements,
        "drills": drills,
    }
    digest = hashlib.sha256(canonical(draft)).hexdigest()
    # A literal placeholder permits in-memory schema/measurement validation.
    # It is never written as a reviewer or treated as human acceptance.
    provisional = {
        **draft,
        "observations": [{**item, "reviewer": "unreviewed"} for item in measurements],
        "drills": [{**item, "reviewer": "unreviewed"} for item in drills],
    }
    try:
        checks = evaluate(Evidence.model_validate_json(canonical(provisional)), now=now)
        blockers = checks["blockers"]
    except ValueError:
        blockers = ["evidence_schema_invalid"]
    blockers = sorted(set(blockers + errors))
    qualified = not missing and not blockers
    status = {
        "schema_version": 1,
        "bundle_sha256": digest,
        "actual_observation_days": len(measurements),
        "missing_dates": missing,
        "measurement_blockers": blockers,
        "measurements_qualified": qualified,
        "operating_review": "pending",
        "research_review": "pending",
        "accepted": False,
    }
    accepted = None
    if review is not None:
        try:
            timestamp = datetime.fromisoformat(review["reviewed_at"])
            if (
                not qualified
                or timestamp.tzinfo is None
                or timestamp > now
                or timestamp < max(datetime.fromisoformat(x["observed_at"]) for x in measurements)
                or review["decision"] != "accept"
                or review["bundle_sha256"] != digest
                or review["operating_reviewer"] != plan["operating_reviewer"]
                or review["research_reviewer"] != plan["research_reviewer"]
                or review["reviewer_alias"] != plan["reviewer_alias"]
            ):
                raise ValueError("review does not accept this actual completed evidence")
            accepted = {
                **draft,
                "observations": [
                    {**item, "reviewer": review["reviewer_alias"]} for item in measurements
                ],
                "drills": [{**item, "reviewer": review["reviewer_alias"]} for item in drills],
            }
            if not evaluate(Evidence.model_validate_json(canonical(accepted)), now=now)[
                "qualified"
            ]:
                raise ValueError("review cannot waive a measurement gate")
            status.update(
                {
                    "accepted": True,
                    "operating_review": "accepted",
                    "research_review": "accepted",
                    "reviewed_at": review["reviewed_at"],
                }
            )
        except (KeyError, TypeError, ValueError):
            status["review_error"] = "invalid_or_stale_acceptance"
            accepted = None
    return status, draft, accepted


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--observations", type=Path, required=True)
    parser.add_argument("--drills", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--review", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    plan = json.loads(args.plan.read_text())
    review = json.loads(args.review.read_text()) if args.review else None
    status, draft, accepted = assemble(
        plan, args.observations, json.loads(args.drills.read_text()), review
    )
    args.output.mkdir(mode=0o700, parents=True, exist_ok=True)
    digest = status["bundle_sha256"]
    (args.output / ("bundle-" + digest + ".json")).write_text(json.dumps(draft, indent=2) + "\n")
    (args.output / "status.json").write_text(json.dumps(status, indent=2) + "\n")
    request = {
        "decision": "pending",
        "bundle_sha256": digest,
        "operating_reviewer": plan["operating_reviewer"],
        "research_reviewer": plan["research_reviewer"],
        "reviewer_alias": plan["reviewer_alias"],
        "reviewed_at": None,
    }
    request_path = args.output / ("review-request-" + digest + ".json")
    if not request_path.exists():
        request_path.write_text(json.dumps(request, indent=2) + "\n")
    if accepted is not None:
        (args.output / "accepted-evidence.json").write_text(json.dumps(accepted, indent=2) + "\n")
    else:
        (args.output / "accepted-evidence.json").unlink(missing_ok=True)
    text = (
        "# JPR-030 acceptance review\n\n"
        f"Actual measured dates: {status['actual_observation_days']}/5.\n\n"
        f"Missing dates: {', '.join(status['missing_dates']) or 'none'}.\n\n"
        f"Measurement blockers: {', '.join(status['measurement_blockers']) or 'none'}.\n\n"
        f"Operating reviewer: {plan['operating_reviewer']}. "
        f"Research reviewer: {plan['research_reviewer']}.\n\n"
        "Review status: "
        f"{'accepted' if status['accepted'] else 'pending explicit human acceptance'}.\n\n"
        "Read the exact bundle and retained failed attempts before recording a decision. "
        "A pending template, scheduled collection or a passing schema is not sign-off.\n"
    )
    (args.output / "REVIEW.md").write_text(text)
    print(json.dumps(status, sort_keys=True))


if __name__ == "__main__":
    main()
