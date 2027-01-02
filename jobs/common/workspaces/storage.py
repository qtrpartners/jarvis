"""Trusted Linux host storage: one size-bounded filesystem per approved native UID."""

from __future__ import annotations

import json
import os
import platform
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

from jobs.common.workspaces.models import WorkspaceError, WorkspaceUser


def command(args: list[str]) -> str:
    result = subprocess.run(args, capture_output=True, text=True, check=False, timeout=30)
    if result.returncode:
        raise WorkspaceError(
            f"workspace storage operation failed: {args[0]} exit={result.returncode}"
        )
    return result.stdout.strip()


class Homes:
    def __init__(self, root: Path):
        if platform.system() != "Linux" or os.geteuid() != 0:
            raise WorkspaceError("managed home provisioning requires its trusted Linux controller")
        if (
            not root.is_absolute()
            or root == Path("/")
            or any(p.is_symlink() for p in (root, *root.parents))
        ):
            raise WorkspaceError("unsafe managed storage root")
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if root.stat().st_uid != 0 or root.stat().st_mode & 0o077:
            raise WorkspaceError("storage root must be private and root owned")
        self.root = root

    def path(self, user: WorkspaceUser) -> Path:
        return self.root / "homes" / str(user.uid) / "fs"

    def inspect(self, user: WorkspaceUser, limit: int):
        try:
            return self._inspect(user, limit)
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            raise WorkspaceError("private home identity or mount is unavailable") from None

    def _inspect(self, user: WorkspaceUser, limit: int):
        base = self.path(user).parent
        self.validate_image(user, limit)
        image = base / "home.ext4"
        mounted = json.loads(
            command(
                [
                    "findmnt",
                    "--json",
                    "--mountpoint",
                    str(base / "fs"),
                    "--output",
                    "SOURCE,TARGET,FSTYPE,OPTIONS",
                ]
            )
        )["filesystems"][0]
        if (
            mounted["target"] != str(base / "fs")
            or mounted["fstype"] != "ext4"
            or not {"nodev", "nosuid"} <= set(mounted["options"].split(","))
        ):
            raise WorkspaceError("home filesystem boundary missing")
        loops = json.loads(
            command(["losetup", "--json", "--output", "NAME,BACK-FILE", mounted["source"]])
        )["loopdevices"]
        if len(loops) != 1 or Path(loops[0]["back-file"]).resolve() != image.resolve():
            raise WorkspaceError("home filesystem quota/device mismatch")
        return mounted["source"]

    def validate_image(self, user: WorkspaceUser, limit: int):
        base = self.path(user).parent
        paths = [base, base / "identity.json", base / "home.ext4", base / "fs"]
        if any(p.is_symlink() for p in paths):
            raise WorkspaceError("home metadata cannot follow links")
        data = json.loads((base / "identity.json").read_text())
        if data != {"username": user.username, "uid": user.uid, "bytes": limit, "hub": user.hub}:
            raise WorkspaceError("home filesystem identity mismatch")
        image = base / "home.ext4"
        if (
            not image.is_file()
            or image.stat().st_size != limit
            or image.stat().st_nlink != 1
            or image.stat().st_uid != 0
            or image.stat().st_mode & 0o077
            or base.stat().st_uid != 0
            or base.stat().st_mode & 0o077
        ):
            raise WorkspaceError("home backing image ownership/quota mismatch")

    def ensure(self, user: WorkspaceUser, limit: int) -> tuple[Path, bool]:
        import pwd

        try:
            pwd.getpwuid(user.uid)
        except KeyError:
            pass
        else:
            raise WorkspaceError("workspace UID collides with a host login")
        path = self.path(user)
        base = path.parent
        if base.exists():
            self.validate_image(user, limit)
            mounted = subprocess.run(
                ["findmnt", "--mountpoint", str(path)], capture_output=True, timeout=10
            )
            if mounted.returncode:
                if any(path.iterdir()):
                    raise WorkspaceError("unmounted home target is not empty")
                command(["mount", "-o", "loop,nodev,nosuid", str(base / "home.ext4"), str(path)])
            self.inspect(user, limit)
            return path, False
        base.mkdir(mode=0o700, parents=True)
        image = base / "home.ext4"
        with image.open("xb") as stream:
            stream.truncate(limit)
        image.chmod(0o600)
        command(["mkfs.ext4", "-q", "-F", "-m", "0", str(image)])
        path.mkdir(mode=0o700)
        command(["mount", "-o", "loop,nodev,nosuid", str(image), str(path)])
        os.chown(path, user.uid, user.uid)
        path.chmod(0o700)
        (base / "identity.json").write_text(
            json.dumps(
                {"username": user.username, "uid": user.uid, "bytes": limit, "hub": user.hub}
            )
        )
        (base / "identity.json").chmod(0o600)
        self.inspect(user, limit)
        return path, True

    @contextmanager
    def locked(self, user: WorkspaceUser, *, timeout: float | None = None):
        import fcntl

        directory = self.root / "locks"
        directory.mkdir(mode=0o700, exist_ok=True)
        descriptor = os.open(
            directory / f"{user.uid}.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600
        )
        try:
            if timeout is None:
                fcntl.flock(descriptor, fcntl.LOCK_EX)
            else:
                if not 0 < timeout <= 30:
                    raise ValueError("invalid source-lock timeout")
                from jobs.common.data_access.deadline import current

                expires = time.monotonic() + timeout
                while True:
                    budget = current()
                    if budget:
                        budget.check()
                    try:
                        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        if time.monotonic() >= expires:
                            raise WorkspaceError(
                                "source lock busy; reconciliation remains pending"
                            ) from None
                        time.sleep(0.01)
            yield
        finally:
            os.close(descriptor)

    @contextmanager
    def frozen(self, user: WorkspaceUser, limit: int):
        with self.locked(user):
            self.inspect(user, limit)
            path = self.path(user)
            command(["fsfreeze", "--freeze", str(path)])
            try:
                yield path
            finally:
                command(["fsfreeze", "--unfreeze", str(path)])

    def destroy_fixture(self, user: WorkspaceUser, limit: int):
        """Explicit owner/test cleanup only; never called by ordinary stop or expiry."""
        with self.locked(user):
            self._destroy_fixture(user, limit)

    def _destroy_fixture(self, user: WorkspaceUser, limit: int):
        self.unmount(user, limit)
        base = self.path(user).parent
        (base / "fs").rmdir()
        (base / "home.ext4").unlink()
        (base / "identity.json").unlink()
        base.rmdir()

    def unmount(self, user: WorkspaceUser, limit: int):
        self.inspect(user, limit)
        base = self.path(user).parent
        command(["umount", str(base / "fs")])
        # mount -o loop usually autoclears its device on unmount. Query this
        # exact backing file before detaching anything; never reuse a stale ID.
        loops = json.loads(
            command(
                [
                    "losetup",
                    "--json",
                    "--output",
                    "NAME,BACK-FILE",
                    "--associated",
                    str(base / "home.ext4"),
                ]
            )
        )["loopdevices"]
        for device in loops or []:
            if Path(device["back-file"]).resolve() != (base / "home.ext4").resolve():
                raise WorkspaceError("home cleanup loop identity mismatch")
            command(["losetup", "--detach", device["name"]])
