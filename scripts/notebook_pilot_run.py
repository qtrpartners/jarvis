"""Bounded local pilot job: real collection, review packet, then self-retirement."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path


def retire(plan: dict) -> None:
    label = plan["launch_agent_label"]
    path = Path(plan["launch_agent_path"])
    expected = Path.home() / "Library/LaunchAgents" / (label + ".plist")
    if path != expected or not re.fullmatch(r"com\.qtrpartners\.jarvis\.jpr030-[a-z0-9-]+", label):
        raise ValueError("only this pilot's own LaunchAgent may be retired")
    if path.exists():
        payload = plistlib.loads(path.read_bytes())
        if (
            payload["Label"] != label
            or str(Path(__file__).resolve()) not in payload["ProgramArguments"]
        ):
            raise ValueError("LaunchAgent identity differs")
        path.unlink()
        subprocess.Popen(
            ["/bin/launchctl", "bootout", f"gui/{os.getuid()}/{label}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )


def notify(message: str) -> bool:
    # A local notification request is not evidence that a human saw or accepted it.
    try:
        result = subprocess.run(
            [
                "/usr/bin/osascript",
                "-e",
                "display notification " + json.dumps(message) + ' with title "Jarvis pilot"',
            ],
            capture_output=True,
            timeout=15,
        )
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--observations", required=True, type=Path)
    parser.add_argument("--drills", required=True, type=Path)
    parser.add_argument("--packet", required=True, type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    plan = json.loads(args.plan.read_text())
    if set(plan["workflow_sha256"]) != {
        "notebook_pilot_run.py",
        "notebook_pilot_packet.py",
        "notebook_pilot.py",
    }:
        raise ValueError("all workflow source identities are required")
    for name, expected in plan["workflow_sha256"].items():
        if hashlib.sha256((Path(__file__).parent / name).read_bytes()).hexdigest() != expected:
            raise ValueError("pinned workflow changed; reconcile before running")
    today = datetime.now(UTC).date().isoformat()
    expired = today > max(plan["working_dates"])
    result = {"collected": False, "reason": "outside_approved_working_dates"}
    failed = False
    if today in plan["working_dates"]:
        if __package__:
            from scripts.notebook_pilot_observe import observe, read_plan
        else:
            from notebook_pilot_observe import observe, read_plan
        try:
            result = observe(read_plan(args.plan), args.observations)
        except Exception as error:
            result = {"collected": False, "error_type": type(error).__name__}
            failed = True
    packet_script = Path(__file__).with_name("notebook_pilot_packet.py")
    command = [
        sys.executable,
        str(packet_script),
        "--plan",
        str(args.plan),
        "--observations",
        str(args.observations),
        "--drills",
        str(args.drills),
        "--output",
        str(args.packet),
    ]
    review = args.packet / "review.json"
    if review.exists():
        command += ["--review", str(review)]
    packet = subprocess.run(command, capture_output=True, text=True, timeout=60)
    if packet.returncode:
        raise RuntimeError("review packet generation failed")
    status = json.loads(packet.stdout)
    result.update(
        {
            "actual_observation_days": status["actual_observation_days"],
            "accepted": status["accepted"],
            "review_packet": str(args.packet / "REVIEW.md"),
        }
    )
    if failed or (status["measurements_qualified"] and not status["accepted"]):
        result["local_notification_requested"] = notify(
            "JPR-030 observation needs attention. Inspect the private review packet."
            if failed
            else "Five measured JPR-030 days are ready for Joshua Myers to review."
        )
    args.packet.mkdir(mode=0o700, parents=True, exist_ok=True)
    (args.packet / "last-job.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, sort_keys=True), flush=True)
    if expired:
        retire(plan)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
