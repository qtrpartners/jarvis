"""Configure only the approved stopped task guest; never starts it."""

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

from lease_guard import require_owner
from prepare_guest import PRL, ROOT, call, readback


def main():
    plan = require_owner(ROOT)
    readback(plan, "pre-controls-readback")
    call([PRL, "set", plan["vm_uuid"], "--cpus", "2", "--memsize", "4096"], "set-resources", 30)
    readback(plan, "post-resources-readback")
    flags = [
        "--shf-host",
        "off",
        "--shf-host-defined",
        "off",
        "--shf-guest",
        "off",
        "--shared-profile",
        "off",
        "--sh-app-host-to-guest",
        "off",
        "--sh-app-guest-to-host",
        "off",
        "--smart-mount",
        "off",
        "--smart-mount-removable-drives",
        "off",
        "--smart-mount-dvd-drives",
        "off",
        "--smart-mount-network-shares",
        "off",
        "--shared-clipboard",
        "off",
        "--shared-cloud",
        "off",
        "--share-host-location",
        "off",
        "--auto-share-camera",
        "off",
        "--auto-share-smart-card",
        "off",
    ]
    call([PRL, "set", plan["vm_uuid"], *flags], "disable-sharing", 45)
    readback(plan, "post-sharing-readback")
    call(
        [
            PRL,
            "set",
            plan["vm_uuid"],
            "--autostart",
            "off",
            "--autostop",
            "stop",
            "--on-window-close",
            "stop",
            "--startup-view",
            "window",
        ],
        "set-start-stop-controls",
        30,
    )
    fields = readback(plan, "pre-disk-readback")
    original = json.loads((ROOT / "private-pre-disk-readback-stdout.txt").read_text())[0]
    checks = {
        "cpu_count": original["Hardware"]["cpu"]["cpus"] == 2,
        "memory": original["Hardware"]["memory"]["size"] == "4096Mb",
        "CPU_automatic_sizing_off": original["Hardware"]["cpu"]["auto"] == "off",
        "memory_automatic_sizing_off": original["Hardware"]["memory"]["auto"] == "off",
        "host_location_off": original["Advanced"]["Share host location"] == "off",
        "camera_automatic_sharing_off": original["USB and Bluetooth"]["Automatic sharing cameras"]
        == "off",
        "host_folders_off": original["Host Shared Folders"]["enabled"] is False,
        "host_defined_sharing_off": original["Host defined sharing"].lower() == "off",
        "shared_profile_off": original["Shared Profile"]["enabled"] is False,
        "host_apps_off": original["Shared Applications"]["Host-to-guest apps sharing"] == "off",
        "guest_apps_off": original["Shared Applications"]["Guest-to-host apps sharing"] == "off",
        "smart_mount_off": original["SmartMount"]["enabled"] is False,
        "clipboard_off": original["Miscellaneous Sharing"]["Shared clipboard mode"] == "off",
        "cloud_off": original["Miscellaneous Sharing"]["Shared cloud"] == "off",
        "shared_NAT_network": original["Hardware"]["net0"]["type"] == "shared",
        "automatic_start_off": original["Startup and Shutdown"]["Autostart"] == "off",
        "stopped": original["State"] == "stopped",
    }
    (ROOT / "pre-disk-isolation-controls.json").write_text(
        json.dumps(
            {"vm_uuid": plan["vm_uuid"], "checks": checks, "all_pass": all(checks.values())},
            indent=2,
        )
        + "\n"
    )
    if not all(checks.values()):
        raise RuntimeError("GuestControlsNotVerified")
    if any(k.startswith("hdd") for k in original["Hardware"]):
        raise RuntimeError("TaskGuestAlreadyHasDisk")
    if shutil.disk_usage("/Users/josh").free < plan["minimum_host_free_reserve_bytes"]:
        raise RuntimeError("HostReserveLost")
    with (ROOT / "one-task-disk-add.json").open("x") as f:
        json.dump(
            {"at": datetime.now(UTC).isoformat(), "logical_size_MiB": 65536, "plain_sparse": True},
            f,
        )
    call(
        [
            PRL,
            "set",
            plan["vm_uuid"],
            "--device-add",
            "hdd",
            "--type",
            "plain",
            "--size",
            "65536",
            "--alloc-policy",
            "sparse",
        ],
        "add-sparse-disk",
        90,
    )
    readback(plan, "post-disk-readback")
    home = Path(fields["home"])
    allocated = sum(
        p.stat().st_blocks * 512 for p in home.rglob("*") if p.is_file() and not p.is_symlink()
    )
    receipt = {
        "vm_uuid": plan["vm_uuid"],
        "controls": checks,
        "VM_bundle_allocated_bytes": allocated,
        "volume_free_bytes": shutil.disk_usage(plan["mountpoint"]).free,
        "host_free_bytes": shutil.disk_usage("/Users/josh").free,
        "VM_booted": False,
        "all_required_controls_verified": True,
        "at": datetime.now(UTC).isoformat(),
    }
    if (
        allocated >= plan["scratch_volume_max_bytes"]
        or receipt["host_free_bytes"] < plan["minimum_host_free_reserve_bytes"]
    ):
        raise RuntimeError("PhysicalAllocationExceedsLease")
    (ROOT / "isolation-verified.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
