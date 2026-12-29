"""Synthetic snapshot replay and native-output bounds; no private backup access."""

import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

import provider_snapshot_stream as backup


@pytest.fixture
def world(tmp_path):
    provider = tmp_path / "provider"
    provider.mkdir()
    for name in ["world.json", "hub-config.json"]:
        (provider / name).write_text('{"synthetic":true}')
    hub = tmp_path / "hub"
    hub.mkdir()
    (hub / "hub-cookie-secret").write_bytes(b"synthetic-cookie")
    return {
        "config": {"root": str(hub)},
        "source_revision": "synthetic-source",
        "release_id": "synthetic-release",
        "registry_database": "synthetic-database",
    }


class Bucket:
    name = "synthetic-bucket"

    def __init__(self, live=(), deleted=(), fail=False):
        self.live, self.deleted, self.fail = live, deleted, fail
        self.uploads = []

    def list_blobs(self, *, max_results, soft_deleted=False, timeout, retry):
        assert max_results == backup.OBJECT_LIMIT + 1
        assert timeout == 10 and retry is None
        return self.deleted if soft_deleted else self.live

    def blob(self, name):
        def upload(path, **options):
            assert options == {
                "if_generation_match": 0,
                "checksum": "crc32c",
                "timeout": 45,
                "retry": None,
            }
            if self.fail:
                raise RuntimeError("SyntheticUploadFailure")
            self.uploads.append((name, Path(path).stat().st_size))

        self.current_blob = SimpleNamespace(
            generation=7, crc32c="synthetic-crc32c", upload_from_filename=upload
        )
        return self.current_blob

    def get_blob(self, name, *, generation, timeout, retry):
        assert generation == 7 and timeout == 10 and retry is None
        return SimpleNamespace(
            generation=7,
            size=self.uploads[-1][1],
            crc32c="synthetic-crc32c",
            metadata=self.current_blob.metadata,
        )


def test_roundtrip_preserves_existing_restore_members_and_private_modes(
    tmp_path, world
):
    sql = b"-- synthetic SQL only\nSELECT 7;\n"
    path = tmp_path / "synthetic.tar.gz"
    backup.archive_snapshot(
        path, io.BytesIO(sql), len(sql), tmp_path, world, {"synthetic": True}
    )
    assert path.stat().st_mode & 0o777 == 0o600
    with tarfile.open(path) as archive:
        assert set(archive.getnames()) == {
            "snapshot-metadata.json",
            "cluster.sql",
            "world.json",
            "hub-config.json",
            "hub-cookie-secret",
        }
        assert all(item.mode == 0o600 for item in archive.getmembers())
        assert archive.extractfile("cluster.sql").read() == sql
        assert archive.extractfile("hub-cookie-secret").read() == b"synthetic-cookie"


@pytest.mark.parametrize("size", [0, backup.DUMP_LIMIT + 1])
def test_invalid_dump_never_creates_archive(tmp_path, world, size):
    path = tmp_path / "absent.tar.gz"
    with pytest.raises(backup.SnapshotError, match="NativeDumpIncompleteOrOverLimit"):
        backup.archive_snapshot(path, io.BytesIO(), size, tmp_path, world, {})
    assert not path.exists()


def test_oversized_archive_stops_before_writing_past_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(backup, "ARCHIVE_LIMIT", 8)
    stream = io.BytesIO()
    writer = backup.LimitedWriter(stream)
    assert writer.write(b"12345678") == 8
    with pytest.raises(backup.SnapshotError, match="SnapshotArchiveLimit"):
        writer.write(b"9")
    assert stream.getvalue() == b"12345678"


@pytest.mark.parametrize("fault", ["symlink", "oversize", "missing"])
def test_configuration_boundary_rejects_unsafe_or_unbounded_input(
    tmp_path, world, fault
):
    path = tmp_path / "provider/world.json"
    if fault == "symlink":
        path.unlink()
        path.symlink_to(tmp_path / "provider/hub-config.json")
    elif fault == "oversize":
        path.write_bytes(b"x" * (backup.CONFIG_LIMIT + 1))
    else:
        path.unlink()
    with (
        tarfile.open(tmp_path / "test.tar", "w") as archive,
        pytest.raises(backup.SnapshotError, match="InvalidSnapshotConfiguration"),
    ):
        backup.add_config(archive, path, "world.json")


def test_successful_snapshot_reports_metadata_and_removes_only_new_transients(
    tmp_path, world, monkeypatch
):
    directory = tmp_path / "backups"
    directory.mkdir(mode=0o700)
    existing = directory / "existing-private-backup"
    existing.write_bytes(b"DO NOT OPEN THIS BACKUP")
    bucket = Bucket()

    def dump(stream):
        stream.write(b"-- synthetic native dump\n")
        stream.seek(0)
        return os.fstat(stream.fileno()).st_size

    monkeypatch.setattr(backup, "dump_cluster", dump)
    proof = backup.snapshot(
        tmp_path, lambda: world, lambda _: "fixture-instance", lambda: bucket
    )
    assert proof["bounded_streaming_dump"] is True and proof["sql_dump_bytes"] > 0
    assert proof["sql_dump_limit_bytes"] == 64_000_000
    assert proof["existing_backup_contents_read"] is False
    assert len(bucket.uploads) == 1
    assert list(directory.iterdir()) == [existing]
    assert json.loads((tmp_path / "last-backup.json").read_text()) == proof


@pytest.mark.parametrize("fault", ["dump", "upload"])
def test_failure_preserves_last_receipt_and_existing_backups(
    tmp_path, world, monkeypatch, fault
):
    (tmp_path / "last-backup.json").write_text("PREVIOUS RECEIPT")
    directory = tmp_path / "backups"
    directory.mkdir(mode=0o700)
    existing = directory / "existing-private-backup"
    existing.write_bytes(b"DO NOT OPEN THIS BACKUP")

    def dump(stream):
        if fault == "dump":
            raise backup.SnapshotError("SyntheticDumpFailure")
        stream.write(b"-- synthetic SQL")
        stream.seek(0)
        return os.fstat(stream.fileno()).st_size

    monkeypatch.setattr(backup, "dump_cluster", dump)
    with pytest.raises(RuntimeError):
        backup.snapshot(
            tmp_path,
            lambda: world,
            lambda _: "fixture-instance",
            lambda: Bucket(fail=True),
        )
    assert (tmp_path / "last-backup.json").read_text() == "PREVIOUS RECEIPT"
    assert list(directory.iterdir()) == [existing]


@pytest.mark.parametrize("size", [None, -1, True])
def test_missing_storage_size_is_not_inferred_as_zero(tmp_path, size):
    path = tmp_path / "synthetic"
    path.write_bytes(b"x")
    bucket = Bucket(live=[SimpleNamespace(size=size)])
    with pytest.raises(backup.SnapshotError, match="SnapshotStorageMetadataIncomplete"):
        backup.upload_snapshot(path, "snapshots/synthetic", bucket)
    assert bucket.uploads == []


def test_soft_deleted_bytes_and_new_object_are_inside_storage_cap(
    tmp_path, monkeypatch
):
    path = tmp_path / "synthetic"
    path.write_bytes(b"x" * 5)
    monkeypatch.setattr(backup, "STORAGE_LIMIT", 12)
    bucket = Bucket(live=[SimpleNamespace(size=4)], deleted=[SimpleNamespace(size=4)])
    with pytest.raises(backup.SnapshotError, match="SnapshotStorageEnvelope"):
        backup.upload_snapshot(path, "snapshots/synthetic", bucket)
    assert bucket.uploads == []


def test_new_object_count_is_inside_combined_live_and_deleted_cap(
    tmp_path, monkeypatch
):
    path = tmp_path / "synthetic"
    path.write_bytes(b"x")
    monkeypatch.setattr(backup, "OBJECT_LIMIT", 2)
    bucket = Bucket(live=[SimpleNamespace(size=1)], deleted=[SimpleNamespace(size=1)])
    with pytest.raises(backup.SnapshotError, match="SnapshotStorageEnvelope"):
        backup.upload_snapshot(path, "snapshots/synthetic", bucket)
    assert bucket.uploads == []


@pytest.mark.parametrize("amount", [32, 33])
def test_native_file_limit_enforced_by_child_process_without_reading_output(
    tmp_path, amount
):
    script = (
        "import os,resource;resource.setrlimit(resource.RLIMIT_FSIZE,(32,32));"
        f"os.write(1,b'x'*{amount});" + ("os.write(1,b'y')" if amount > 32 else "")
    )
    with tempfile.TemporaryFile(dir=tmp_path) as output:
        result = subprocess.run(
            [sys.executable, "-c", script],
            stdout=output,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=5,
        )
        assert os.fstat(output.fileno()).st_size <= 32
    assert (result.returncode == 0) is (amount == 32)


def test_dump_command_has_native_timeout_file_limit_and_no_output_capture(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(
        backup.subprocess,
        "check_output",
        lambda *_: b'[{"Config":{"Labels":{"com.jarvis.task":"rex008-dashboard"}}}]',
    )

    def run(command, **kwargs):
        assert command == [
            "docker",
            "exec",
            "jarvis-dashboard-db",
            "timeout",
            "--kill-after=2s",
            "25s",
            "pg_dumpall",
            "-U",
            "postgres",
        ]
        assert (
            kwargs["timeout"] == 32 and kwargs["preexec_fn"] is backup.dump_file_limit
        )
        assert kwargs["stderr"] is subprocess.DEVNULL and "capture_output" not in kwargs
        kwargs["stdout"].write(b"-- synthetic SQL")
        kwargs["stdout"].flush()
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(backup.subprocess, "run", run)
    with tempfile.TemporaryFile(dir=tmp_path) as stream:
        assert backup.dump_cluster(stream) > 0


def test_measured_size_boundary_roundtrip_uses_matching_restore_guard(tmp_path, world):
    path = tmp_path / "synthetic-large.tar.gz"
    with tempfile.TemporaryFile(dir=tmp_path) as synthetic:
        synthetic.truncate(51_289_857)
        synthetic.seek(0)
        backup.archive_snapshot(
            path, synthetic, 51_289_857, tmp_path, world, {"synthetic": True}
        )
    with tarfile.open(path) as archive:
        members = archive.getmembers()
        assert not all(member.size <= 50_000_000 for member in members)
        backup.validate_restore_members(members)
        assert archive.getmember("cluster.sql").size == 51_289_857


@pytest.mark.parametrize(
    "fault", ["sql_limit", "config_limit", "duplicate", "link", "traversal", "missing"]
)
def test_restore_rejects_unbounded_or_unsafe_members(fault):
    members = []
    for name in [
        "cluster.sql",
        "world.json",
        "hub-config.json",
        "snapshot-metadata.json",
    ]:
        item = tarfile.TarInfo(name)
        item.size = 1
        members.append(item)
    if fault == "sql_limit":
        members[0].size = backup.DUMP_LIMIT + 1
    elif fault == "config_limit":
        members[1].size = backup.CONFIG_LIMIT + 1
    elif fault == "duplicate":
        members.append(members[0])
    elif fault == "link":
        members[0].type = tarfile.SYMTYPE
        members[0].linkname = "/foreign"
    elif fault == "traversal":
        members[0].name = "../cluster.sql"
    else:
        members.pop()
    with pytest.raises(backup.SnapshotError, match="InvalidRestoreSnapshotMembers"):
        backup.validate_restore_members(members)


def test_uuid_collision_does_not_remove_an_existing_backup(
    tmp_path, world, monkeypatch
):
    identifier = "a" * 32
    directory = tmp_path / "backups"
    directory.mkdir(mode=0o700)
    existing = directory / (identifier + ".tar.gz")
    existing.write_bytes(b"DO NOT OPEN OR DELETE")
    before = existing.stat()
    monkeypatch.setattr(backup.uuid, "uuid4", lambda: SimpleNamespace(hex=identifier))

    def dump(stream):
        stream.write(b"-- synthetic SQL")
        stream.seek(0)
        return os.fstat(stream.fileno()).st_size

    monkeypatch.setattr(backup, "dump_cluster", dump)
    with pytest.raises(FileExistsError):
        backup.snapshot(tmp_path, lambda: world, lambda _: "fixture", lambda: Bucket())
    assert existing.stat() == before


def test_upload_readback_mismatch_does_not_advance_last_receipt(
    tmp_path, world, monkeypatch
):
    (tmp_path / "last-backup.json").write_text("PREVIOUS")

    def dump(stream):
        stream.write(b"-- synthetic SQL")
        stream.seek(0)
        return os.fstat(stream.fileno()).st_size

    bucket = Bucket()
    bucket.get_blob = lambda *args, **kwargs: SimpleNamespace(
        generation=7, size=0, crc32c="wrong", metadata={}
    )
    monkeypatch.setattr(backup, "dump_cluster", dump)
    with pytest.raises(backup.SnapshotError, match="SnapshotUploadReadbackMismatch"):
        backup.snapshot(tmp_path, lambda: world, lambda _: "fixture", lambda: bucket)
    assert (tmp_path / "last-backup.json").read_text() == "PREVIOUS"
    assert list((tmp_path / "backups").iterdir()) == []


def test_measured_live_world_configuration_size_fits_bounded_restore_policy(
    tmp_path, world
):
    length = 1_220_088
    prefix, suffix = b'{"synthetic":"', b'"}'
    body = prefix + b"x" * (length - len(prefix) - len(suffix)) + suffix
    (tmp_path / "provider/world.json").write_bytes(body)
    path = tmp_path / "synthetic-config.tar.gz"
    sql = b"-- synthetic SQL\n"
    backup.archive_snapshot(
        path, io.BytesIO(sql), len(sql), tmp_path, world, {"synthetic": True}
    )
    with tarfile.open(path) as archive:
        backup.validate_restore_members(archive.getmembers())
        assert archive.getmember("world.json").size == length
    assert backup.CONFIG_LIMIT == 2_000_000
    assert backup.ARCHIVE_LIMIT == 69_000_000
