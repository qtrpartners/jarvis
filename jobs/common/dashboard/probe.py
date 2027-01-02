"""Fixed, leased candidate check inside the exact isolated runtime image."""

from __future__ import annotations

import hashlib
import json
import os
import runpy
import secrets
import subprocess
import sys
import time
from contextlib import redirect_stderr, redirect_stdout
from datetime import UTC, datetime
from pathlib import Path

import httpx

from jobs.common.dashboard.descriptor import SOURCE
from jobs.common.dashboard.pins import session_prefix
from jobs.common.data_access.contracts import canonical_json
from jobs.common.profiles import ProfileIdentity, verify
from jobs.common.research.models import ResearchError

STAGE = "authority"


def error_kind(error):
    value = type(error).__name__
    return (
        value
        if value
        in {
            "PermissionError",
            "FileNotFoundError",
            "ResearchError",
            "WorkspaceError",
            "ValueError",
            "TypeError",
            "KeyError",
            "AttributeError",
            "NameError",
            "OperationalError",
            "InsufficientPrivilege",
            "TimeoutError",
        }
        else "Unavailable"
    )


def check():
    global STAGE
    from jobs.common.dashboard.runtime import Context, permission

    body, claims = permission()
    context = Context()
    token = secrets.token_urlsafe(32)
    token_file = Path("/tmp/jarvis-dashboard-token")
    token_file.write_text(token)
    token_file.chmod(0o600)
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "jobs.common.dashboard.launcher",
            "--port",
            "2718",
            "--token-file",
            str(token_file),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        STAGE = "authentication"
        deadline = time.monotonic() + context.release.limits.cold_seconds
        with httpx.Client(trust_env=False, timeout=1, follow_redirects=False) as client:
            url = "http://127.0.0.1:2718/candidate" + session_prefix(claims["session_id"]) + "/"
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise ResearchError("dashboard candidate exited")
                try:
                    anonymous = client.get(url)
                    authenticated = client.get(url, headers={"Authorization": "Bearer " + token})
                    if (
                        anonymous.status_code in {302, 303, 307, 401, 403}
                        and authenticated.status_code == 200
                    ):
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.1)
            else:
                raise ResearchError("dashboard candidate readiness timed out")
        # Execute the sealed native notebook as well as its declared governed
        # query. Neither author-controlled output nor errors enter probe logs.
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            STAGE = "notebook"
            runpy.run_path(str(SOURCE / context.release.entrypoint))["app"].run()
            STAGE = "query"
            metrics = context.query(context.release.readiness_parameters)
        STAGE = "result"
        digest = hashlib.sha256(canonical_json(metrics)).hexdigest()
        if digest != context.release.readiness_metrics_sha256:
            raise ResearchError("dashboard candidate result mismatch")
        permission()
        return {"candidate": body["candidate"], "authenticated": True, "metrics_sha256": digest}
    finally:
        context.close()
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=2)
        token_file.unlink(missing_ok=True)


def main():
    if sys.argv[1:] == ["--child"]:
        try:
            value = check()
        except Exception as error:
            print(json.dumps({"stage": STAGE, "kind": error_kind(error)}), file=sys.stderr)
            raise SystemExit(1) from None
        print(json.dumps(value, sort_keys=True))
        return 0
    if sys.argv[1:] or os.geteuid() != 0:
        raise SystemExit("trusted candidate watchdog required")
    bundle = Path("/run/workspace")
    descriptor = json.loads((bundle / "dashboard.json").read_bytes())
    claims = descriptor["claims"]
    verify(ProfileIdentity.model_validate(claims["profile"]))
    seconds = (datetime.fromisoformat(claims["deadline"]) - datetime.now(UTC)).total_seconds()
    if not 0 < seconds <= 120 or claims["uid"] < 100001:
        return 1
    for directory in ("/scratch", "/home/workspace"):
        if Path(directory).stat().st_uid != claims["uid"]:
            raise ResearchError("candidate scratch ownership differs from its descriptor")
    env = {key: value for key, value in os.environ.items() if key in {"PATH", "LANG", "LC_ALL"}}
    env.update(json.loads((bundle / "environment.json").read_bytes()))
    env.update(
        HOME="/home/workspace",
        USER=claims["username"],
        LOGNAME=claims["username"],
        PYTHONPATH="/app",
        PYTHONNOUSERSITE="1",
        JUPYTERHUB_USER=descriptor["account"],
        JUPYTERHUB_SERVICE_PREFIX="/candidate/",
        JUPYTERHUB_PUBLIC_URL="http://127.0.0.1:2718/",
    )
    # The trusted parent retains the lease independently of CLI/Hub lifetime.
    # The child cannot signal it; process-group termination also stops Marimo
    # and query workers. Docker's init reaps any orphaned descendants.
    child = subprocess.Popen(
        [sys.executable, "-m", "jobs.common.dashboard.probe", "--child"],
        env=env,
        user=claims["uid"],
        group=claims["uid"],
        extra_groups=[],
        cwd="/tmp",
        start_new_session=True,
        umask=0o077,
    )
    try:
        return child.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        import signal

        os.killpg(child.pid, signal.SIGKILL)
        child.wait(timeout=5)
        return 124


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(json.dumps({"stage": "watchdog", "kind": error_kind(error)}), file=sys.stderr)
        raise SystemExit(1) from None
