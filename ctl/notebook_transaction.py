"""Host-owned GCP notebook deployment; executable with the host's stdlib Python.

The controller ships this versioned release payload without modifying the baked
supervisor. systemd owns execution after submission, including rollback when the
controller or its SSH session disappears. This is a single notebook transaction,
not a distributed transaction for control/feed/batch.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path("/opt/research/notebook")
SUPERVISOR = "/usr/local/sbin/jarvis-compose"
UNIT = "jarvis-compose@notebook.service"
ACTIVE = ("compose", "runtime.env", ".env.tag", ".release-evidence")
PREVIOUS = ("compose.previous", "runtime.previous.env", ".env.previous-tag")
TERMINAL = {"committed", "rolled_back", "rejected"}


def operation_directory(root: Path, operation: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", operation):
        raise ValueError("invalid deployment operation ID")
    directory = root / ".deployments" / operation
    if directory.is_symlink() or directory.parent.is_symlink():
        raise ValueError("deployment directories must not be symlinks")
    return directory


def file_hashes(root: Path) -> dict[str, str]:
    """Small configuration trees only; never traverse workspace/data mounts."""
    result: dict[str, str] = {}
    total = 0
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise ValueError("unsupported deployment file")
        if path.is_file():
            total += path.stat().st_size
            if total > 2_000_000 or len(result) >= 100:
                raise ValueError("deployment configuration exceeds limits")
            result[path.relative_to(root).as_posix()] = hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
    return result


def identity(root: Path) -> str:
    selected: dict[str, object] = {}
    for name in (*ACTIVE, *PREVIOUS):
        path = root / name
        if path.is_symlink():
            raise ValueError("deployment paths must not be symlinks")
        if path.is_dir():
            selected[name] = file_hashes(path)
        elif path.exists():
            if not path.is_file() or path.stat().st_size > 100_000:
                raise ValueError("invalid deployment configuration")
            selected[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        else:
            selected[name] = None
    return hashlib.sha256(json.dumps(selected, sort_keys=True).encode()).hexdigest()


def write_json(path: Path, value: dict) -> None:
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        os.chmod(temporary, 0o600)
        json.dump(value, stream, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)
    descriptor = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def command(args: list[str], timeout: int) -> None:
    """Bound the child and its descendants; diagnostics cannot stall recovery."""
    with open(os.devnull, "wb") as sink:
        child = subprocess.Popen(args, stdout=sink, stderr=sink, start_new_session=True)
        try:
            if child.wait(timeout=timeout):
                raise RuntimeError("deployment command failed: " + Path(args[0]).name)
        finally:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait(timeout=5)


def remove(path: Path) -> None:
    if path.is_symlink():
        raise ValueError("refusing a symlink deployment path")
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def copy(source: Path, destination: Path) -> None:
    if source.is_symlink() or destination.is_symlink():
        raise ValueError("refusing a symlink deployment path")
    if source.is_dir():
        shutil.copytree(source, destination)
        if os.geteuid() == 0:
            for path in [destination, *destination.rglob("*")]:
                original = source / path.relative_to(destination)
                ownership = original.stat()
                os.chown(path, ownership.st_uid, ownership.st_gid)
    else:
        shutil.copy2(source, destination)
        destination.chmod(0o600)
        if os.geteuid() == 0:
            ownership = source.stat()
            os.chown(destination, ownership.st_uid, ownership.st_gid)


class Transaction:
    def __init__(
        self, root: Path, operation: str, run: Callable[[list[str], int], None] = command
    ) -> None:
        self.root = root
        self.operation = operation
        self.directory = operation_directory(root, operation)
        self.run = run
        self.status_path = self.directory / "status.json"

    def record(self, phase: str, **details: object) -> dict:
        result = {
            "schema_version": 1,
            "operation": self.operation,
            "phase": phase,
            "updated_at": datetime.now(UTC).isoformat(),
            **details,
        }
        write_json(self.status_path, result)
        with (self.directory / "events.jsonl").open("a", encoding="utf-8") as stream:
            os.chmod(stream.name, 0o600)
            stream.write(json.dumps(result, sort_keys=True) + "\n")
        return result

    def activate(self) -> None:
        self.run(["systemctl", "enable", UNIT], 20)
        self.run(["systemctl", "reset-failed", UNIT], 20)
        self.run(["systemctl", "restart", UNIT], 240)
        self.run([SUPERVISOR, "wait", "notebook", "120"], 135)

    def restore(self, saved: Path) -> None:
        self.run(["systemctl", "stop", UNIT], 45)
        for name in (*ACTIVE, *PREVIOUS):
            remove(self.root / name)
            if (saved / name).exists():
                copy(saved / name, self.root / name)
        self.activate()
        if identity(self.root) != identity(saved):
            raise RuntimeError("restored deployment differs from retained state")

    def execute(self) -> dict:
        import fcntl  # Linux host only; portable controller imports stay Airflow-free.

        os.umask(0o077)
        with (self.root / ".deployment.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RuntimeError("another notebook deployment is running") from exc
            if self.status_path.exists():
                status = json.loads(self.status_path.read_text())
                if status["phase"] in TERMINAL:
                    return status  # Repeat submission never repeats a mutation.
                raise RuntimeError("incomplete operation requires explicit recovery")
            for path in self.directory.parent.glob("*/status.json"):
                if json.loads(path.read_text())["phase"] not in TERMINAL:
                    raise RuntimeError("an unresolved notebook operation blocks deployment")
            request = json.loads((self.directory / "request.json").read_text())
            payload = self.directory / "payload"
            try:
                if request["schema_version"] != 1 or request["operation"] != self.operation:
                    raise ValueError("invalid deployment request")
                if (
                    hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
                    != request["runner_sha256"]
                ):
                    raise ValueError("deployment runner changed")
                if identity(self.root) != request["expected_state"]:
                    raise ValueError("active deployment changed; prepare a new operation")
                if request["mode"] == "rollback":
                    payload.mkdir(mode=0o700)
                    for source, target in zip(
                        PREVIOUS, ("compose", "runtime.env", ".env.tag"), strict=True
                    ):
                        copy(self.root / source, payload / target)
                    runtime = dict(
                        line.split("=", 1)
                        for line in (payload / "runtime.env").read_text().splitlines()
                        if "=" in line and not line.startswith("#")
                    )
                    evidence = (payload / ".env.tag").read_text() + f"RELEASE_ID={self.operation}\n"
                    if fingerprint := runtime.get("RP_CONFIG_FINGERPRINT"):
                        evidence += f"RP_CONFIG_FINGERPRINT={fingerprint}\n"
                    (payload / ".release-evidence").write_text(evidence)
                    file_hashes(payload)
                elif request["mode"] != "deploy" or file_hashes(payload) != request["files"]:
                    raise ValueError("deployment payload changed")
                # This path upgrades an accepted existing notebook role only.
                for name in ("compose", "runtime.env", ".env.tag"):
                    if not (self.root / name).exists() or not (payload / name).exists():
                        raise ValueError("an accepted notebook deployment is required")
                # Verify all paths before any service/layout mutation.
                identity(self.root)
            except (KeyError, ValueError) as exc:
                return self.record("rejected", error=str(exc))
            saved = self.directory / "saved"
            saved.mkdir(mode=0o700)
            for name in (*ACTIVE, *PREVIOUS):
                if (self.root / name).exists():
                    copy(self.root / name, saved / name)
            self.record("prepared", previous_state=identity(saved))
            mutated = False
            try:
                for name, target in (
                    ("compose", "compose.candidate"),
                    ("runtime.env", "runtime.candidate.env"),
                    (".env.tag", ".env.candidate-tag"),
                ):
                    remove(self.root / target)
                    copy(payload / name, self.root / target)
                self.run(
                    [
                        "env",
                        "JARVIS_START_TIMEOUT_SECONDS=900",
                        SUPERVISOR,
                        "candidate-preflight",
                        "notebook",
                    ],
                    930,
                )
                self.record("activating", previous_state=identity(saved))
                mutated = True
                self.run(["systemctl", "stop", UNIT], 45)
                for name in ACTIVE:
                    remove(self.root / name)
                for name in ("compose", "runtime.env", ".env.tag"):
                    copy(payload / name, self.root / name)
                self.activate()
                # Log transport is not a precondition for restoring an unhealthy role.
                self.run(["journalctl", "-u", UNIT, "-n", "20", "--no-pager"], 10)
                for old, name in zip(PREVIOUS, ("compose", "runtime.env", ".env.tag"), strict=True):
                    remove(self.root / old)
                    copy(saved / name, self.root / old)
                copy(payload / ".release-evidence", self.root / ".release-evidence")
                return self.record("committed", active_state=identity(self.root))
            except Exception as exc:
                error = type(exc).__name__
                if mutated:
                    self.record("rolling_back", error=error)
                    try:
                        self.restore(saved)
                    except Exception as recovery_error:
                        return self.record(
                            "recovery_required",
                            error=error,
                            recovery_error=type(recovery_error).__name__,
                        )
                    return self.record("rolled_back", error=error, active_state=identity(self.root))
                return self.record("rejected", error=error)


def main() -> None:
    if len(sys.argv) == 2 and sys.argv[1] == "inspect":
        print(json.dumps({"state": identity(ROOT)}))
        return
    if len(sys.argv) != 3 or sys.argv[1] not in {"execute", "status"}:
        raise SystemExit("usage: notebook_transaction.py inspect | execute/status OPERATION")
    transaction = Transaction(ROOT, sys.argv[2])
    if sys.argv[1] == "status":
        status = (
            json.loads(transaction.status_path.read_text())
            if transaction.status_path.exists()
            else {"operation": transaction.operation, "phase": "not_started"}
        )
    else:

        def interrupted(_signum: int, _frame: object) -> None:
            raise InterruptedError("host transaction interrupted")

        signal.signal(signal.SIGTERM, interrupted)
        status = transaction.execute()
    print(json.dumps(status, sort_keys=True))
    if status["phase"] != "committed" and sys.argv[1] == "execute":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
