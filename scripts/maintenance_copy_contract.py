"""Preserve a reviewed disposable original-host copy before its first boot.

Cloud identity and mount ownership must be verified by the lease executor. This
module never grants original-disk write or boot authority. File bytes remain in
the private guest; only hashes, modes and ownership cross the boundary.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path

from scripts import cold_host_inventory as inventory
from scripts import cold_host_masks as masks

ROLES = ("control", "feed", "notebook")
CONTRACT = "var/lib/jarvis-copy-rehearsal/contract.json"
SHA = re.compile(r"[0-9a-f]{64}")


def digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def validate_identity(value: dict, role: str) -> None:
    if role not in ROLES or value.get("role") != role:
        raise ValueError("Exact reviewed copy role required")
    if set(value) != {
        "role",
        "source_disk_id",
        "copy_disk_id",
        "source_vm_id",
        "copy_name",
        "source_size_GiB",
        "source_review_sha256",
        "filesystem_uuid",
    }:
        raise ValueError("Unexpected copy identity fields")
    for key in ("source_disk_id", "copy_disk_id", "source_vm_id"):
        if not isinstance(value[key], str) or not re.fullmatch(r"[1-9][0-9]{0,19}", value[key]):
            raise ValueError("Provider-assigned numeric identities required")
    if value["source_disk_id"] == value["copy_disk_id"]:
        raise ValueError("An original disk is never a disposable copy")
    if not re.fullmatch(r"jarvis-forward-[a-z0-9]{8}-" + role, value["copy_name"]):
        raise ValueError("Exact new qualification copy name required")
    if type(value["source_size_GiB"]) is not int or not 1 <= value["source_size_GiB"] <= 2048:
        raise ValueError("Reviewed disk size required")
    if not SHA.fullmatch(value["source_review_sha256"]):
        raise ValueError("Original inventory review binding required")
    if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", value["filesystem_uuid"]):
        raise ValueError("Measured copy filesystem identity required")


def fingerprint(root: Path, relative: str, *, required: bool = True) -> dict:
    """Read bounded regular bytes without returning environment/configuration values."""
    if not re.fullmatch(
        r"(?:etc/fstab|opt/research/(?:control|feed|notebook)/(?:runtime\.env|\.env\.(?:tag|previous-tag)|compose/(?:[A-Za-z0-9_.-]+\.ya?ml|airflow_api_bootstrap\.py|heartbeat-fixture\.py)))",
        relative,
    ):
        raise ValueError("Hash-only configuration path is outside the allowlist")
    current = root
    for part in Path(relative).parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("Configuration links require a separate explicit review")
    path = inventory.confined(root, relative)
    if not path.exists() and not path.is_symlink():
        if required:
            raise ValueError("Required retained configuration is absent")
        return {"kind": "absent"}
    if path.is_symlink() or not path.is_file():
        raise ValueError("Retained configuration must be a confined regular file")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > 2 * 1024**2:
            raise ValueError("Retained configuration type/size is unsupported")
        raw = os.read(fd, 2 * 1024**2 + 1)
        after = os.fstat(fd)
        if len(raw) != before.st_size or (before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        ):
            raise ValueError("Retained configuration changed while hashing")
        return {
            "kind": "file",
            "sha256": hashlib.sha256(raw).hexdigest(),
            "mode": stat.S_IMODE(before.st_mode),
            "uid": before.st_uid,
            "gid": before.st_gid,
        }
    finally:
        os.close(fd)


def retained_files(root: Path, role: str, compose_hashes: dict[str, str]) -> dict:
    if role not in ROLES or not compose_hashes or len(compose_hashes) > 16:
        raise ValueError("Bounded retained Compose inventory required")
    base = f"opt/research/{role}/"
    result = {
        base + "runtime.env": fingerprint(root, base + "runtime.env"),
        base + ".env.tag": fingerprint(root, base + ".env.tag"),
        base + ".env.previous-tag": fingerprint(root, base + ".env.previous-tag", required=False),
        "etc/fstab": fingerprint(root, "etc/fstab"),
    }
    for name, expected in compose_hashes.items():
        if not re.fullmatch(
            r"(?:[A-Za-z0-9_.-]+\.ya?ml|airflow_api_bootstrap\.py|heartbeat-fixture\.py)", name
        ) or not SHA.fullmatch(expected):
            raise ValueError("Exact retained Compose name/hash required")
        path = base + "compose/" + name
        result[path] = fingerprint(root, path)
        if result[path]["sha256"] != expected:
            raise ValueError("Retained Compose differs from the prior inspected copy")
    return result


def verify_preservation(root: Path, contract: dict) -> dict:
    for path, expected in contract["preserved_files"].items():
        if fingerprint(root, path, required=expected["kind"] != "absent") != expected:
            raise ValueError("Retained configuration/mode/ownership drift")
    units = root.resolve(strict=True) / "etc/systemd/system"
    if units.resolve(strict=True) != units or not units.is_dir():
        raise ValueError("Expected real unit directory")
    if any(
        masks.snapshot(units / name) != {"kind": "link", "target": "/dev/null"}
        for name in masks.MASKS
    ):
        raise ValueError("All ten original units must remain masked")
    transaction = contract["mask_transaction"]
    journal = root / "var/lib/jarvis-cold-repair" / transaction
    record = json.loads((journal / "journal.json").read_text())
    if (
        record.get("result") != "masked"
        or record.get("token") != transaction
        or record.get("preimages") != contract["original_unit_preimages"]
        or set(record.get("applied", [])) != set(masks.MASKS)
    ):
        raise ValueError("Complete original preimage journal required")
    for name, expected in contract["original_unit_preimages"]["units"].items():
        if expected["kind"] == "file":
            backup = journal / name
            if (
                backup.is_symlink()
                or not backup.is_file()
                or hashlib.sha256(backup.read_bytes()).hexdigest() != expected["sha256"]
            ):
                raise ValueError("Preserved original unit preimage drift")
    return {
        "preserved_files_sha256": digest(contract["preserved_files"]),
        "preserved_files": len(contract["preserved_files"]),
        "all10masked": True,
        "environment_values_exported": False,
    }


def prepare_copy(
    root: Path,
    role: str,
    identity: dict,
    compose_hashes: dict,
    reviewed_inventory_sha256: str,
    token: str,
) -> dict:
    root = root.resolve(strict=True)
    if root == Path("/"):
        raise ValueError("Offline preparation requires an inert disposable root")
    validate_identity(identity, role)
    before = inventory.inventory(root, role)
    preimages = masks.plan(root)
    binding = hashlib.sha256(
        json.dumps({"inventory": before, "preimages": preimages}, sort_keys=True).encode()
    ).hexdigest()
    if binding != reviewed_inventory_sha256 or binding != identity["source_review_sha256"]:
        raise ValueError("Exact prior all-role inventory review required before copy writes")
    preserved = retained_files(root, role, compose_hashes)
    parent = root / "var/lib/jarvis-copy-rehearsal"
    if parent.exists() or parent.is_symlink():
        raise FileExistsError("Copy preparation is single-use")
    for relative in ("var", "var/lib"):
        path = root / relative
        if path.is_symlink() or not path.is_dir():
            raise ValueError("Private contract parent must be a real inert directory")
    parent.mkdir(mode=0o700)
    contract = {
        "schema_version": 1,
        "kind": "disposable-original-copy",
        "identity": identity,
        "role": role,
        "preserved_files": preserved,
        "original_unit_preimages": preimages,
        "mask_transaction": token,
        "original_changes_authorized": False,
        "boot_qualified": False,
        "original_configuration_used_for_activation": False,
    }
    path = root / CONTRACT
    with path.open("x") as stream:
        json.dump(contract, stream, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    path.chmod(0o600)
    masks.sync_directory(parent)
    masks.apply(root, preimages, token)
    verified = verify_preservation(root, contract)
    return {
        "role": role,
        "contract_sha256": digest(contract),
        "identity_sha256": digest(identity),
        "offline_preservation": verified,
        "all_original_units_masked": True,
        "copy_boot_or_application_activation_performed": False,
        "original_changes_authorized": False,
    }
