"""Read-only absence check for the exact cancelled run with no executed steps."""

import json
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

from lease_observer import GCLOUD, discover, run_proof, snapshot
from qualification_controller import gh, save
from staging_pause import metadata

ROOT = Path(__file__).resolve().parent
RUN = 52907930195
FOLDER = ROOT / "phase-b"


def observe():
    baseline = json.loads((FOLDER / "baseline.json").read_text())
    started = time.monotonic()
    observations = []
    while True:
        run = run_proof("recovery", str(RUN))
        assert run["status"] == "completed" and run["conclusion"] == "cancelled"
        jobs = gh(f"repos/qtrpartners/jarvis/actions/runs/{RUN}/jobs?filter=all&per_page=100")
        assert jobs["total_count"] == 1 and len(jobs["jobs"]) == 1
        job = jobs["jobs"][0]
        assert job["status"] == "completed" and job["conclusion"] == "cancelled"
        assert job.get("steps") == []
        # Missing logs never become empty logs. Exact completed job metadata proves
        # there were no steps/credentials/clone commands in this cancelled run.
        current = snapshot()
        found = discover(baseline, current, {}, "recovery", str(RUN))
        assert not found, "A matching new drill resource needs ownership review"
        pending = []
        for instance in sorted({x["name"] for x in baseline["sql"] + current["sql"]}):
            values = json.loads(subprocess.check_output([
                GCLOUD, "sql", "operations", "list", f"--instance={instance}",
                "--project=qtr-jarvis-stage",
                "--filter=operationType=CLONE AND status!=DONE",
                "--format=json(name,status,operationType,targetId)",
            ], text=True, timeout=90))
            assert isinstance(values, list)
            pending.extend(values)
        assert not pending, "Pending clone operation needs readback"
        source = metadata()
        assert source == {"id": "1655388099525320374", "status": "RUNNING"}
        elapsed = time.monotonic() - started
        item = {
            "observed_at": datetime.now(UTC).isoformat(),
            "elapsed_monotonic_seconds": round(elapsed, 3),
            "matching_task_resources": 0,
            "pending_known_instance_clone_operations": 0,
            "source_same_identity_running": True,
            "run_has_no_executed_steps": True,
        }
        observations.append(item)
        save(FOLDER / "post-cancellation-absence-observations.json", observations)
        print(json.dumps(item), flush=True)
        if elapsed >= 180 and len(observations) >= 2:
            save(FOLDER / "post-cancellation-absence-verified.json", {
                "run_id": RUN,
                "read_only": True,
                "method": "completed cancelled job has zero steps; inventory and scoped SQL-operation readbacks, never missing-log inference",
                "repeated_absence_observation_window_seconds": round(elapsed, 3),
                "observation_window_is_server_cleanup_duration": False,
                "observation_count": len(observations),
                "readback_completed_at": datetime.now(UTC).isoformat(),
                "source_same_identity_running": True,
                "physical_restore_qualified": False,
            })
            return
        time.sleep(30)


if __name__ == "__main__":
    observe()
