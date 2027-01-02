"""Native staging of an owner-bound disposable disk, with no clone execution.

The caller must obtain helper/disk descriptions by fresh authenticated provider
GETs using the frozen lease. This capsule additionally checks the attachment,
kernel device, clean filesystem and the exact prior inventory before any write.
It has no original-resource repair or journal replay operation.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import stat
import subprocess
from pathlib import Path

from scripts import cold_host_inventory as inventory
from scripts import cold_host_masks as masks
from scripts import maintenance_copy_boot as boot
from scripts import maintenance_copy_contract as contract


def prove_attachment(prefix, role, helper, disk, identity):
    from scripts.maintenance_copy_application import prefix_valid

    prefix_valid(prefix)
    contract.validate_identity(identity, role)
    name = prefix + "-" + role
    if (
        identity["copy_name"] != name
        or helper.get("name") != prefix + "-helper"
        or not re.fullmatch(r"[1-9][0-9]{0,19}", str(helper.get("id", "")))
        or helper.get("status") != "RUNNING"
        or str(helper["id"]) == identity["source_vm_id"]
        or disk.get("name") != name
        or str(disk.get("id")) != identity["copy_disk_id"]
        or str(disk.get("sourceDiskId")) != identity["source_disk_id"]
        or str(disk.get("sizeGb")) != str(identity["source_size_GiB"])
    ):
        raise ValueError("Fresh helper and exact independently owned disk clone required")
    suffix = "/zones/us-central1-a/instances/" + prefix + "-helper"
    if len(disk.get("users", [])) != 1 or not disk["users"][0].endswith(suffix):
        raise ValueError("Disposable copy must be attached only to the new helper")
    rows = [d for d in helper.get("disks", []) if d.get("deviceName") == "copy-" + role]
    if (
        len(rows) != 1
        or rows[0].get("boot")
        or rows[0].get("mode") != "READ_WRITE"
        or rows[0].get("autoDelete", False)
        or not rows[0].get("source", "").endswith("/disks/" + name)
    ):
        raise ValueError("Exact nonboot disposable helper attachment required")
    return "/dev/disk/by-id/google-copy-" + role


def clean_header(raw, expected_uuid):
    fields = dict(line.split(":", 1) for line in raw.splitlines() if ":" in line)
    fields = {k.strip(): v.strip() for k, v in fields.items()}
    if (
        fields.get("Filesystem state") != "clean"
        or "needs_recovery" in fields.get("Filesystem features", "").split()
        or fields.get("Filesystem UUID") != expected_uuid
    ):
        raise ValueError("Clean measured filesystem required; no replay/repair is allowed")


def execute_command(args):
    value = subprocess.run(args, capture_output=True, text=True, timeout=30, check=False)
    masked_read = (
        args[:1] == ["systemctl"] and "is-enabled" in args and value.stdout.strip() == "masked"
    )
    if value.returncode and not (value.returncode == 1 and masked_read):
        raise RuntimeError("Bounded offline command failed; no retry or boot authority")
    if len(value.stdout) + len(value.stderr) > 2 * 1024**2:
        raise ValueError("Offline command output exceeds bound")
    return value.stdout


def stage(
    request,
    helper,
    disk,
    source_files,
    source_hashes,
    *,
    command=execute_command,
    mount_base,
    postgres_archive=None,
):
    """One role, one RW transition. All failure exits keep the copy unbootable."""
    role, prefix, identity = request["role"], request["prefix"], request["identity"]
    if request.get("action") not in {"inspect", "stage"}:
        raise ValueError("Exact inert inspect or stage action required")
    device = prove_attachment(prefix, role, helper, disk, identity)
    target = Path(mount_base) / role
    target.mkdir(mode=0o700, parents=True, exist_ok=False)
    mounted = False
    try:
        for unit in ("docker.service", "docker.socket", "containerd.service"):
            if command(
                ["systemctl", "show", unit, "--property=ActiveState", "--value"]
            ).strip() not in {"inactive", "failed"}:
                raise ValueError("Helper's old container daemons must remain inactive")
        command(["blockdev", "--setro", device])
        if command(["blockdev", "--getro", device]).strip() != "1":
            raise ValueError("Kernel read-only state required before inspection")
        layout = json.loads(
            command(["lsblk", "--json", "--output", "PATH,TYPE,FSTYPE,MOUNTPOINT", device])
        )
        nodes = []

        def visit(rows):
            for row in rows:
                nodes.append(row)
                visit(row.get("children", []))

        visit(layout["blockdevices"])
        roots = [n for n in nodes if n.get("fstype") == "ext4"]
        if len(roots) != 1 or any(n.get("mountpoint") for n in nodes):
            raise ValueError("One unmounted ext4 filesystem on the reviewed alias required")
        filesystem = roots[0]["path"]
        if not re.fullmatch(r"/dev/(?:sd[a-z]+[0-9]*|nvme[0-9]+n[0-9]+(?:p[0-9]+)?)", filesystem):
            raise ValueError("A kernel disk/partition path is required")
        clean_header(command(["dumpe2fs", "-h", filesystem]), identity["filesystem_uuid"])
        command(
            ["mount", "-t", "ext4", "-o", "ro,noload,nodev,nosuid,noexec", filesystem, str(target)]
        )
        mounted = True
        record = {"inventory": inventory.inventory(target, role), "preimages": masks.plan(target)}
        binding = hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
        if binding != request["inventory_sha256"] or binding != identity["source_review_sha256"]:
            raise ValueError("Prior inventory/preimage binding changed; no write is allowed")
        profile = boot.boot_surface(target)
        preserved = contract.retained_files(target, role, request["compose_hashes"])
        if request["action"] == "inspect":
            return {
                "review_binding_sha256": binding,
                "boot_profile": profile,
                "configuration_hashes": preserved,
                "clone_writes_performed": False,
            }
        command(["umount", str(target)])
        mounted = False
        command(["blockdev", "--setrw", device])
        if command(["blockdev", "--getro", device]).strip() != "0":
            raise ValueError("New-copy write mode is not established")
        command(
            ["mount", "-t", "ext4", "-o", "rw,noload,nodev,nosuid,noexec", filesystem, str(target)]
        )
        mounted = True
        result = boot.stage_copy(
            target,
            role,
            identity,
            request["compose_hashes"],
            binding,
            secrets.token_hex(16),
            source_files,
            source_hashes,
        )
        if role == "control":
            if postgres_archive is None:
                raise ValueError("Control requires the prefetched immutable database fixture")
            source = Path(postgres_archive)
            info = source.lstat()
            if (
                source.is_symlink()
                or not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1
                or not 0 < info.st_size <= 1024**3
            ):
                raise ValueError("One bounded regular fixture archive required")
            fixture_dir = target / "opt/jarvis-copy-rehearsal/fixtures"
            fixture_dir.mkdir(mode=0o700)
            hasher = hashlib.sha256()
            with source.open("rb") as src, (fixture_dir / "postgres.tar").open("xb") as dst:
                for block in iter(lambda: src.read(1024**2), b""):
                    dst.write(block)
                    hasher.update(block)
                dst.flush()
                os.fsync(dst.fileno())
            if hasher.hexdigest() != request.get("postgres_tar_sha256"):
                raise ValueError("Prefetched database archive hash differs")
            result["postgres_tar_sha256"] = hasher.hexdigest()
        for unit in masks.MASKS:
            if (
                command(["systemctl", "--root=" + str(target), "is-enabled", unit]).strip()
                != "masked"
            ):
                raise ValueError("Native systemd inhibition readback failed")
        complete = {
            "role": role,
            "contract_sha256": result["offline_contract"]["contract_sha256"],
            "source_sha256": source_hashes,
            "postgres_tar_sha256": result.get("postgres_tar_sha256"),
            "original_changes_authorized": False,
        }
        boot.write_owned(
            target,
            "var/lib/jarvis-copy-rehearsal/offline-complete.json",
            json.dumps(complete, sort_keys=True).encode(),
        )
        result["offline_receipt_sha256"] = contract.digest(complete)
        command(["sync", "--file-system", str(target)])
        return result
    finally:
        # A failed unmount must not skip the kernel read-only attempt. Neither
        # failure grants detach/boot; the operator must verify both independently.
        try:
            if mounted:
                command(["umount", str(target)])
                mounted = False
        finally:
            command(["blockdev", "--setro", device])
        if command(["blockdev", "--getro", device]).strip() != "1":
            raise ValueError("Final kernel read-only state is not established")
        if not mounted:
            target.rmdir()
