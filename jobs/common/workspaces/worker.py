"""Trusted root watchdog; notebook and kernels run under the approved unique UID."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path

from jobs.common.managed_compute import activity
from jobs.common.profiles import ProfileIdentity, verify
from jobs.common.workspaces.models import WorkspaceError


class DeadlineExpired(Exception):
    """Trusted lease timer interrupts even a source activity scan."""


def owned_activity(pid: int, uid: int) -> tuple[int, int]:
    # Read the private home as its owner without DAC capabilities. Real/saved UID
    # remain root, so notebook users still cannot signal this watchdog.
    try:
        os.seteuid(uid)
        return activity(pid, Path("/home/workspace"))
    finally:
        os.seteuid(0)


def run(args: list[str]) -> int:
    if os.geteuid() != 0:
        raise WorkspaceError("workspace watchdog must remain outside the user signal boundary")
    values = json.loads(Path("/run/workspace/claims.json").read_text())
    verify(ProfileIdentity.model_validate(values["profile"]))
    uid = int(values["uid"])
    if uid < 100001:
        raise WorkspaceError("invalid workspace UID")
    remaining = (datetime.fromisoformat(values["deadline"]) - datetime.now(UTC)).total_seconds()
    if remaining <= 0:
        raise WorkspaceError("workspace lease already expired")
    ttl = min(remaining, float(values["ttl_seconds"]))
    end = time.monotonic() + ttl
    env = {
        k: v
        for k, v in os.environ.items()
        if k.startswith("JUPYTERHUB_") or k in {"PATH", "LANG", "LC_ALL"}
    }
    env.update(json.loads(Path("/run/workspace/environment.json").read_text()))
    env.update(
        HOME="/home/workspace",
        USER=values["username"],
        LOGNAME=values["username"],
        JUPYTER_CONFIG_DIR="/run/workspace/jupyter",
        JUPYTER_RUNTIME_DIR="/tmp/jupyter-runtime",
        IPYTHONDIR="/tmp/ipython",
        PYTHONPATH="/app",
        PYTHONNOUSERSITE="1",
        JUPYTERHUB_SINGLEUSER_EXTENSION="1",
        RP_ANALYSIS_MODE="governed",
    )
    stopped = False

    def stop(*_):
        nonlocal stopped
        stopped = True

    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, stop)
    config = (
        "dashboard_jupyter.py"
        if values.get("kind") == "dashboard"
        else "collaboration_jupyter.py"
        if values.get("kind") == "collaboration"
        else "workspace_jupyter.py"
    )
    child = subprocess.Popen(
        ["jupyterhub-singleuser", "--config=/etc/jarvis/" + config, *args],
        env=env,
        user=uid,
        group=uid,
        extra_groups=[],
        # subprocess changes cwd before dropping UID. Keep that setup in a
        # public scratch directory; Jupyter opens its private root as the user.
        cwd="/tmp",
        start_new_session=True,
        umask=0o077,
    )
    last = time.monotonic()
    reason = "failed"
    code = 1

    def expire(*_):
        raise DeadlineExpired

    signal.signal(signal.SIGALRM, expire)
    signal.setitimer(signal.ITIMER_REAL, max(0.001, end - time.monotonic()))
    try:

        def observed_activity():
            if values.get("kind") == "dashboard":
                return 0, Path("/run/workspace/activity").stat().st_mtime_ns
            return owned_activity(child.pid, uid)

        observed = observed_activity()
        while child.poll() is None:
            now = time.monotonic()
            current = observed_activity()
            if (
                current[0] - observed[0] >= max(1, os.sysconf("SC_CLK_TCK") * 0.2)
                or current[1] != observed[1]
            ):
                last = now
            observed = current
            if stopped:
                reason = "stopped"
                code = 143
                break
            if now >= end:
                reason = "ttl"
                code = 124
                break
            if now - last >= values["idle_seconds"]:
                reason = "idle"
                code = 125
                break
            time.sleep(min(1, max(0.001, end - now)))
        else:
            reason = "stopped" if child.returncode == 0 else "failed"
            code = 0 if child.returncode == 0 else 1
    except DeadlineExpired:
        reason, code = "ttl", 124
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        with suppress(ProcessLookupError):
            os.killpg(child.pid, signal.SIGTERM)
        with suppress(subprocess.TimeoutExpired):
            child.wait(timeout=5)
        # Terminate the whole user process tree by UID, including detached descendants.
        for item in Path("/proc").glob("[0-9]*/status"):
            try:
                if int(item.read_text().split("Uid:", 1)[1].split()[0]) == uid:
                    with suppress(ProcessLookupError):
                        os.kill(int(item.parent.name), signal.SIGKILL)
            except FileNotFoundError:
                pass
        child.wait()
        print(
            "WORKSPACE_EXIT " + json.dumps({"id": values["session_id"], "state": reason}),
            flush=True,
        )
    return code


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))
