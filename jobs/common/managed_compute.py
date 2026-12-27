"""Bound interactive process lifetime with shared admission and measured activity."""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import time
from contextlib import suppress
from pathlib import Path

from jobs.common.metrics import emit
from jobs.common.profiles import ProfileError, read, verify
from jobs.common.resources import (
    Admission,
    AdmissionConfig,
    ResourceError,
    cost_labels,
    resource_class,
)


def activity(pid: int, workspace: Path) -> tuple[int, int]:
    """CPU ticks for the session and descendants, plus newest owned source save.

    Browser keepalives are deliberately not activity. Waiting kernels can idle out;
    the absolute deadline is independent of activity. Linux only, fail closed.
    """
    processes = {}
    for path in Path("/proc").glob("[0-9]*/stat"):
        try:
            fields = path.read_text().rsplit(")", 1)[1].split()
            processes[int(path.parent.name)] = (int(fields[1]), int(fields[11]) + int(fields[12]))
        except FileNotFoundError:
            continue
    descendants = {pid}
    for _ in range(len(processes)):
        added = {key for key, (parent, _) in processes.items() if parent in descendants}
        if added <= descendants:
            break
        descendants |= added
    ticks = sum(value[1] for key, value in processes.items() if key in descendants)
    latest = 0
    count = 0
    for visited, (root, directories, files) in enumerate(os.walk(workspace, followlinks=False), 1):
        if visited > 10000:
            raise ResourceError("workspace activity directory scan exceeds its bound")
        directories[:] = [
            d
            for d in directories
            if d not in {".git", ".venv", "__pycache__", ".ipynb_checkpoints"}
            and not (Path(root) / d).is_symlink()
        ]
        for name in files:
            count += 1
            if count > 10000:
                raise ResourceError("workspace activity scan exceeds its bound")
            path = Path(root) / name
            if path.suffix in {".py", ".ipynb", ".toml"} and not path.is_symlink():
                latest = max(latest, path.stat().st_mtime_ns)
    return ticks, latest


def supervise(
    command: list[str],
    workspace: Path,
    ttl: float,
    idle: float,
    *,
    interval: float = 5,
    grace: float = 10,
) -> tuple[int, str]:
    if not 0 < idle <= ttl <= 7200 or not workspace.is_dir() or workspace.is_symlink():
        raise ResourceError("invalid interactive lifetime or workspace")
    stopped = False

    def stop(signum, frame):
        nonlocal stopped
        stopped = True

    previous = {sig: signal.signal(sig, stop) for sig in (signal.SIGTERM, signal.SIGINT)}
    child = None
    reason, result = "failed", 1
    try:
        child = subprocess.Popen(command, start_new_session=True)
        start = last_active = time.monotonic()
        observed = activity(child.pid, workspace)
        while child.poll() is None:
            now = time.monotonic()
            current = activity(child.pid, workspace)
            # Require 20% of one core in this interval, not accumulated timer noise.
            threshold = max(1, os.sysconf("SC_CLK_TCK") * interval * 0.2)
            if current[0] - observed[0] >= threshold or current[1] != observed[1]:
                last_active = now
            observed = current
            if stopped:
                reason, result = "cancelled", 143
                break
            if now - start >= ttl:
                reason, result = "ttl", 124
                break
            if now - last_active >= idle:
                reason, result = "idle", 124
                break
            time.sleep(min(interval, max(0.001, ttl - (now - start))))
        else:
            result = child.returncode
            reason = "complete" if result == 0 else "failed"
    finally:
        if child is not None:
            with suppress(ProcessLookupError):
                os.killpg(child.pid, signal.SIGTERM)
            with suppress(subprocess.TimeoutExpired):
                child.wait(timeout=grace)
            with suppress(ProcessLookupError):
                os.killpg(child.pid, signal.SIGKILL)
            child.wait()
        for sig, handler in previous.items():
            signal.signal(sig, handler)
    return result, reason


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--resource", required=True)
    parser.add_argument("--ttl", type=int, required=True)
    parser.add_argument("--idle", type=int, required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    config = AdmissionConfig.from_env()
    identity = read()
    verify(identity)
    identity.allows(args.resource)
    if (
        not config.managed
        or not command
        or not 0 < args.idle <= args.ttl <= resource_class(args.resource)["timeout_seconds"]
    ):
        raise ResourceError("interactive compute requires managed admission and bounded lifetime")
    if identity.profile == "gpu":
        from jobs.common.profiles import workload

        workload("gpu")
    labels = cost_labels(args.resource)
    admission = Admission(config)
    attempt = None
    try:
        attempt = admission.acquire(args.resource, labels)
        emit("resource_attempts", 1, job="research", state="admitted", resource_class=args.resource)
        from jobs.common.research.meter import cgroup_sample
        from jobs.common.research.observability import record_usage

        observed, started = cgroup_sample(), time.monotonic()
        code, reason = supervise(command, args.workspace, args.ttl, args.idle)
        admission.finish(attempt, reason)
        record_usage(observed, time.monotonic() - started, args.resource, attempt)
        emit("resource_attempts", 1, job="research", state=reason, resource_class=args.resource)
        print(json.dumps({"attempt": attempt, "outcome": reason, **labels}), flush=True)
        return code
    finally:
        # Interrupted or failed accounting retains the original reservation/charge.
        admission.close()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ResourceError, ProfileError):
        raise SystemExit("managed compute rejected execution") from None
