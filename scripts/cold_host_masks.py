"""Offline inhibition transaction for an approved inert copy, never a live root.

The cloud operator must first prove the mount is a new owned clone. This module
does not authorize an original-disk write or any host/container start. Restoration
is solely an inert-copy comparison exercise, never production failure cleanup.
"""

from __future__ import annotations

import json
import os
import re
import stat
from pathlib import Path

from scripts.cold_host_inventory import sha

MASKS = (
    "docker.service",
    "docker.socket",
    "containerd.service",
    "jarvis-compose@.service",
    "jarvis-compose@control.service",
    "jarvis-compose@feed.service",
    "jarvis-compose@notebook.service",
    "jarvis-platform-metrics.service",
    "jarvis-platform-metrics.timer",
    "jarvis-notebook-storage.service",
)


def sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def directory(root: Path) -> Path:
    root = root.resolve(strict=True)
    if root == Path("/"):
        raise ValueError("Live root is forbidden")
    path = root / "etc/systemd/system"
    if path.resolve(strict=True) != path or not path.is_dir():
        raise ValueError("Unit directory must be a real directory inside the inert root")
    return path


def snapshot(path: Path) -> dict:
    if path.is_symlink():
        return {"kind": "link", "target": os.readlink(path)}
    if not path.exists():
        return {"kind": "absent"}
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1024**2:
        raise ValueError("Unsupported unit preimage")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        current = os.fstat(fd)
        if (current.st_ino, current.st_dev, current.st_size) != (
            info.st_ino,
            info.st_dev,
            info.st_size,
        ):
            raise ValueError("Unit changed while reading")
        raw = os.read(fd, 1024**2 + 1)
        if len(raw) != info.st_size:
            raise ValueError("Unit changed while reading")
    finally:
        os.close(fd)
    return {
        "kind": "file",
        "sha256": sha(raw),
        "mode": stat.S_IMODE(info.st_mode),
        "uid": info.st_uid,
        "gid": info.st_gid,
    }


def plan(root: Path) -> dict:
    units = directory(root)
    return {
        "schema_version": 1,
        "units": {name: snapshot(units / name) for name in MASKS},
        "production_authorized": False,
    }


def _journal(root: Path, token: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", token):
        raise ValueError("Unique 128-bit transaction token required")
    parent = root.resolve(strict=True) / "var/lib/jarvis-cold-repair"
    # Never follow a pre-existing application-controlled parent or journal link.
    for relative in ("var", "var/lib", "var/lib/jarvis-cold-repair"):
        path = root.resolve(strict=True) / relative
        if path.is_symlink() or path.exists() and not path.is_dir():
            raise ValueError("Backup parent must be a real directory")
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if stat.S_IMODE(parent.stat().st_mode) != 0o700:
        raise ValueError("Backup parent must be private")
    path = parent / token
    path.mkdir(mode=0o700, exist_ok=False)
    sync_directory(parent)
    return path


def _record(path: Path, value: dict) -> None:
    temporary = path.with_name(path.name + ".tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    sync_directory(path.parent)


def apply(root: Path, expected: dict, token: str) -> dict:
    """Mask exact reviewed preimages; failure retains inhibition, never restores."""
    units = directory(root)
    if expected != plan(root):
        raise ValueError("Reviewed unit preimages changed")
    journal = _journal(root, token)
    record = {
        "schema_version": 1,
        "token": token,
        "preimages": expected,
        "applied": [],
        "result": "incomplete",
        "original_host_boot_authorized": False,
    }
    _record(journal / "journal.json", record)
    # Preserve every regular file before the first mutation. Secret-bearing unit
    # bytes stay only in the private inert-copy backup, never in exported JSON.
    for name, before in expected["units"].items():
        path = units / name
        if snapshot(path) != before:
            raise ValueError("Unit drift before preservation")
        if before["kind"] == "file":
            raw = path.read_bytes()
            if sha(raw) != before["sha256"]:
                raise ValueError("Unit drift during preservation")
            backup = journal / name
            fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
    sync_directory(journal)
    for name, before in expected["units"].items():
        path = units / name
        if snapshot(path) != before:
            raise ValueError("Unit drift before inhibition")
        temporary = units / ("." + name + ".cold-" + token)
        os.symlink("/dev/null", temporary)
        os.replace(temporary, path)
        sync_directory(units)
        record["applied"].append(name)
        _record(journal / "journal.json", record)
    if any(snapshot(units / name) != {"kind": "link", "target": "/dev/null"} for name in MASKS):
        raise ValueError("Inhibition readback failed")
    record["result"] = "masked"
    _record(journal / "journal.json", record)
    return {
        "result": "masked",
        "units": list(MASKS),
        "preimage_sha256": sha(json.dumps(expected, sort_keys=True).encode()),
        "production_authorized": False,
    }


def restore_inert_copy_for_comparison(root: Path, token: str) -> dict:
    """Rehearsal-only restoration. Never call for production failure handling."""
    units = directory(root)
    if not re.fullmatch(r"[0-9a-f]{32}", token):
        raise ValueError("Invalid inert transaction token")
    journal = root.resolve(strict=True) / "var/lib/jarvis-cold-repair" / token
    if journal.resolve(strict=True) != journal:
        raise ValueError("Journal links are forbidden")
    record = json.loads((journal / "journal.json").read_text())
    if record["token"] != token or set(record["preimages"]["units"]) != set(MASKS):
        raise ValueError("Unexpected restoration journal scope")
    # Preflight all backups and mask states before restoring any entry.
    for name, before in record["preimages"]["units"].items():
        current = snapshot(units / name)
        if name in record["applied"]:
            if current != {"kind": "link", "target": "/dev/null"}:
                raise ValueError("Inhibition changed after transaction")
        elif current != before:
            raise ValueError("Unapplied preimage changed")
        if before["kind"] == "file":
            backup = journal / name
            if backup.is_symlink() or sha(backup.read_bytes()) != before["sha256"]:
                raise ValueError("Preserved preimage differs")
    for name in reversed(record["applied"]):
        before = record["preimages"]["units"][name]
        path = units / name
        if before["kind"] == "absent":
            path.unlink()
        else:
            temporary = units / ("." + name + ".restore-" + token)
            if before["kind"] == "link":
                os.symlink(before["target"], temporary)
            else:
                fd = os.open(
                    temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, before["mode"]
                )
                with os.fdopen(fd, "wb") as stream:
                    stream.write((journal / name).read_bytes())
                    stream.flush()
                    os.fsync(stream.fileno())
                os.chmod(temporary, before["mode"])
                if os.geteuid() == 0:
                    os.chown(temporary, before["uid"], before["gid"])
            os.replace(temporary, path)
        sync_directory(units)
    if plan(root) != record["preimages"]:
        raise ValueError("Restored preimages differ")
    record["result"] = "inert-copy-preimages-restored"
    _record(journal / "journal.json", record)
    return {"result": record["result"], "all_preimages_match": True, "boot_authorized": False}
