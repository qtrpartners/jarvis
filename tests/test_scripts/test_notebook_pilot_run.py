import hashlib
import json
import plistlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import notebook_pilot_run as runner


def test_retirement_removes_only_the_exact_owned_launch_agent(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    label = "com.qtrpartners.jarvis.jpr030-synthetic"
    path = tmp_path / "Library/LaunchAgents" / (label + ".plist")
    path.parent.mkdir(parents=True)
    path.write_bytes(
        plistlib.dumps(
            {
                "Label": label,
                "ProgramArguments": [str(Path(runner.__file__).resolve())],
            }
        )
    )
    calls = []
    monkeypatch.setattr(runner.subprocess, "Popen", lambda args, **kwargs: calls.append(args))
    runner.retire({"launch_agent_label": label, "launch_agent_path": str(path)})
    assert not path.exists()
    assert calls[0][:2] == ["/bin/launchctl", "bootout"]
    with pytest.raises(ValueError, match="only this pilot"):
        runner.retire({"launch_agent_label": "unrelated-job", "launch_agent_path": str(path)})


def test_expired_calendar_builds_a_packet_and_retires_without_collecting(tmp_path, monkeypatch):
    parent = Path(runner.__file__).parent
    plan = {
        "working_dates": ["2020-01-01"],
        "workflow_sha256": {
            name: hashlib.sha256((parent / name).read_bytes()).hexdigest()
            for name in ["notebook_pilot_run.py", "notebook_pilot_packet.py", "notebook_pilot.py"]
        },
    }
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan))
    packet = tmp_path / "packet"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "pilot",
            "--plan",
            str(path),
            "--observations",
            str(tmp_path / "observations"),
            "--drills",
            str(tmp_path / "drills.json"),
            "--packet",
            str(packet),
        ],
    )
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        assert args[1].endswith("notebook_pilot_packet.py")
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps(
                {
                    "actual_observation_days": 0,
                    "accepted": False,
                    "measurements_qualified": False,
                }
            ),
        )

    retired = []
    monkeypatch.setattr(runner.subprocess, "run", run)
    monkeypatch.setattr(runner, "retire", lambda p: retired.append(p))
    assert runner.main() == 0
    assert len(calls) == len(retired) == 1
    assert json.loads((packet / "last-job.json").read_text())["accepted"] is False
    assert not (tmp_path / "observations").exists()
