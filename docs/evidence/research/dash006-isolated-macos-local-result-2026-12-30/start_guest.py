"""One approved first boot with a fixed deadline; no automatic retry."""

import json
import time
from datetime import UTC, datetime

from lease_guard import require_owner
from prepare_guest import PRL, ROOT, call, readback


def main():
    plan = require_owner(ROOT)
    proof = json.loads((ROOT / "isolation-verified.json").read_text())
    if (
        proof.get("vm_uuid") != plan["vm_uuid"]
        or proof.get("all_required_controls_verified") is not True
        or proof.get("final_preboot_readback_passed") is not True
    ):
        raise RuntimeError("FinalIsolationProofRequired")
    observer = json.loads((ROOT / "observer-status.json").read_text())
    if (
        observer.get("vm_uuid") != plan["vm_uuid"]
        or observer.get("state") != "stopped"
        or not 0 <= time.time() - observer["checked_at_epoch"] <= 90
    ):
        raise RuntimeError("FreshIndependentObserverProofRequired")
    readback(plan, "immediate-before-first-boot")
    now = time.time()
    runtime = {
        "vm_uuid": plan["vm_uuid"],
        "started_at_epoch": now,
        "work_deadline_epoch": now + plan["maximum_guest_work_seconds"],
        "first_boot_requested_at": datetime.now(UTC).isoformat(),
        "GCP_starts": 0,
        "automatic_retry": False,
    }
    with (ROOT / "runtime.json").open("x") as file:
        json.dump(runtime, file, indent=2)
        file.write("\n")
    print(json.dumps(runtime), flush=True)
    call([PRL, "start", plan["vm_uuid"]], "first-boot", plan["maximum_guest_work_seconds"] - 30)
    (ROOT / "first-boot-command-result.json").write_text(
        json.dumps(
            {
                "command_exit": 0,
                "at": datetime.now(UTC).isoformat(),
                "installation_complete": False,
                "GCP_starts": 0,
            },
            indent=2,
        )
        + "\n"
    )
    print("First boot command returned successfully; inspect actual installation state separately.")


if __name__ == "__main__":
    main()
