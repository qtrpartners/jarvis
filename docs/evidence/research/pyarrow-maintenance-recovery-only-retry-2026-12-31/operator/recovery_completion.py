"""Reject a recovery claim unless trusted qualification, cleanup and source chronology agree."""

import json
from datetime import datetime, timedelta

from qualification_controller import MERGE, ROOT


def stamp(value):
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.utcoffset() is None:
        raise ValueError("Explicit timestamp timezone required")
    return result


def validate(
    value,
    qualification,
    cleanup,
    paused,
    restored,
    started,
    intent,
    supervisor_error=False,
):
    if supervisor_error:
        raise ValueError("Source supervisor uncertainty blocks qualification")
    run = str(value["recovery_run"])
    if not (
        value.get("new_execution_lease_authorized") is True
        and qualification.get("trusted_qualification_validation") == "pass"
        and str(qualification.get("run")) == run
        and qualification.get("harness") == MERGE
        and str(cleanup.get("run_id")) == run
        and cleanup.get("repeated_absence_observation_window_seconds", 0) >= 180
        and str(paused.get("identity")) == str(value["source_notebook_identity"])
        and restored.get("identity") == paused.get("identity")
        and restored.get("restored_status") == "RUNNING"
        and str(started.get("run_id")) == run
        and intent.get("source_pause_verified_at") == paused["paused_verified_at"]
        and stamp(intent["requested_at"]) >= stamp(paused["paused_verified_at"])
        and stamp(paused["paused_verified_at"])
        <= stamp(started["actual_job_step_started_at"]) + timedelta(seconds=1)
        and stamp(restored["restored_verified_at"])
        >= stamp(cleanup["readback_completed_at"])
    ):
        raise ValueError(
            "Recovery qualification, cleanup or source pause/restoration chronology differs from the lease"
        )
    return {
        "run_id": run,
        "result": "pass",
        "harness": MERGE,
        "source_pause_preceded_dispatch": True,
        "source_restored_after_independent_cleanup": True,
    }


def main(root=ROOT):
    def read(path):
        return json.loads(path.read_text())

    folder = root / "phase-b"
    result = validate(
        read(root / "owner-execution-approval.json"),
        read(folder / "qualification-verified.json"),
        read(folder / "active-resources-absent.json"),
        read(folder / "source-pause.json"),
        read(folder / "source-restored.json"),
        read(folder / "observer-start.json"),
        read(folder / "dispatch-intent.json"),
        (folder / "pause-supervisor-error.json").exists(),
    )
    (folder / "operator-qualification.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )
    print(json.dumps(result))


if __name__ == "__main__":
    main()
