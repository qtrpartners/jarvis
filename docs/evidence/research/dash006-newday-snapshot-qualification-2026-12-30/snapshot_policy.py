"""Install only the reviewed native snapshot policy; preserve data and backups."""

import hashlib
import json
import os
import re
import sys
import uuid
from pathlib import Path


def digest(path):
    if path.is_symlink() or not path.is_file():
        raise RuntimeError("UnsafeSnapshotPolicySource")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic(path, data, original, expected):
    if expected is None:
        if path.exists() or path.is_symlink():
            raise RuntimeError("ForeignSnapshotPolicyFile")
    elif digest(path) != expected:
        raise RuntimeError("SnapshotPolicySourceChanged")
    temporary = path.with_name("." + path.name + "." + uuid.uuid4().hex)
    try:
        with temporary.open("xb") as stream:
            os.fchmod(stream.fileno(), original.st_mode & 0o777)
            os.fchown(stream.fileno(), original.st_uid, original.st_gid)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if expected is not None and digest(path) != expected:
            raise RuntimeError("SnapshotPolicySourceChanged")
        if expected is None and (path.exists() or path.is_symlink()):
            raise RuntimeError("ForeignSnapshotPolicyFile")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def install(root, payload, manifest):
    policy = manifest["snapshot_policy"]
    if (
        policy["previous_dump_limit_bytes"] != 50_000_000
        or policy["dump_limit_bytes"] != 64_000_000
    ):
        raise RuntimeError("UnreviewedSnapshotPolicy")
    target = root / "provider_backup.py"
    helper = root / "provider_snapshot_stream.py"
    old = target.read_bytes() if not target.is_symlink() else b""
    old_sha = hashlib.sha256(old).hexdigest()
    if old_sha != policy["previous_source_sha256"] or digest(target) != old_sha:
        raise RuntimeError("SnapshotBaselineMismatch")
    if helper.exists() or helper.is_symlink():
        raise RuntimeError("ForeignSnapshotPolicyFile")
    original = target.stat()
    selected = {}
    for name in ["provider_backup_candidate.py", "provider_snapshot_stream.py"]:
        path = payload / name
        if digest(path) != manifest["files"][name]["sha256"]:
            raise RuntimeError("SnapshotPayloadMismatch")
        selected[name] = path.read_bytes()
    new_sha = hashlib.sha256(selected["provider_backup_candidate.py"]).hexdigest()
    helper_sha = hashlib.sha256(selected["provider_snapshot_stream.py"]).hexdigest()
    try:
        atomic(helper, selected["provider_snapshot_stream.py"], original, None)
        atomic(target, selected["provider_backup_candidate.py"], original, old_sha)
        if digest(target) != new_sha or digest(helper) != helper_sha:
            raise RuntimeError("SnapshotInstallReadbackMismatch")
    except (OSError, RuntimeError):
        if digest(target) == new_sha:
            atomic(target, old, original, new_sha)
        if helper.exists() and digest(helper) == helper_sha:
            helper.unlink()
        raise
    return {
        "snapshot_policy_installed": True,
        "previous_source_sha256": old_sha,
        "new_source_sha256": new_sha,
        "helper_source_sha256": helper_sha,
        "previous_dump_limit_bytes": 50_000_000,
        "dump_limit_bytes": 64_000_000,
        "archive_limit_bytes": 69_000_000,
        "source_mode_and_owner_preserved": True,
        "existing_backups_or_database_rows_read_or_changed": False,
        "existing_backup_retention_unchanged": True,
    }


def main():
    from provider_runtime import ROOT, metadata

    root = Path(__file__).resolve().parent
    operation = sys.argv[1]
    if (
        not re.fullmatch("[0-9a-f]{32}", operation)
        or root.parent != ROOT
        or root.name != "dash006-client-" + operation
        or metadata("project/project-id") != "qtr-jarvis-stage"
        or metadata("instance/id") != "6192284370663884062"
    ):
        raise RuntimeError("ForeignSnapshotPolicyTarget")
    manifest = json.loads((root / "candidate-manifest.json").read_text())
    print(json.dumps(install(ROOT, root, manifest)))


if __name__ == "__main__":
    main()
