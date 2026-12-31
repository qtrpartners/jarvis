"""Bound a staging-only source pause before dispatch; restore on every exit path."""

import argparse
import json
import os
import subprocess
import time
from datetime import UTC, datetime, timedelta

from lease_observer import run_proof
from qualification_controller import (
    ROOT,
    approval,
    require_integration,
    require_main,
    require_registry,
    save,
)
from recovery_dispatch_gate import verify_ready
from staging_pause import metadata, pause, restore, validate


def cancel(run_id):
    subprocess.run(
        ["gh", "run", "cancel", run_id, "--repo", "qtrpartners/jarvis"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def cleanup_complete(folder, run_id):
    path = folder / "active-resources-absent.json"
    return path.is_file() and str(json.loads(path.read_text()).get("run_id")) == run_id


def validate_intent(marker, intent):
    when = datetime.fromisoformat(intent["requested_at"])
    verified = datetime.fromisoformat(marker["paused_verified_at"])
    if (
        intent.get("source_pause_verified_at") != marker["paused_verified_at"]
        or when < verified
    ):
        raise ValueError("The actual dispatch must follow the verified pause")


def supervise(root=ROOT):
    value = approval(root)
    folder = root / "phase-b"
    marker_path = folder / "source-pause.json"
    if (
        value.get("staging_pause_approved") is not True
        or value.get("staging_pause_used") != 0
        or value.get("recovery_dispatches_used") != 0
    ):
        raise ValueError(
            "One fresh unused staging-only pause and recovery authority required"
        )
    if (
        marker_path.exists()
        or (folder / "run.json").exists()
        or (folder / "dispatch-intent.json").exists()
    ):
        raise ValueError("Pause must precede this phase dispatch; no repeated pause")
    require_main()
    require_registry(root, value)
    require_integration(root, value)
    baseline = json.loads((folder / "baseline.json").read_text())
    matches = [
        x for x in baseline["instances"] if x["name"] == "research-stage-notebook"
    ]
    if len(matches) != 1 or str(matches[0]["identity"]) != str(
        value["source_notebook_identity"]
    ):
        raise ValueError("Source notebook baseline differs from the reviewed lease")
    value["staging_pause_used"] = 1
    save(root / "owner-execution-approval.json", value)
    known_run = None
    complete = False
    cancelled = False
    marker = None
    try:
        marker = pause(
            json.loads((folder / "baseline.json").read_text()), marker_path, True
        )
        ready = verify_ready(value, marker, metadata(), datetime.now(UTC))
        save(folder / "pause-ready.json", ready)
        print(
            json.dumps(
                {
                    "source_notebook": "TERMINATED",
                    "ready_for_dispatch": True,
                    "source_pause_verified_at": marker["paused_verified_at"],
                }
            ),
            flush=True,
        )
        requested = datetime.fromisoformat(marker["pause_requested_at"])
        abort_at = requested + timedelta(minutes=180)
        restore_reserve = requested + timedelta(minutes=205)
        dispatch_by = min(
            datetime.now(UTC) + timedelta(minutes=10),
            datetime.fromisoformat(value["phase_start_cutoff"].replace("Z", "+00:00")),
        )
        cleanup_until = None
        while True:
            now = datetime.now(UTC)
            save(
                folder / "pause-supervisor-heartbeat.json",
                {
                    "pid": os.getpid(),
                    "at": now.isoformat(),
                    "source_pause_verified_at": marker["paused_verified_at"],
                },
            )
            run_path = folder / "run.json"
            if known_run is None:
                if not run_path.is_file():
                    if now >= dispatch_by:
                        raise RuntimeError(
                            "No confirmed dispatch within pre-dispatch pause window"
                        )
                    time.sleep(2)
                    continue
                candidate = json.loads(run_path.read_text())
                verified = run_proof("recovery", str(candidate["id"]))
                known_run = str(verified["id"])
                validate_intent(
                    marker, json.loads((folder / "dispatch-intent.json").read_text())
                )
            current = metadata()
            validate(marker, current)
            if current["status"] != "TERMINATED":
                raise ValueError("Source pause continuity lost; no qualification claim")
            run = run_proof("recovery", known_run)
            expired = now >= abort_at or (
                now
                >= datetime.fromisoformat(
                    value["phase_start_cutoff"].replace("Z", "+00:00")
                )
                and run["status"] in ("waiting", "queued", "requested", "pending")
            )
            if run["status"] == "completed" or expired:
                if expired and run["status"] != "completed" and not cancelled:
                    cancel(known_run)
                    cancelled = True
                cleanup_until = cleanup_until or min(
                    now + timedelta(minutes=25), restore_reserve
                )
                if cleanup_complete(folder, known_run):
                    complete = True
                    break
                if now >= cleanup_until:
                    break
            time.sleep(5)
    except BaseException as error:
        save(
            folder / "pause-supervisor-error.json",
            {
                "at": datetime.now(UTC).isoformat(),
                "error": str(error),
                "known_run": known_run,
                "qualification_claimed": False,
            },
        )
        if known_run is not None:
            if not cancelled:
                cancel(known_run)
            if marker is not None:
                until = min(
                    datetime.now(UTC) + timedelta(minutes=25),
                    datetime.fromisoformat(marker["pause_requested_at"])
                    + timedelta(minutes=205),
                )
                while datetime.now(UTC) < until:
                    if cleanup_complete(folder, known_run):
                        complete = True
                        break
                    time.sleep(5)
        raise
    finally:
        if known_run is not None and not complete and not cancelled:
            cancel(known_run)
        if marker_path.is_file():
            result = restore(
                json.loads(marker_path.read_text()), folder / "source-restored.json"
            )
            print(
                json.dumps(
                    {
                        "source_notebook_restored": result["restored_status"],
                        "task_resource_absence_verified": complete,
                        "qualification_claimed": False,
                    }
                ),
                flush=True,
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute-approved", action="store_true", required=True)
    parser.parse_args()
    supervise()


if __name__ == "__main__":
    main()
