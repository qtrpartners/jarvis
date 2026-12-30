"""A direct retry retains all owner/time/one-shot/watchdog gates."""

import ast
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import local_schedule
import mac_clients
import resource_lease as lease
import scheduled_worker as worker


def test_signature_tools_use_absolute_macos_paths():
    module = ast.parse(Path(mac_clients.__file__).read_text())
    commands = [
        node.elts[0].value
        for node in ast.walk(module)
        if isinstance(node, ast.List)
        and node.elts
        and isinstance(node.elts[0], ast.Constant)
        and isinstance(node.elts[0].value, str)
    ]
    assert commands.count("/usr/bin/codesign") == 2
    assert commands.count("/usr/sbin/spctl") == 1
    assert "codesign" not in commands and "spctl" not in commands
    paths = local_schedule.specification()["EnvironmentVariables"]["PATH"].split(":")
    assert "/usr/sbin" in paths and "/sbin" in paths


def test_direct_worker_executes_once_without_touching_any_schedule(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(worker, "ROOT", tmp_path)
    monkeypatch.setattr(local_schedule, "verify_frozen", lambda: "a" * 64)
    checked = []
    monkeypatch.setattr(
        lease, "require_receipt", lambda *args: checked.append(args)
    )
    spawned = []

    def start(args, **kwargs):
        spawned.append(args)
        assert kwargs["start_new_session"] is True
        return SimpleNamespace(
            returncode=0, communicate=lambda timeout: (b'{"fixture":true}', b"")
        )

    monkeypatch.setattr(worker.subprocess, "Popen", start)
    monkeypatch.setattr(
        local_schedule,
        "remove_owned",
        lambda: pytest.fail("direct run must not touch a schedule"),
    )
    assert worker.main(direct=True) == 0
    assert checked and len(spawned) == 1
    assert worker.main(direct=True) == 1
    assert len(spawned) == 1


def test_direct_worker_still_rejects_without_owner_or_time_gate(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(worker, "ROOT", tmp_path)
    monkeypatch.setattr(local_schedule, "verify_frozen", lambda: "a" * 64)

    def deny(*args):
        raise RuntimeError("OwnerOrTimeDenied")

    monkeypatch.setattr(lease, "require_receipt", deny)
    monkeypatch.setattr(
        worker.subprocess, "Popen", lambda *a, **k: pytest.fail("unapproved retry")
    )
    assert worker.main(direct=True) == 1
    assert not (tmp_path / "scheduled-worker-claim.json").exists()
    result = json.loads((tmp_path / "scheduled-worker-result.json").read_text())
    assert result["qualification_completed"] is False
    assert result["automatic_retry"] is False
