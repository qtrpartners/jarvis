"""Create only the approved stopped guest after restore verification; never boots."""

import json
import os
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from lease_guard import own_vm, require_owner

ROOT = Path(__file__).resolve().parent
PRL = "/usr/local/bin/prlctl"


def validate_metadata(plan, metadata):
    if metadata.get("OS") not in {"15.1", "15.1.0"} or metadata.get("build") != "24B83":
        raise RuntimeError("WrongLocalRestoreSubject")
    if (
        metadata.get("hardwareModelSupported") is not True
        or metadata.get("restoreImageSupported") is not True
    ):
        raise RuntimeError("UnsupportedLocalRestore")
    cpu = metadata.get("minimumCPUCount")
    memory = metadata.get("minimumMemoryBytes")
    if type(cpu) is not int or not 0 < cpu <= plan["guest_cpu_count"]:
        raise RuntimeError("RestoreCPUExceedsLease")
    if type(memory) is not int or not 0 < memory <= plan["guest_memory_MiB"] * 1024**2:
        raise RuntimeError("RestoreMemoryExceedsLease")


def call(args, name, timeout=60):
    out = subprocess.run(args, capture_output=True, timeout=timeout, check=False)
    (ROOT / ("private-" + name + "-stdout.txt")).write_bytes(out.stdout)
    (ROOT / ("private-" + name + "-stderr.txt")).write_bytes(out.stderr)
    if out.returncode:
        raise RuntimeError(name + "Failed:" + str(out.returncode))
    return out.stdout


def readback(plan, label):
    value = json.loads(call([PRL, "list", "-i", "-j", plan["vm_uuid"]], label, 25))
    fields = own_vm(plan, value)
    if str(fields.get("state", fields.get("status", ""))).lower() not in {
        "stopped",
        "powered off",
    }:
        raise RuntimeError("GuestMustRemainStoppedBeforeIsolationVerification")
    return fields


def main():
    plan = require_owner(ROOT)
    mount = Path(plan["mountpoint"])
    if not os.path.ismount(mount):
        raise RuntimeError("TaskVolumeNotMounted")
    result = json.loads((ROOT / "restore-download-result.json").read_text())
    if (
        result.get("verified") is not True
        or result.get("sha256") != plan["image"]["sha256sum"]
    ):
        raise RuntimeError("VerifiedRestoreRequired")
    image = mount / "UniversalMac_15.1_24B83_Restore.ipsw"
    if image.stat().st_size != plan["image"]["filesize"]:
        raise RuntimeError("RestoreSizeChanged")
    if shutil.disk_usage("/Users/josh").free < plan["minimum_host_free_reserve_bytes"]:
        raise RuntimeError("HostReserveLost")
    metadata = json.loads(
        call(
            [str(ROOT / "restore-metadata-executed"), str(image)],
            "local-restore-metadata",
            60,
        )
    )
    (ROOT / "local-restore-metadata.json").write_text(
        json.dumps(metadata, indent=2) + "\n"
    )
    validate_metadata(plan, metadata)
    rows = json.loads(call([PRL, "list", "-a", "-j"], "pre-create-list", 25))
    if not isinstance(rows, list):
        raise TypeError("UnexpectedRegisteredVMReadback")
    for row in rows:
        if plan["vm_uuid"].lower() in json.dumps(row).lower() or plan[
            "vm_name"
        ] in json.dumps(row):
            raise RuntimeError("TaskVMAlreadyRegistered")
    with (ROOT / "one-VM-shell-create.json").open("x") as file:
        json.dump(
            {
                "at": datetime.now(UTC).isoformat(),
                "vm_uuid": plan["vm_uuid"],
                "VM_start": False,
            },
            file,
        )
    call(
        [
            PRL,
            "create",
            plan["vm_name"],
            "-o",
            "macos",
            "--no-hdd",
            "--restore-image",
            str(image),
            "--dst",
            plan["vm_parent"],
            "--uuid",
            plan["vm_uuid"],
        ],
        "create-task-shell",
        120,
    )
    fields = readback(plan, "created-shell-readback")
    (ROOT / "stopped-VM-shell.json").write_text(
        json.dumps(
            {
                "vm_uuid": plan["vm_uuid"],
                "name": plan["vm_name"],
                "home": fields.get("home"),
                "stopped": True,
                "created_at": datetime.now(UTC).isoformat(),
                "GCP_starts": 0,
            },
            indent=2,
        )
        + "\n"
    )
    print("Exact approved VM shell created and verified stopped; no boot attempted.")


if __name__ == "__main__":
    main()
