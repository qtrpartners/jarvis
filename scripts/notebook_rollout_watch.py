"""Local handoff after real pilot observations and hash-specific human review.

This watcher never collects a pilot day, writes a review decision, approves a
release, or deploys a runtime. It resumes the same authorized local conversation
so that review and rollout proceed with their existing gates.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from datetime import UTC, date, datetime
from pathlib import Path

EXPECTED_DATES = ("2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31", "2027-01-04")


def action_for(status: dict, *, today: date, queued_bundle: str | None) -> str:
    if today < date.fromisoformat(EXPECTED_DATES[-1]):
        return "awaiting_pilot_dates"
    if (
        status.get("actual_observation_days") != 5
        or status.get("missing_dates")
        or status.get("measurement_blockers")
        or status.get("measurements_qualified") is not True
    ):
        return "awaiting_qualified_measurements"
    digest = status.get("bundle_sha256", "")
    if not re.fullmatch("[0-9a-f]{64}", digest):
        raise ValueError("qualified packet requires its exact evidence hash")
    if status.get("accepted") is True and (
        status.get("operating_review") != "accepted"
        or status.get("research_review") != "accepted"
        or not status.get("reviewed_at")
    ):
        raise ValueError("both real role acceptances and their timestamp are required")
    if digest == queued_bundle:
        return "handoff_already_queued"
    return (
        "rollout_after_acceptance"
        if status.get("accepted") is True
        else "obtain_review_then_rollout"
    )


def run(plan_path: Path) -> dict:
    plan = json.loads(plan_path.read_text())
    pilot_path = Path(plan["pilot_plan"])
    if hashlib.sha256(pilot_path.read_bytes()).hexdigest() != plan["pilot_plan_sha256"]:
        raise ValueError("frozen pilot plan changed")
    pilot = json.loads(pilot_path.read_text())
    if tuple(pilot["working_dates"]) != EXPECTED_DATES:
        raise ValueError("approved pilot dates differ")
    frozen = Path(pilot["frozen_runner"])
    for name, digest in {**pilot["runner_sha256"], **pilot["workflow_sha256"]}.items():
        if hashlib.sha256((frozen / name).read_bytes()).hexdigest() != digest:
            raise ValueError("frozen pilot workflow changed")
    root = plan_path.parent
    state_path = root / "state.json"
    previous = json.loads(state_path.read_text()) if state_path.exists() else {}
    today = datetime.now(UTC).date()
    if today < date.fromisoformat(EXPECTED_DATES[-1]):
        report = {"state": "awaiting_pilot_dates", "observed_at": datetime.now(UTC).isoformat()}
    else:
        packet = Path(plan["packet"])
        command = [
            plan["python"],
            str(frozen / "notebook_pilot_packet.py"),
            "--plan",
            str(pilot_path),
            "--observations",
            plan["observations"],
            "--drills",
            plan["drills"],
            "--output",
            str(packet),
        ]
        if (packet / "review.json").exists():
            command += ["--review", str(packet / "review.json")]
        result = subprocess.run(command, capture_output=True, text=True, timeout=75)
        if result.returncode:
            raise RuntimeError("frozen pilot packet did not validate")
        status = json.loads(result.stdout)
        action = action_for(status, today=today, queued_bundle=previous.get("queued_bundle"))
        report = {
            "state": action,
            "observed_at": datetime.now(UTC).isoformat(),
            "actual_observation_days": status["actual_observation_days"],
            "accepted": status["accepted"],
            "bundle_sha256": status["bundle_sha256"],
        }
        if action in ("obtain_review_then_rollout", "rollout_after_acceptance"):
            message = (
                "Resume the Jarvis task already authorized in this conversation. "
                "The frozen JPR-030 "
                "packet has five qualified real observation days. Read "
                + str(packet / "REVIEW.md")
                + " and status.json; exact bundle SHA256 is "
                + status["bundle_sha256"]
                + ". "
                "If operating/research acceptance is pending, obtain Joshua Myers's explicit "
                "hash-specific acceptance in both assigned roles "
                "and use the frozen packet validator. "
                "Never invent acceptance or waive failed/missing measurements. Only after real "
                "acceptance, complete the authorized shared-runtime rollout and normal GCP "
                "tracking/lineage qualification, following PRODUCTION_PLAN.md and the handoff at "
                + plan["handoff"]
                + ". Verify fresh exact-source CI, digest/signatures, migration "
                "compatibility and normal protected staging approval. Deploy one accepted provider "
                "runtime across its notebook/control/batch roles using the supported integrated "
                "transaction, and prove the normal Airflow/job-harness/MLflow/catalog workflow. "
                "An accepted pilot is not approval of an unspecified future image or production "
                "promotion. Keep changes concrete/reviewable and request required exact-run "
                "GitHub approval when ready. Continue this same task through completion."
            )
            queued = subprocess.run(
                [
                    plan["codex"],
                    "queue",
                    "--thread",
                    plan["thread_id"],
                    "--message",
                    message,
                    "--resume",
                ],
                capture_output=True,
                text=True,
                timeout=90,
            )
            (root / "queue.stdout.log").write_text(queued.stdout)
            (root / "queue.stderr.log").write_text(queued.stderr)
            if queued.returncode:
                raise RuntimeError("local conversation handoff failed")
            report["queued_bundle"] = status["bundle_sha256"]
            report["queued_at"] = datetime.now(UTC).isoformat()
            report["state"] = "review_and_rollout_handoff_queued"
    if previous.get("queued_bundle") and "queued_bundle" not in report:
        report.update({k: previous[k] for k in ("queued_bundle", "queued_at") if k in previous})
    temporary = state_path.with_suffix(".new")
    temporary.write_text(json.dumps(report, indent=2) + "\n")
    temporary.replace(state_path)
    return report


def main() -> None:
    import os

    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(run(args.plan), sort_keys=True))
    except Exception as error:
        print(json.dumps({"state": "blocked", "error_type": type(error).__name__}))
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
