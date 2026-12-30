"""Invoke the approved frozen lease once; future execution still rechecks every gate."""

import hashlib
import json
import os
import signal
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import local_schedule
import resource_lease as lease

ROOT = Path(__file__).resolve().parent


def main(*, direct=False):
    os.umask(0o077)
    result = {
        "started_at": datetime.now(UTC).isoformat(),
        "worker_invocations": 1,
        "qualification_completed": False,
    }
    try:
        sha = local_schedule.verify_frozen()
        lease.require_receipt(ROOT, sha)
        with (ROOT / "scheduled-worker-claim.json").open("x") as stream:
            json.dump(
                {"manifest_sha256": sha, "claimed_at": result["started_at"]}, stream
            )
        process = subprocess.Popen(
            [sys.executable, str(ROOT / "execute_candidate.py")],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        try:
            output, errors = process.communicate(timeout=2700)
        except subprocess.TimeoutExpired:
            # The provider's2100s hard stop bounds VM usage independently.
            process.send_signal(signal.SIGINT)
            try:
                output, errors = process.communicate(timeout=120)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                output, errors = process.communicate(timeout=10)
            result["local_watchdog_expired"] = True
        (ROOT / "scheduled-executor-output.json").write_bytes(output)
        (ROOT / "private-scheduled-executor.log").write_bytes(errors)
        result["exit_code"] = process.returncode
        result["qualification_completed"] = process.returncode == 0 and not result.get(
            "local_watchdog_expired"
        )
        result["executor_output_sha256"] = hashlib.sha256(output).hexdigest()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        result["error_type"] = type(error).__name__
        result["blocked_or_failed"] = True
    finally:
        result["completed_at"] = datetime.now(UTC).isoformat()
        result["automatic_retry"] = False
        result["merge_or_owner_acceptance"] = False
        (ROOT / "scheduled-worker-result.json").write_text(
            json.dumps(result, indent=2) + "\n"
        )
        print(json.dumps(result), flush=True)
        if not direct:
            local_schedule.remove_owned()
    return 0 if result["qualification_completed"] else 1


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--direct"]):
        raise SystemExit("InvalidWorkerArguments")
    raise SystemExit(main(direct=sys.argv[1:] == ["--direct"]))
