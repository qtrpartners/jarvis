"""Conditional source writes through directory descriptors, never archive extraction."""

import hashlib
import os
import stat
import uuid
from contextlib import ExitStack, suppress
from pathlib import Path, PurePosixPath

from jobs.common.agents.models import source_path
from jobs.common.projects.models import ProjectConflict, ProjectUnavailable


def replace(root: Path, path: str, expected: str, content: bytes, uid: int):
    source_path(path)
    if len(content) > 128000:
        raise ValueError("source edit byte bound")
    with ExitStack() as stack:
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        descriptor = os.open(root, flags)
        stack.callback(os.close, descriptor)
        if os.fstat(descriptor).st_uid != uid:
            raise ProjectUnavailable("source root ownership changed")
        for part in PurePosixPath(path).parts[:-1]:
            descriptor = os.open(part, flags, dir_fd=descriptor)
            stack.callback(os.close, descriptor)
            if os.fstat(descriptor).st_uid != uid:
                raise ProjectUnavailable("source directory ownership changed")
        name = PurePosixPath(path).name
        original = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=descriptor)
        stack.callback(os.close, original)
        identity = os.fstat(original)
        if not stat.S_ISREG(identity.st_mode) or identity.st_nlink != 1 or identity.st_uid != uid:
            raise ProjectUnavailable("source file identity unavailable")
        old = os.read(original, 128001)
        if len(old) > 128000 or hashlib.sha256(old).hexdigest() != expected:
            raise ProjectConflict("observed source changed")
        staged = ".jarvis-agent-" + uuid.uuid4().hex
        temporary = os.open(
            staged,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=descriptor,
        )
        try:
            if os.geteuid() == 0:
                os.fchown(temporary, uid, uid)
            with os.fdopen(temporary, "wb") as stream:
                temporary = -1
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            current = os.stat(name, dir_fd=descriptor, follow_symlinks=False)
            if (current.st_dev, current.st_ino, current.st_mtime_ns, current.st_size) != (
                identity.st_dev,
                identity.st_ino,
                identity.st_mtime_ns,
                identity.st_size,
            ):
                raise ProjectConflict("source changed during conditional save")
            os.rename(staged, name, src_dir_fd=descriptor, dst_dir_fd=descriptor)
            os.fsync(descriptor)
        finally:
            if temporary >= 0:
                os.close(temporary)
            with suppress(FileNotFoundError):
                os.unlink(staged, dir_fd=descriptor)
    return hashlib.sha256(content).hexdigest()
