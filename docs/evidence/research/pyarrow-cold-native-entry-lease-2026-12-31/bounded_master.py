"""Reuse one authenticated OpenSSH master; never authenticate on action fallback."""

import os
import re
import stat
import subprocess
from pathlib import Path


def opening_flags(socket, seconds=2700):
    socket = Path(socket)
    if not 1 <= seconds <= 2700 or len(os.fsencode(socket)) >= 100:
        raise ValueError("Bounded lifetime and short private control socket required")
    if (
        socket.parent.is_symlink()
        or socket.parent.stat().st_uid != os.geteuid()
        or stat.S_IMODE(socket.parent.stat().st_mode) != 0o700
    ):
        raise ValueError("Private real control directory required")
    if socket.exists() or socket.is_symlink():
        raise FileExistsError("Do not replace an existing master socket")
    return [
        "-M",
        "-N",
        "-f",
        "-oControlMaster=yes",
        "-oControlPath=" + str(socket),
        "-oControlPersist=" + str(seconds),
        "-oServerAliveInterval=15",
        "-oServerAliveCountMax=2",
        "-oExitOnForwardFailure=yes",
    ]


class Master:
    def __init__(self, socket, destination, username, *, ssh="/usr/bin/ssh"):
        self.socket = Path(socket)
        self.destination = destination
        self.username = username
        self.ssh = ssh
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", destination) or not re.fullmatch(
            r"[A-Za-z0-9_][A-Za-z0-9_.-]*", username
        ):
            raise ValueError("Exact safe master destination/user required")

    def argv(self):
        parent = self.socket.parent
        info = self.socket.lstat()
        if (
            self.socket.is_symlink()
            or not stat.S_ISSOCK(info.st_mode)
            or info.st_uid != os.geteuid()
            or parent.is_symlink()
            or parent.stat().st_uid != os.geteuid()
            or stat.S_IMODE(parent.stat().st_mode) != 0o700
        ):
            raise ValueError("Owned private authenticated control socket required")
        return [
            self.ssh,
            "-F",
            "/dev/null",
            "-T",
            "-S",
            str(self.socket),
            "-oControlMaster=no",
            "-oBatchMode=yes",
            "-oProxyCommand=/usr/bin/false",
            "-oConnectTimeout=5",
            "-oConnectionAttempts=1",
            "-oPubkeyAuthentication=no",
            "-oPasswordAuthentication=no",
            "-oKbdInteractiveAuthentication=no",
            "-l",
            self.username,
            self.destination,
        ]

    def run(self, command, *, stdin=None, timeout=180):
        args = self.argv()
        check = args[:-1] + ["-O", "check", args[-1]]
        result = subprocess.run(
            check, capture_output=True, text=True, timeout=10, check=False
        )
        if result.returncode:
            raise RuntimeError(
                "Authenticated master unavailable; no fallback/re-authentication allowed"
            )
        return subprocess.run(
            [*args, command],
            input=stdin,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )

    def close(self):
        args = self.argv()
        return subprocess.run(
            args[:-1] + ["-O", "exit", args[-1]],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
