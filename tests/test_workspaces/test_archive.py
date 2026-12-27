"""Content recovery and malicious portable paths, independent of host privilege."""

import hashlib
import json
import shutil

import pytest

from jobs.common.data_access.contracts import canonical_json
from jobs.common.workspaces.archive import capture, decode, restore
from jobs.common.workspaces.models import WorkspaceError


def test_workspace_loss_recovers_source_notebook_and_hashes(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    (home / "study.py").write_text("result = sum(x*x for x in range(5))\n")
    (home / "study.ipynb").write_text('{"cells":[],"metadata":{},"nbformat":4,"nbformat_minor":5}')
    (home / ".cache").mkdir()
    (home / ".cache" / "incidental").write_text("not source")
    body = capture(home, "alice", "a" * 32, "b" * 64)
    files = decode(body, "alice")
    shutil.rmtree(home)
    home.mkdir()
    hashes = restore(body, "alice", home, 100001)
    assert set(hashes) == {"study.py", "study.ipynb"}
    assert all(
        hashlib.sha256((home / name).read_bytes()).hexdigest() == digest
        for name, digest in hashes.items()
    )
    assert files["study.py"] == (home / "study.py").read_bytes()
    context = {}
    exec((home / "study.py").read_text(), context)
    assert context["result"] == 30
    with pytest.raises(WorkspaceError, match="empty"):
        restore(body, "alice", home, 100001)
    with pytest.raises(WorkspaceError, match="identity"):
        decode(body, "bob")


@pytest.mark.parametrize(
    "name",
    [
        "../escape",
        "/absolute",
        "C:/escape",
        "folder/file:stream",
        "folder/CON",
        "a\\b",
        "a//b",
        ".env",
        ".ssh/key",
    ],
)
def test_restore_rejects_unsafe_names_before_writing(tmp_path, name):
    value = {
        "schema_version": 1,
        "username": "alice",
        "session_id": "a" * 32,
        "profile_hash": "b" * 64,
        "files": {name: {"sha256": hashlib.sha256(b"x").hexdigest(), "body": "eA=="}},
    }
    home = tmp_path / "home"
    home.mkdir()
    with pytest.raises(WorkspaceError):
        restore(canonical_json(value), "alice", home, 100001)
    assert not list(home.iterdir())


def test_tampering_symlinks_hardlinks_and_source_limits_are_denied(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    (home / "file").write_text("source")
    body = capture(home, "alice", "a" * 32, "b" * 64)
    value = json.loads(body)
    value["files"]["file"]["body"] = "eA=="
    with pytest.raises(WorkspaceError, match="integrity"):
        decode(canonical_json(value), "alice")
    (home / "link").symlink_to(home / "file")
    with pytest.raises(WorkspaceError):
        capture(home, "alice", "a" * 32, "b" * 64)
    (home / "link").unlink()
    (home / "directory").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(WorkspaceError):
        capture(home, "alice", "a" * 32, "b" * 64)


def test_conflicting_archive_paths_fail_before_creating_files(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    (home / "a").write_text("source")
    value = json.loads(capture(home, "alice", "a" * 32, "b" * 64))
    value["files"]["a/b"] = value["files"]["a"]
    (home / "a").unlink()
    with pytest.raises(WorkspaceError, match="conflict"):
        restore(canonical_json(value), "alice", home, 100001)
    assert not list(home.iterdir())
