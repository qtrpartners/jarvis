"""Recovery never blesses extra objects or modifies a published archive."""

from uuid import uuid4

import pytest

from jobs.common import storage


def test_only_interrupted_writes_are_removed_from_unpublished_prefix(tmp_path):
    prefix = tmp_path / "candidate"
    prefix.mkdir()
    temporary = prefix / ("part-000.parquet.tmp-" + uuid4().hex)
    temporary.write_bytes(b"partial parquet")
    unknown = prefix / "part-001.parquet"
    unknown.write_bytes(b"unexpected committed object")
    assert storage.recover_temporary_objects(str(prefix)) == 1
    assert unknown.read_bytes() == b"unexpected committed object"
    with pytest.raises(RuntimeError, match="declared output"):
        storage.require_artifacts(storage.artifact_manifest(str(prefix)), ("part-000.parquet",))
    storage.mark_success(str(prefix), {"test": True})
    temporary.write_bytes(b"publication corruption")
    with pytest.raises(RuntimeError, match="published prefix"):
        storage.recover_temporary_objects(str(prefix))
    assert temporary.exists()


def test_incomplete_archive_resumes_only_matching_objects(tmp_path):
    source, archive = (tmp_path / name for name in ("source", "archive"))
    source.mkdir()
    archive.mkdir()
    (source / "a.json").write_bytes(b"original verified metadata")
    (source / "b.parquet").write_bytes(b"complete candidate bytes")
    (archive / "a.json").write_bytes((source / "a.json").read_bytes())
    unchanged = (archive / "a.json").stat().st_mtime_ns
    (archive / ("b.parquet.tmp-" + uuid4().hex)).write_bytes(b"partial")
    storage.copy_artifacts(str(source), str(archive))
    assert storage.artifact_manifest(str(source)) == storage.artifact_manifest(str(archive))
    assert (archive / "a.json").stat().st_mtime_ns == unchanged
    # Conflicting complete bytes must not be repaired during retry.
    (archive / "a.json").write_bytes(b"conflicting content")
    with pytest.raises(RuntimeError, match="changed or unexpected"):
        storage.copy_artifacts(str(source), str(archive))
    assert (archive / "a.json").read_bytes() == b"conflicting content"
    storage.mark_success(str(archive), {"test": True})
    with pytest.raises(RuntimeError, match="published archive"):
        storage.copy_artifacts(str(source), str(archive))
