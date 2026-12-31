"""One explicitly approved staging-only pause/restoration; never targets production."""

import json
import subprocess
from datetime import UTC, datetime

from control_diagnostics import run_control
from lease_observer import GCLOUD

PROJECT = "qtr-jarvis-stage"
NAME = "research-stage-notebook"
ZONE = "us-central1-a"


def metadata():
    p = run_control(
        [
            GCLOUD,
            "compute",
            "instances",
            "describe",
            NAME,
            f"--project={PROJECT}",
            f"--zone={ZONE}",
            "--format=json(id,status)",
        ],
        timeout=30,
        check=True,
    )
    return json.loads(p.stdout)


def validate(marker, current):
    if not (
        marker.get("project") == PROJECT
        and marker.get("name") == NAME
        and marker.get("prior_status") == "RUNNING"
        and str(current["id"]) == str(marker["identity"])
    ):
        raise ValueError(
            "staging notebook identity/prior-state mismatch; no operation permitted"
        )


def action(verb):
    if verb not in ("stop", "start"):
        raise ValueError("only one scoped stop/restoration is permitted")
    return run_control(
        [
            GCLOUD,
            "compute",
            "instances",
            verb,
            NAME,
            f"--project={PROJECT}",
            f"--zone={ZONE}",
            "--quiet",
        ],
        timeout=240 if verb == "start" else 300,
        check=True,
    )


def pause(baseline, marker_path, authorized):
    if marker_path.exists():
        raise ValueError("pause marker already exists; no repeat stop")
    if authorized is not True or baseline["project"] != PROJECT:
        raise ValueError("explicit staging pause authority required")
    expected = next(x["identity"] for x in baseline["instances"] if x["name"] == NAME)
    current = metadata()
    marker = {
        "project": PROJECT,
        "name": NAME,
        "identity": expected,
        "prior_status": "RUNNING",
        "pause_requested_at": datetime.now(UTC).isoformat(),
        "stop_requested": True,
    }
    validate(marker, current)
    if current["status"] != "RUNNING":
        raise ValueError("staging prior status changed before pause")
    marker_path.write_text(json.dumps(marker, indent=2) + "\n")
    action("stop")
    current = metadata()
    validate(marker, current)
    if current["status"] != "TERMINATED":
        raise ValueError("staging source stop is unverified")
    marker["paused_verified_at"] = datetime.now(UTC).isoformat()
    marker_path.write_text(json.dumps(marker, indent=2) + "\n")
    return marker


def restore(marker, result_path):
    current = metadata()
    validate(marker, current)
    if marker.get("stop_requested") is not True:
        raise ValueError("no task pause to restore")
    if current["status"] == "RUNNING" and not marker.get("paused_verified_at"):
        raise ValueError(
            "stop outcome uncertain; manual readback required before claiming restoration"
        )
    control_error = None
    if current["status"] == "TERMINATED":
        try:
            action("start")
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            control_error = {
                "kind": type(error).__name__,
                "returncode": getattr(error, "returncode", None),
                "automatic_retry": False,
                "diagnostics": "control-failures-private.jsonl",
            }
        # A command response is not server state. Read once; never repeat start.
        current = metadata()
        validate(marker, current)
    if current["status"] != "RUNNING":
        raise ValueError(
            "staging source restoration is unverified; manual readback required"
        )
    result = dict(
        marker,
        restored_status="RUNNING",
        restored_verified_at=datetime.now(UTC).isoformat(),
        start_control_error=control_error,
    )
    result_path.write_text(json.dumps(result, indent=2) + "\n")
    return result
