"""Bounded source checkpoints; no archive extraction, symlinks or credential paths."""

from __future__ import annotations

import base64
import hashlib
import os
import stat
from pathlib import Path, PurePosixPath, PureWindowsPath

from jobs.common.data_access.contracts import canonical_json
from jobs.common.workspaces.models import WorkspaceError

IGNORED = {
    ".cache",
    ".local",
    ".jupyter",
    ".ipython",
    ".ssh",
    ".aws",
    ".azure",
    ".config",
    ".venv",
    "__pycache__",
    ".ipynb_checkpoints",
}
MAX_FILES = 10000
MAX_FILE = 4_000_000
MAX_RAW = 10_000_000


def valid_name(name: str) -> None:
    p = PurePosixPath(name)
    if (
        not p.parts
        or p.as_posix() != name
        or p.is_absolute()
        or ".." in p.parts
        or "\\" in name
        or ":" in name
        or PureWindowsPath(name).is_reserved()
        or any(x in IGNORED for x in p.parts)
        or any(x.startswith(".env") for x in p.parts)
        or p.suffix.lower() in {".pem", ".key", ".p12", ".pfx"}
    ):
        raise WorkspaceError("unsafe or credential-bearing checkpoint path")


def capture(root: Path, username: str, session: str, profile_hash: str) -> bytes:
    files: dict[str, dict[str, str]] = {}
    total = 0
    for visited, (folder, directories, names) in enumerate(os.walk(root, followlinks=False), 1):
        if visited > MAX_FILES:
            raise WorkspaceError("checkpoint directory count exceeded")
        if any((Path(folder) / name).is_symlink() for name in directories if name not in IGNORED):
            raise WorkspaceError("checkpoint source directories cannot be symlinks")
        directories[:] = sorted(
            d for d in directories if d not in IGNORED and not d.startswith(".env")
        )
        for name in sorted(names):
            path = Path(folder) / name
            relative = path.relative_to(root).as_posix()
            valid_name(relative)
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_FILE:
                raise WorkspaceError("checkpoint requires bounded regular files without links")
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(descriptor, "rb") as source:
                identity = os.fstat(source.fileno())
                if (info.st_dev, info.st_ino) != (identity.st_dev, identity.st_ino):
                    raise WorkspaceError("checkpoint source changed")
                raw = source.read(MAX_FILE + 1)
            total += len(raw)
            if len(raw) > MAX_FILE or total > MAX_RAW or len(files) >= MAX_FILES:
                raise WorkspaceError("checkpoint exceeds source ceiling")
            files[relative] = {
                "sha256": hashlib.sha256(raw).hexdigest(),
                "body": base64.b64encode(raw).decode(),
            }
    return canonical_json(
        {
            "schema_version": 1,
            "username": username,
            "session_id": session,
            "profile_hash": profile_hash,
            "files": files,
        }
    )


def decode(raw: bytes, username: str) -> dict[str, bytes]:
    import json

    if len(raw) > 16_000_000:
        raise WorkspaceError("checkpoint exceeds byte ceiling")
    data = json.loads(raw)
    if (
        set(data) != {"schema_version", "username", "session_id", "profile_hash", "files"}
        or data["schema_version"] != 1
        or data["username"] != username
    ):
        raise WorkspaceError("checkpoint identity/schema mismatch")
    if not isinstance(data["files"], dict) or len(data["files"]) > MAX_FILES:
        raise WorkspaceError("checkpoint file count exceeded")
    result = {}
    total = 0
    for name, item in data["files"].items():
        valid_name(name)
        if not isinstance(item, dict) or set(item) != {"sha256", "body"}:
            raise WorkspaceError("checkpoint file schema mismatch")
        body = base64.b64decode(item["body"], validate=True)
        total += len(body)
        if (
            len(body) > MAX_FILE
            or total > MAX_RAW
            or hashlib.sha256(body).hexdigest() != item["sha256"]
        ):
            raise WorkspaceError("checkpoint file integrity mismatch")
        result[name] = body
    for name in result:
        if any(parent.as_posix() in result for parent in PurePosixPath(name).parents):
            raise WorkspaceError("checkpoint file and directory paths conflict")
    return result


def restore(raw: bytes, username: str, root: Path, uid: int) -> dict[str, str]:
    files = decode(raw, username)
    if root.is_symlink() or any(p.is_symlink() for p in root.parents):
        raise WorkspaceError("restore cannot follow symlinks")
    # ext4 creates this root-owned administrative directory; it is not user source.
    existing = [p for p in root.iterdir() if p.name != "lost+found"]
    if existing:
        raise WorkspaceError("restore requires an empty home filesystem")
    for name, body in files.items():
        path = root / name
        if not path.resolve().is_relative_to(root.resolve()):
            raise WorkspaceError("restore path escaped")
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with path.open("xb") as target:
            target.write(body)
        path.chmod(0o600)
        if os.geteuid() == 0:
            os.chown(path, uid, uid)
            for parent in path.parents:
                if parent == root or not parent.is_relative_to(root):
                    break
                os.chown(parent, uid, uid)
    return {name: hashlib.sha256(body).hexdigest() for name, body in files.items()}
