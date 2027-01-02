"""Filesystem conflicts and link boundaries never overwrite unrelated source."""

import hashlib
import os

import pytest

from jobs.common.agents import files
from jobs.common.projects.models import ProjectConflict, ProjectUnavailable


def original(tmp_path):
    path = tmp_path / "study.py"
    path.write_bytes(b"answer = 42\n")
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def test_conditional_file_replace_preserves_exact_new_bytes(tmp_path):
    path, digest = original(tmp_path)
    new = b"answer = 43\n"
    assert (
        files.replace(tmp_path, path.name, digest, new, os.getuid())
        == hashlib.sha256(new).hexdigest()
    )
    assert path.read_bytes() == new
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("boundary", ["link", "hardlink", "owner", "revision"])
def test_unsafe_or_changed_source_is_not_replaced(tmp_path, boundary):
    path, digest = original(tmp_path)
    uid = os.getuid()
    if boundary == "link":
        path.rename(tmp_path / "other.py")
        path.symlink_to(tmp_path / "other.py")
    elif boundary == "hardlink":
        os.link(path, tmp_path / "other.py")
    elif boundary == "owner":
        uid += 1
    else:
        digest = "a" * 64
    with pytest.raises((ProjectConflict, ProjectUnavailable, OSError)):
        files.replace(tmp_path, path.name, digest, b"answer = 43\n", uid)
    assert path.read_bytes() == b"answer = 42\n"
    assert not list(tmp_path.glob(".jarvis-agent-*"))


def test_changed_inode_during_save_retains_independent_edit_and_removes_staging(
    tmp_path, monkeypatch
):
    path, digest = original(tmp_path)
    stat = files.os.stat

    def changed(name, *args, **kwargs):
        if name == path.name and kwargs.get("dir_fd") is not None:
            path.write_bytes(b"answer = 99\n")
        return stat(name, *args, **kwargs)

    monkeypatch.setattr(files.os, "stat", changed)
    with pytest.raises(ProjectConflict):
        files.replace(tmp_path, path.name, digest, b"answer = 43\n", os.getuid())
    assert path.read_bytes() == b"answer = 99\n"
    assert not list(tmp_path.glob(".jarvis-agent-*"))
