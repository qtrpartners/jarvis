import json
import subprocess
from pathlib import Path

import pytest

from scripts import cold_rehearsal_guest as guest


@pytest.fixture
def guest_model(tmp_path, monkeypatch):
    calls = []
    state = {"ro": True, "filesystem_clean": True}
    original_path = Path
    monkeypatch.setattr(
        guest,
        "Path",
        lambda value: (
            tmp_path / "mount" if value == "/run/jarvis-cold-rehearsal" else original_path(value)
        ),
    )

    def run(args, **kwargs):
        calls.append(args)
        if args[0] == "systemctl" and args[1] == "is-active":
            return subprocess.CompletedProcess(args, 3)
        if args[:2] == ["blockdev", "--setrw"]:
            state["ro"] = False
        if args[:2] == ["blockdev", "--setro"]:
            state["ro"] = True
        return subprocess.CompletedProcess(args, 0, stdout="masked\n", stderr="")

    def output(args):
        calls.append(args)
        if args[0] == "lsblk":
            return json.dumps({"blockdevices": [{"path": "/dev/sdz1", "fstype": "ext4"}]})
        if args[0] == "blockdev":
            return "1" if state["ro"] else "0"
        if args[0] == "dumpe2fs":
            return (
                "Filesystem state: clean\nFilesystem features: has_journal\n"
                if state["filesystem_clean"]
                else "Filesystem state: clean\nFilesystem features: needs_recovery\n"
            )
        raise AssertionError("Unexpected synthetic command")

    monkeypatch.setattr(guest.subprocess, "run", run)
    monkeypatch.setattr(guest, "command", output)
    monkeypatch.setattr(guest.reader, "inventory", lambda root, role: {"role": role})
    monkeypatch.setattr(guest.masks, "plan", lambda root: {"units": {}})
    return calls, state


def test_inventory_never_enables_clone_writes(guest_model):
    calls, _ = guest_model
    result = guest.collect_or_rehearse("control", "inventory")
    assert not result["clone_writes_performed"]
    assert not [c for c in calls if c[:2] == ["blockdev", "--setrw"]]
    assert any(c[0] == "mount" and "ro,noload,nodev,nosuid,noexec" in c for c in calls)


def test_changed_inventory_blocks_write_mode_and_cleans_mount(guest_model):
    calls, state = guest_model
    with pytest.raises(ValueError, match="prior inert-copy inventory"):
        guest.collect_or_rehearse("control", "rehearse", "a" * 64)
    assert state["ro"]
    assert not [c for c in calls if c[:2] == ["blockdev", "--setrw"]]
    assert any(c[0] == "umount" for c in calls)


def test_unclean_copy_cannot_be_written_or_repaired(guest_model):
    calls, state = guest_model
    binding = guest.collect_or_rehearse("control", "inventory")["review_binding_sha256"]
    state["filesystem_clean"] = False
    with pytest.raises(ValueError, match="not clean"):
        guest.collect_or_rehearse("control", "rehearse", binding)
    assert not [c for c in calls if c[:2] == ["blockdev", "--setrw"]]
    assert not [c for c in calls if any("fsck" in token for token in c)]


def test_native_mask_readback_and_restore_comparison_are_required(guest_model, monkeypatch):
    calls, state = guest_model
    binding = guest.collect_or_rehearse("feed", "inventory")["review_binding_sha256"]
    mask_calls = []
    monkeypatch.setattr(
        guest.masks, "apply", lambda *a: mask_calls.append("mask") or {"result": "masked"}
    )
    monkeypatch.setattr(
        guest.masks,
        "restore_inert_copy_for_comparison",
        lambda *a: mask_calls.append("restore-inert") or {"all_preimages_match": True},
    )
    result = guest.collect_or_rehearse("feed", "rehearse", binding)
    assert mask_calls == ["mask", "restore-inert", "mask"]
    assert result["native_systemd_masks_verified"] and not result["boot_qualified"]
    assert len([c for c in calls if c[0] == "systemctl" and c[1].startswith("--root=")]) == len(
        guest.masks.MASKS
    )
    assert state["ro"]


@pytest.mark.parametrize("role,action", [("other", "inventory"), ("control", "start")])
def test_unreviewed_actions_cannot_execute_a_command(role, action, monkeypatch):
    monkeypatch.setattr(
        guest.subprocess, "run", lambda *a, **kw: pytest.fail("out-of-scope command")
    )
    with pytest.raises(ValueError):
        guest.collect_or_rehearse(role, action)
