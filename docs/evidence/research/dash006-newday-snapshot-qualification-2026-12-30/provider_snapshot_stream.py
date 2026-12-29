"""Bounded native SQL snapshots; only aggregate metadata leaves this module."""

from __future__ import annotations

import hashlib
import io
import json
import os
import resource
import subprocess
import tarfile
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path

DUMP_LIMIT = 64_000_000
ARCHIVE_LIMIT = 69_000_000
CONFIG_LIMIT = 2_000_000
OBJECT_LIMIT = 1000
STORAGE_LIMIT = 10 * 1024**3


class SnapshotError(RuntimeError):
    pass


def validate_restore_members(members):
    limits = {
        "cluster.sql": DUMP_LIMIT,
        "world.json": CONFIG_LIMIT,
        "hub-config.json": CONFIG_LIMIT,
        "snapshot-metadata.json": 16_384,
        "hub-cookie-secret": 4096,
    }
    names = [member.name for member in members]
    required = set(limits) - {"hub-cookie-secret"}
    if (
        len(names) != len(set(names))
        or not required <= set(names) <= set(limits)
        or any(
            not member.isfile() or not 0 < member.size <= limits[member.name]
            for member in members
        )
    ):
        raise SnapshotError("InvalidRestoreSnapshotMembers")


def now():
    return datetime.now(UTC).isoformat()


def dump_file_limit():
    resource.setrlimit(resource.RLIMIT_FSIZE, (DUMP_LIMIT, DUMP_LIMIT))


def dump_cluster(stream):
    inspect = json.loads(
        subprocess.check_output(["docker", "inspect", "jarvis-dashboard-db"])
    )[0]
    if inspect["Config"]["Labels"].get("com.jarvis.task") != "rex008-dashboard":
        raise SnapshotError("ForeignDatabaseContainer")
    result = subprocess.run(
        [
            "docker",
            "exec",
            "jarvis-dashboard-db",
            "timeout",
            "--kill-after=2s",
            "25s",
            "pg_dumpall",
            "-U",
            "postgres",
        ],
        stdout=stream,
        stderr=subprocess.DEVNULL,
        timeout=32,
        check=False,
        preexec_fn=dump_file_limit,
    )
    size = os.fstat(stream.fileno()).st_size
    if result.returncode != 0 or not 0 < size <= DUMP_LIMIT:
        raise SnapshotError("NativeDumpIncompleteOrOverLimit")
    stream.seek(0)
    return size


class LimitedWriter:
    def __init__(self, stream):
        self.stream = stream
        self.size = 0

    def write(self, data):
        if self.size + len(data) > ARCHIVE_LIMIT:
            raise SnapshotError("SnapshotArchiveLimit")
        count = self.stream.write(data)
        self.size += count
        return count

    def flush(self):
        return self.stream.flush()


def add_bytes(archive, name, body):
    item = tarfile.TarInfo(name)
    item.size, item.mode = len(body), 0o600
    archive.addfile(item, io.BytesIO(body))


def add_config(archive, path, name, limit=CONFIG_LIMIT):
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= limit:
        raise SnapshotError("InvalidSnapshotConfiguration")
    item = tarfile.TarInfo(name)
    item.size, item.mode = path.stat().st_size, 0o600
    with path.open("rb") as stream:
        archive.addfile(item, stream)


def archive_snapshot(path, dump, dump_size, root, world, metadata, ownership=None):
    if not 0 < dump_size <= DUMP_LIMIT:
        raise SnapshotError("NativeDumpIncompleteOrOverLimit")
    with path.open("xb") as output:
        if ownership is not None:
            ownership["archive_inode"] = os.fstat(output.fileno()).st_ino
        path.chmod(0o600)
        with tarfile.open(
            fileobj=LimitedWriter(output), mode="w:gz", compresslevel=1
        ) as archive:
            add_bytes(archive, "snapshot-metadata.json", json.dumps(metadata).encode())
            item = tarfile.TarInfo("cluster.sql")
            item.size, item.mode = dump_size, 0o600
            archive.addfile(item, dump)
            for name in ["world.json", "hub-config.json"]:
                add_config(archive, root / "provider" / name, name)
            cookie = Path(world["config"]["root"]) / "hub-cookie-secret"
            if cookie.exists() or cookie.is_symlink():
                add_config(archive, cookie, "hub-cookie-secret", limit=4096)
        output.flush()
        os.fsync(output.fileno())
    if not 0 < path.stat().st_size <= ARCHIVE_LIMIT:
        raise SnapshotError("SnapshotArchiveLimit")


def upload_snapshot(path, name, bucket):
    live = list(bucket.list_blobs(max_results=OBJECT_LIMIT + 1, timeout=10, retry=None))
    deleted = list(
        bucket.list_blobs(
            soft_deleted=True, max_results=OBJECT_LIMIT + 1, timeout=10, retry=None
        )
    )
    existing = live + deleted
    if any(type(blob.size) is not int or blob.size < 0 for blob in existing):
        raise SnapshotError("SnapshotStorageMetadataIncomplete")
    if (
        len(existing) >= OBJECT_LIMIT
        or sum(blob.size for blob in existing) + path.stat().st_size > STORAGE_LIMIT
    ):
        raise SnapshotError("SnapshotStorageEnvelope")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    blob = bucket.blob(name)
    blob.metadata = {
        "sha256": digest.hexdigest(),
        "snapshot_format": "dash005-native-v1",
    }
    blob.upload_from_filename(
        str(path), if_generation_match=0, checksum="crc32c", timeout=45, retry=None
    )
    if blob.generation is None:
        raise SnapshotError("SnapshotUploadUnverified")
    retained = bucket.get_blob(name, generation=blob.generation, timeout=10, retry=None)
    if (
        retained is None
        or retained.generation != blob.generation
        or retained.size != path.stat().st_size
        or not blob.crc32c
        or retained.crc32c != blob.crc32c
        or (retained.metadata or {}).get("sha256") != digest.hexdigest()
    ):
        raise SnapshotError("SnapshotUploadReadbackMismatch")
    return {
        "bucket": bucket.name,
        "name": name,
        "generation": str(blob.generation),
        "bytes": path.stat().st_size,
        "sha256": digest.hexdigest(),
        "existing_live_and_soft_deleted_objects": len(existing),
        "existing_live_and_soft_deleted_bytes": sum(blob.size for blob in existing),
        "immutable_generation_precondition": True,
        "upload_checksum": "crc32c",
        "generation_metadata_readback_verified": True,
    }


def snapshot(root, world, metadata, bucket):
    w = world()
    started = now()
    directory = root / "backups"
    if directory.is_symlink():
        raise SnapshotError("UnsafeSnapshotDirectory")
    directory.mkdir(mode=0o700, exist_ok=True)
    if directory.stat().st_mode & 0o077 or directory.stat().st_uid != os.geteuid():
        raise SnapshotError("UnsafeSnapshotDirectory")
    identifier = uuid.uuid4().hex
    path = directory / (identifier + ".tar.gz")
    ownership = {}
    temporary = root / ("last-backup-" + identifier + ".json")
    try:
        with tempfile.TemporaryFile(mode="w+b", dir=directory) as dump:
            os.fchmod(dump.fileno(), 0o600)
            size = dump_cluster(dump)
            body = {
                "snapshot_started_at": started,
                "dump_completed_at": now(),
                "instance_id": metadata("instance/id"),
                "source_revision": w["source_revision"],
                "release_id": w["release_id"],
                "sql_dump_limit_bytes": DUMP_LIMIT,
                "bounded_streaming_dump": True,
                "snapshot_policy_source_sha256": hashlib.sha256(
                    Path(__file__).read_bytes()
                ).hexdigest(),
            }
            archive_snapshot(path, dump, size, root, w, body, ownership)
        proof = upload_snapshot(path, "snapshots/" + identifier + ".tar.gz", bucket())
        proof.update(
            started_at=started,
            completed_at=now(),
            instance_id=body["instance_id"],
            registry_database=w["registry_database"],
            sql_dump_bytes=size,
            sql_dump_limit_bytes=DUMP_LIMIT,
            archive_limit_bytes=ARCHIVE_LIMIT,
            hub_metadata="native PostgreSQL, separate login/database",
            source_revision=w["source_revision"],
            bounded_streaming_dump=True,
            snapshot_policy_source_sha256=body["snapshot_policy_source_sha256"],
            existing_backup_contents_read=False,
            databases_and_retention_unchanged=True,
        )
        with temporary.open("x") as stream:
            ownership["receipt_inode"] = os.fstat(stream.fileno()).st_ino
            json.dump(proof, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        temporary.chmod(0o600)
        temporary.replace(root / "last-backup.json")
        return proof
    finally:
        for candidate, key in [(path, "archive_inode"), (temporary, "receipt_inode")]:
            if key in ownership and (candidate.exists() or candidate.is_symlink()):
                if candidate.is_symlink() or candidate.lstat().st_ino != ownership[key]:
                    raise SnapshotError("SnapshotTransientOwnershipChanged")
                candidate.unlink()
