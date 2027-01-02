"""Native Linux, inert-clone inventory and mask rehearsal; never boot clone code."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import subprocess
from pathlib import Path

from scripts import cold_host_inventory as reader
from scripts import cold_host_masks as masks


def command(args):
    return subprocess.check_output(args, text=True, timeout=30)


def collect_or_rehearse(role, action, reviewed_inventory_sha256=None):
    if role not in reader.ROLES or action not in {"inventory", "rehearse"}:
        raise ValueError("Reviewed role/action required")
    for unit in ("docker.service", "docker.socket", "containerd.service"):
        value = subprocess.run(
            ["systemctl", "is-active", "--quiet", unit],
            capture_output=True,
            timeout=15,
            check=False,
        )
        if value.returncode not in (3, 4):
            raise ValueError("Container daemon must be positively inactive")
    device = "/dev/disk/by-id/google-cold-" + role
    subprocess.run(["blockdev", "--setro", device], check=True, capture_output=True, timeout=15)
    if command(["blockdev", "--getro", device]).strip() != "1":
        raise ValueError("Kernel read-only state not established")
    layout = json.loads(
        command(["lsblk", "--json", "--output", "PATH,TYPE,FSTYPE,MOUNTPOINT", device])
    )
    nodes = []

    def visit(items):
        for item in items:
            nodes.append(item)
            visit(item.get("children", []))

    visit(layout["blockdevices"])
    roots = [x for x in nodes if x.get("fstype") == "ext4"]
    if len(roots) != 1 or any(x.get("mountpoint") for x in nodes):
        raise ValueError("One unmounted ext4 filesystem required")
    target = Path("/run/jarvis-cold-rehearsal") / role
    target.mkdir(parents=True, mode=0o700, exist_ok=False)
    mounted = False
    try:
        subprocess.run(
            [
                "mount",
                "-t",
                "ext4",
                "-o",
                "ro,noload,nodev,nosuid,noexec",
                roots[0]["path"],
                str(target),
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )
        mounted = True
        inventory = reader.inventory(target, role)
        preimages = masks.plan(target)
        binding = hashlib.sha256(
            json.dumps({"inventory": inventory, "preimages": preimages}, sort_keys=True).encode()
        ).hexdigest()
        if action == "inventory":
            return {
                "inventory": inventory,
                "preimages": preimages,
                "review_binding_sha256": binding,
                "clone_writes_performed": False,
            }
        if (
            not re.fullmatch(r"[0-9a-f]{64}", reviewed_inventory_sha256 or "")
            or reviewed_inventory_sha256 != binding
        ):
            raise ValueError("Exact prior inert-copy inventory review required before writes")
        subprocess.run(["umount", str(target)], check=True, capture_output=True, timeout=30)
        mounted = False
        # No journal replay/repair is authorized. Refuse an unclean copy before
        # enabling writes, rather than silently repairing its filesystem.
        header = command(["dumpe2fs", "-h", roots[0]["path"]])
        fields = {
            k.strip(): v.strip()
            for line in header.splitlines()
            if ":" in line
            for k, v in [line.split(":", 1)]
        }
        if (
            fields.get("Filesystem state") != "clean"
            or "needs_recovery" in fields.get("Filesystem features", "").split()
        ):
            raise ValueError("Inert copy is not clean; no filesystem repair/replay allowed")
        subprocess.run(["blockdev", "--setrw", device], check=True, capture_output=True, timeout=15)
        if command(["blockdev", "--getro", device]).strip() != "0":
            raise ValueError("Owned-copy write mode not established")
        subprocess.run(
            [
                "mount",
                "-t",
                "ext4",
                "-o",
                "rw,noload,nodev,nosuid,noexec",
                roots[0]["path"],
                str(target),
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )
        mounted = True
        token = secrets.token_hex(16)
        inhibited = masks.apply(target, preimages, token)
        for unit in masks.MASKS:
            state = subprocess.run(
                ["systemctl", "--root=" + str(target), "is-enabled", unit],
                text=True,
                capture_output=True,
                timeout=15,
                check=False,
            )
            if state.stdout.strip() != "masked":
                raise ValueError("Native systemd inhibition readback failed")
        restored = masks.restore_inert_copy_for_comparison(target, token)
        if reader.inventory(target, role) != inventory:
            raise ValueError("Inventory changed beyond the reviewed mask transaction")
        # Leave even the disposable copy inhibited after the restoration proof.
        final_inhibition = masks.apply(target, preimages, secrets.token_hex(16))
        return {
            "role": role,
            "review_binding_sha256": binding,
            "mask_rehearsal": inhibited,
            "native_systemd_masks_verified": True,
            "inert_restore_comparison": restored,
            "inventory_matches_after_comparison": True,
            "final_disposition": final_inhibition,
            "clone_code_executed": False,
            "production_write_authorized": False,
            "boot_qualified": False,
        }
    finally:
        if mounted:
            subprocess.run(["umount", str(target)], check=True, capture_output=True, timeout=30)
        subprocess.run(["blockdev", "--setro", device], check=True, capture_output=True, timeout=15)
        target.rmdir()
