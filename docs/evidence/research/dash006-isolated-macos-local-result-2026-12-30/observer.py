"""Temporary task observer: read exact guest identity and apply the approved stop."""

import json
import time
from pathlib import Path

import watchdog
from lease_guard import require_owner

ROOT = Path(__file__).resolve().parent


def main():
    plan = require_owner(ROOT)
    fields = watchdog.readback(plan)
    state = str(fields.get("state", fields.get("status", ""))).lower()
    value = {
        "vm_uuid": plan["vm_uuid"],
        "checked_at_epoch": time.time(),
        "state": state,
    }
    (ROOT / "observer-status.json").write_text(json.dumps(value, indent=2) + "\n")
    if (ROOT / "runtime.json").exists():
        watchdog.main()


if __name__ == "__main__":
    main()
