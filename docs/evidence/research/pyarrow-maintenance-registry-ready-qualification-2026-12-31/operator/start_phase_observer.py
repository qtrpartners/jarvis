import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

root = Path("/Users/josh/jarvis-maintenance-recovery-readiness-20261231")
phase, run_id = sys.argv[1:3]
assert phase in ("integration", "recovery") and run_id.isdigit()
folder = root / ("phase-a" if phase == "integration" else "phase-b")
approval = json.loads((root / "owner-execution-approval.json").read_text())
assert approval["approved_source_head"] == "0dc2add9297d33dc7592ef503f8e4f2dcbcd204d"
assert approval["new_execution_lease_authorized"] is True
assert str(approval[phase + "_run"]) == run_id
cutoff = datetime.fromisoformat(approval["phase_start_cutoff"].replace("Z", "+00:00"))
(folder / "observer.pid").write_text(str(os.getpid()) + "\n")
print(
    json.dumps(
        {
            "observer": "waiting for actual first job step",
            "phase": phase,
            "run_id": run_id,
            "mutations_before_job_start": False,
        }
    ),
    flush=True,
)
while datetime.now(UTC) < cutoff:
    p = subprocess.run(
        ["gh", "api", f"repos/qtrpartners/jarvis/actions/runs/{run_id}/jobs"],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    jobs = json.loads(p.stdout)["jobs"]
    assert len(jobs) <= 1
    stamps = [
        s["started_at"] for j in jobs for s in j.get("steps", []) if s.get("started_at")
    ]
    if stamps:
        started = min(datetime.fromisoformat(x.replace("Z", "+00:00")) for x in stamps)
        deadline = started + timedelta(minutes=45 if phase == "integration" else 180)
        if started >= cutoff:
            subprocess.run(
                ["gh", "run", "cancel", run_id, "--repo", "qtrpartners/jarvis"],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            raise SystemExit(
                "Actual job start exceeds the approved cutoff; no new cloud phase"
            )
        record = {
            "actual_job_step_started_at": started.isoformat(),
            "phase_deadline": deadline.isoformat(),
            "run_id": run_id,
            "phase": phase,
            "queue_time_excluded": True,
        }
        (folder / "observer-start.json").write_text(json.dumps(record, indent=2) + "\n")
        print(json.dumps(record), flush=True)
        args = [
            sys.executable,
            str(root / "lease_observer.py"),
            "observe",
            "--directory",
            str(folder),
            "--phase",
            phase,
            "--run-id",
            run_id,
            "--deadline",
            deadline.isoformat(),
            "--owner-approved-lease",
            approval["lease_review"],
        ]
        os.execv(sys.executable, args)
    if any(j["status"] == "completed" for j in jobs):
        raise SystemExit("job ended without any execution steps; inspect actual run")
    time.sleep(5)
subprocess.run(
    ["gh", "run", "cancel", run_id, "--repo", "qtrpartners/jarvis"],
    capture_output=True,
    text=True,
    timeout=30,
    check=False,
)
raise SystemExit(
    "lease start cutoff reached; own dispatch cancellation requested; no new start"
)
