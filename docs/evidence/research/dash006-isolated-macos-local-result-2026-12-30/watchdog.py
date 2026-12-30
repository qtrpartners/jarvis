"""Stop only the approved guest at its deadline; never starts or deletes a VM."""

import json
import math
import subprocess
import time
from pathlib import Path

from lease_guard import own_vm, require_owner

ROOT = Path(__file__).resolve().parent
PRL = "/usr/local/bin/prlctl"


def readback(plan):
    result = subprocess.run(
        [PRL, "list", "-i", "-j", plan["vm_uuid"]],
        capture_output=True,
        text=True,
        check=True,
        timeout=20,
    )
    return own_vm(plan, json.loads(result.stdout))


def main():
    plan = require_owner(ROOT)
    runtime = json.loads((ROOT / "runtime.json").read_text())
    if runtime["vm_uuid"] != plan["vm_uuid"]:
        raise RuntimeError("ForeignRuntime")
    start = runtime["started_at_epoch"]
    deadline = runtime["work_deadline_epoch"]
    if any(
        type(value) not in (int, float) or not math.isfinite(value)
        for value in [start, deadline]
    ):
        raise RuntimeError("InvalidRuntimeClock")
    if deadline <= start or deadline > start + plan["maximum_guest_work_seconds"]:
        raise RuntimeError("RuntimeExceedsApprovedLease")
    if time.time() < runtime["work_deadline_epoch"]:
        return
    fields = readback(plan)
    state = str(fields.get("state", fields.get("status", ""))).lower()
    if state not in {"stopped", "powered off"}:
        try:
            subprocess.run(
                [PRL, "stop", plan["vm_uuid"], "--noforce"],
                capture_output=True,
                check=True,
                timeout=30,
            )
        except (subprocess.SubprocessError, OSError):
            # Recheck identity before the approved forced stop of only this guest.
            readback(plan)
            subprocess.run(
                [PRL, "stop", plan["vm_uuid"], "--kill"],
                capture_output=True,
                check=True,
                timeout=25,
            )
    fields = readback(plan)
    state = str(fields.get("state", fields.get("status", ""))).lower()
    if state not in {"stopped", "powered off"}:
        raise RuntimeError("GuestStopNotVerified")
    (ROOT / "watchdog-stop.json").write_text(
        json.dumps(
            {"VM_uuid": plan["vm_uuid"], "stopped": True, "at_epoch": time.time()}
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
