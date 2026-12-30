import json
import subprocess
import time
from pathlib import Path

import pytest

import cleanup_guest


@pytest.mark.parametrize("foreign_home,duplicate", [(True, False), (False, True)])
def test_cleanup_stops_before_mutation_for_foreign_or_ambiguous_VM(
    monkeypatch, tmp_path, foreign_home, duplicate
):
    plan = json.loads((Path(__file__).parent / "plan.json").read_text())
    monkeypatch.setattr(cleanup_guest, "ROOT", tmp_path)
    monkeypatch.setattr(cleanup_guest, "require_owner", lambda root: plan)
    now = time.time()
    (tmp_path / "cleanup-window.json").write_text(
        json.dumps({"started_at_epoch": now, "deadline_epoch": now + 300})
    )
    commands = []
    row = {
        "ID": plan["vm_uuid"],
        "Name": plan["vm_name"],
        "Home": "/unrelated/foreign.macvm" if foreign_home else plan["vm_parent"] + "/owned.macvm",
        "State": "running",
    }

    def fake_run(args, **kwargs):
        commands.append(args)
        assert args[1] == "list", "Foreign/ambiguous readback must never reach a mutation"
        value = [row, row] if duplicate else [row]
        return subprocess.CompletedProcess(args, 0, json.dumps(value).encode(), b"")

    monkeypatch.setattr(cleanup_guest.subprocess, "run", fake_run)
    with pytest.raises(RuntimeError, match="ForeignVMStorage|AmbiguousTaskGuest"):
        cleanup_guest.main()
    assert commands
    assert not (tmp_path / "local-cleanup-result.json").exists()


@pytest.mark.parametrize("expired,extension", [(True, 0), (False, 1)])
def test_cleanup_cannot_reset_or_expand_its_original_window(
    monkeypatch, tmp_path, expired, extension
):
    plan = json.loads((Path(__file__).parent / "plan.json").read_text())
    start = time.time() - (400 if expired else 0)
    (tmp_path / "cleanup-window.json").write_text(
        json.dumps({"started_at_epoch": start, "deadline_epoch": start + 300 + extension})
    )
    monkeypatch.setattr(cleanup_guest, "ROOT", tmp_path)
    monkeypatch.setattr(cleanup_guest, "require_owner", lambda root: plan)
    calls = []
    monkeypatch.setattr(cleanup_guest.subprocess, "run", lambda *args, **kwargs: calls.append(args))
    with pytest.raises(
        RuntimeError, match="OriginalCleanupReservationExhausted|CleanupWindowScopeChanged"
    ):
        cleanup_guest.main()
    assert calls == []
