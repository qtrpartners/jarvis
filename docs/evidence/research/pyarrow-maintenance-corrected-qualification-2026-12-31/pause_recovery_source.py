"""Supervise the source pause independently of the GitHub recovery runner."""

import json
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from lease_observer import run_proof
from staging_pause import pause, restore

root = Path("/Users/josh/jarvis-maintenance-corrected-qualification-20261231")
run_id = sys.argv[1]
assert run_id.isdigit()
folder = root / "phase-b"
approval = json.loads((root / "owner-execution-approval.json").read_text())
assert approval["staging_pause_approved"] is True
run_proof("recovery", run_id)
marker_path = folder / "source-pause.json"
assert not marker_path.exists(), (
    "pause supervisor already armed; do not start a second one"
)
completed = False
try:
    if datetime.now(UTC) >= datetime(2026, 12, 31, 6, tzinfo=UTC):
        raise ValueError("lease start cutoff expired; source pause is not authorized")
    marker = pause(
        json.loads((folder / "baseline.json").read_text()), marker_path, True
    )
    print(
        json.dumps(
            {
                "source_notebook": "TERMINATED",
                "run_id": run_id,
                "ready_for_named_staging_review": True,
            }
        ),
        flush=True,
    )
    abort_at = datetime.fromisoformat(marker["pause_requested_at"]) + timedelta(
        minutes=180
    )
    cleanup_started = None
    while True:
        run = run_proof("recovery", run_id)
        now = datetime.now(UTC)
        expired = now >= abort_at or (
            now >= datetime(2026, 12, 31, 6, tzinfo=UTC) and run["status"] == "waiting"
        )
        if run["status"] == "completed" or expired:
            if expired and run["status"] != "completed":
                subprocess.run(
                    ["gh", "run", "cancel", run_id, "--repo", "qtrpartners/jarvis"],
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
            cleanup_started = cleanup_started or time.monotonic()
            done = folder / "active-resources-absent.json"
            if done.is_file():
                result = json.loads(done.read_text())
                if result["run_id"] == run_id:
                    completed = True
                    break
            if time.monotonic() - cleanup_started >= 1500:
                break
        time.sleep(10)
finally:
    if not completed:
        subprocess.run(
            ["gh", "run", "cancel", run_id, "--repo", "qtrpartners/jarvis"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    if marker_path.is_file():
        result = restore(
            json.loads(marker_path.read_text()), folder / "source-restored.json"
        )
        print(
            json.dumps(
                {
                    "source_notebook_restored": result["restored_status"],
                    "task_resource_absence_verified": completed,
                    "qualification_claimed": False,
                }
            ),
            flush=True,
        )
