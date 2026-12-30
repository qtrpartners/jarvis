"""Stop/unregister only this task guest, remove its observer, detach its own image."""

import json
import os
import plistlib
import subprocess
import time
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path

from lease_guard import own_vm, require_owner

ROOT = Path(__file__).resolve().parent
PRL = "/usr/local/bin/prlctl"
LABEL = "com.qtrpartners.jarvis.dash006.safari.vm.20261230"
PYTHON = "/Users/josh/Projects/jarvis-research-integrated-acceptance/.venv/bin/python"


def identifier(row):
    fields = {k.lower(): v for k, v in row.items()}
    return str(fields.get("uuid", fields.get("id", ""))).strip("{}").lower()


def main():
    plan = require_owner(ROOT)
    window = json.loads((ROOT / "cleanup-window.json").read_text())
    if window["deadline_epoch"] != window["started_at_epoch"] + plan["cleanup_reservation_seconds"]:
        raise RuntimeError("CleanupWindowScopeChanged")
    remaining_window = window["deadline_epoch"] - time.time()
    if remaining_window <= 0:
        raise RuntimeError("OriginalCleanupReservationExhausted")
    stop_by = time.monotonic() + remaining_window

    def run(args, timeout=25, check=True):
        remaining = stop_by - time.monotonic()
        if remaining <= 0:
            raise RuntimeError("CleanupReservationExhausted")
        return subprocess.run(
            args, capture_output=True, timeout=min(timeout, remaining), check=check
        )

    result = {
        "started_at": datetime.fromtimestamp(window["started_at_epoch"], UTC).isoformat(),
        "vm_uuid": plan["vm_uuid"],
        "GCP_starts": 0,
    }
    rows = json.loads(run([PRL, "list", "-a", "-j"]).stdout)
    matches = [x for x in rows if identifier(x) == plan["vm_uuid"]]
    if len(matches) > 1:
        raise RuntimeError("AmbiguousTaskGuest")
    if matches:

        def readback():
            fields = own_vm(
                plan, json.loads(run([PRL, "list", "-i", "-j", plan["vm_uuid"]]).stdout)
            )
            state = str(fields.get("state", fields.get("status", ""))).lower()
            return fields, state

        fields, state = readback()
        if state not in {"stopped", "powered off"}:
            with suppress(subprocess.SubprocessError, OSError):
                run([PRL, "stop", plan["vm_uuid"], "--noforce"], 30)
            fields, state = readback()
            if state not in {"stopped", "powered off"}:
                run([PRL, "stop", plan["vm_uuid"], "--kill"], 25)
            fields, state = readback()
        if state not in {"stopped", "powered off"}:
            raise RuntimeError("TaskGuestStopNotVerified")
        result["guest_stopped_verified"] = True
        result["retained_guest_home"] = fields.get(
            "home", fields.get("homepath", fields.get("path"))
        )
        run([PRL, "unregister", plan["vm_uuid"]])
    else:
        result["guest_was_registered_at_cleanup"] = False
    rows = json.loads(run([PRL, "list", "-a", "-j"]).stdout)
    if any(identifier(x) == plan["vm_uuid"] for x in rows):
        raise RuntimeError("TaskGuestStillRegistered")
    result["task_guest_unregistered_verified"] = True
    target = Path("/Users/josh/Library/LaunchAgents") / (LABEL + ".plist")
    if target.exists():
        if target.is_symlink():
            raise RuntimeError("ForeignObserverSymlink")
        value = plistlib.loads(target.read_bytes())
        if value.get("Label") != LABEL or value.get("ProgramArguments") != [
            PYTHON,
            str(ROOT / "observer.py"),
        ]:
            raise RuntimeError("ForeignObserverConfiguration")
        run(
            ["/bin/launchctl", "bootout", "gui/" + str(os.getuid()), str(target)],
            20,
            check=False,
        )
        probe = run(
            ["/bin/launchctl", "print", "gui/" + str(os.getuid()) + "/" + LABEL],
            20,
            check=False,
        )
        if probe.returncode != 113:
            raise RuntimeError("TaskObserverAbsenceNotVerified")
        target.unlink()
    result["task_observer_plist_absent"] = not target.exists()
    probe = run(
        ["/bin/launchctl", "print", "gui/" + str(os.getuid()) + "/" + LABEL],
        20,
        check=False,
    )
    if probe.returncode != 113:
        raise RuntimeError("TaskObserverAbsenceNotVerified")
    result["task_observer_unloaded_verified"] = True
    images = plistlib.loads(run(["/usr/bin/hdiutil", "info", "-plist"], 20).stdout).get(
        "images", []
    )
    owned = [
        x
        for x in images
        if Path(x.get("image-path", "/")).resolve() == Path(plan["scratch_image"]).resolve()
    ]
    if len(owned) > 1:
        raise RuntimeError("AmbiguousTaskImage")
    if owned:
        entities = owned[0]["system-entities"]
        if not any(x.get("mount-point") == plan["mountpoint"] for x in entities):
            raise RuntimeError("ForeignTaskImageMount")
        device = entities[0]["dev-entry"]
        if not device.startswith("/dev/disk"):
            raise RuntimeError("UnexpectedTaskImageDevice")
        run(["/usr/bin/hdiutil", "detach", device], 45)
    result["task_volume_unmounted"] = not os.path.ismount(plan["mountpoint"])
    if not result["task_volume_unmounted"]:
        raise RuntimeError("TaskVolumeStillMounted")
    image = Path(plan["scratch_image"])
    result["retained_sparsebundle"] = str(image)
    result["retained_sparsebundle_allocated_bytes"] = sum(
        x.stat().st_blocks * 512 for x in image.rglob("*") if x.is_file() and not x.is_symlink()
    )
    result["completed_at"] = datetime.now(UTC).isoformat()
    result["cleanup_elapsed_seconds"] = time.time() - window["started_at_epoch"]
    (ROOT / "local-cleanup-result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
