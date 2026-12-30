"""One user LaunchAgent; no cloud scheduler or recurring qualification starts."""

import hashlib
import json
import os
import plistlib
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import resource_lease as lease

ROOT = Path(__file__).resolve().parent
LABEL = "com.qtrpartners.jarvis.dash006.20261230.46add40"
SCHEDULED = datetime(2026, 12, 30, 0, 1, tzinfo=UTC)
PYTHON = "/Users/josh/Projects/jarvis-research-integrated-acceptance/.venv/bin/python"


def specification(host_zone=None):
    local = SCHEDULED.astimezone(host_zone)
    return {
        "Label": LABEL,
        "ProgramArguments": [PYTHON, str(ROOT / "scheduled_worker.py")],
        "WorkingDirectory": str(ROOT),
        "EnvironmentVariables": {
            "PATH": "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin",
            "PYTHONPATH": str(ROOT)
            + ":/Users/josh/Projects/jarvis-dash006-private-gcp",
        },
        "RunAtLoad": False,
        "KeepAlive": False,
        "LaunchOnlyOnce": True,
        "AbandonProcessGroup": False,
        "ProcessType": "Interactive",
        "ExitTimeOut": 30,
        "StartCalendarInterval": {
            "Month": local.month,
            "Day": local.day,
            "Hour": local.hour,
            "Minute": local.minute,
        },
        "StandardOutPath": str(ROOT / "scheduled-worker-output.json"),
        "StandardErrorPath": str(ROOT / "private-scheduled-worker.log"),
    }


def verify_frozen():
    manifest_path = ROOT / "candidate-manifest.json"
    if manifest_path.is_symlink():
        raise RuntimeError("ForeignScheduledManifest")
    sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    lease.require_receipt(ROOT, sha, check_time=False)
    manifest = json.loads(manifest_path.read_text())
    for name, binding in manifest["files"].items():
        path = ROOT / name
        if path.is_symlink() or not path.is_file():
            raise RuntimeError("ForeignScheduledSource")
        data = path.read_bytes()
        if binding != {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}:
            raise RuntimeError("ScheduledSourceChanged")
    return sha


def install():
    os.umask(0o077)
    sha = verify_frozen()
    if datetime.now(UTC) >= SCHEDULED:
        raise RuntimeError("ScheduleTimeAlreadyReachedUseApprovedDirectEntry")
    directory = Path.home() / "Library/LaunchAgents"
    if directory.is_symlink():
        raise RuntimeError("UnsafeLaunchAgentDirectory")
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / (LABEL + ".plist")
    body = plistlib.dumps(specification())
    with target.open("xb") as stream:
        stream.write(body)
    target.chmod(0o600)
    result = {
        "schedule_installed": False,
        "label": LABEL,
        "manifest_sha256": sha,
        "scheduled_UTC": SCHEDULED.isoformat(),
        "launch_agent": str(target),
        "launch_agent_sha256": hashlib.sha256(body).hexdigest(),
        "maximum_worker_invocations": 1,
        "maximum_GCP_starts": 1,
        "KeepAlive": False,
        "RunAtLoad": False,
        "cloud_scheduler_created": False,
        "Mac_must_be_awake_or_wake_within_approved_start_window": True,
    }
    (ROOT / "scheduled-start-receipt.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )
    # No RunAtLoad/KeepAlive; the worker cannot start before its UTC/owner gates.
    subprocess.run(
        ["/usr/bin/plutil", "-lint", str(target)],
        check=True,
        capture_output=True,
        timeout=10,
    )
    subprocess.run(
        ["/bin/launchctl", "bootstrap", "gui/" + str(os.getuid()), str(target)],
        check=True,
        capture_output=True,
        timeout=15,
    )
    subprocess.run(
        ["/bin/launchctl", "print", "gui/" + str(os.getuid()) + "/" + LABEL],
        check=True,
        capture_output=True,
        timeout=10,
    )
    result["schedule_installed"] = True
    (ROOT / "scheduled-start-receipt.json").write_text(
        json.dumps(result, indent=2) + "\n"
    )
    return result


def remove_owned():
    target = Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")
    receipt = ROOT / "scheduled-start-receipt.json"
    if not receipt.is_file() or receipt.is_symlink():
        raise RuntimeError("MissingOwnedScheduleReceipt")
    data = json.loads(receipt.read_text())
    if (
        target.is_symlink()
        or not target.is_file()
        or hashlib.sha256(target.read_bytes()).hexdigest()
        != data["launch_agent_sha256"]
    ):
        raise RuntimeError("ForeignLaunchAgent")
    target.unlink()
    # The result is written before unloading this one-shot job terminates it.
    subprocess.run(
        ["/bin/launchctl", "bootout", "gui/" + str(os.getuid()) + "/" + LABEL],
        check=False,
        capture_output=True,
        timeout=15,
    )


if __name__ == "__main__":
    if sys.argv[1:] != ["install"]:
        raise SystemExit("InstallActionRequired")
    print(json.dumps(install()))
