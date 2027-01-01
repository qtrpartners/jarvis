import hashlib
import json
import shutil

import pytest

from scripts import maintenance_copy_contract as contract
from scripts import maintenance_copy_offline as offline
from tests.test_scripts.test_maintenance_copy_boot import payload
from tests.test_scripts.test_maintenance_copy_contract import layout


def resources(identity):
    prefix = "jarvis-forward-1234abcd"
    name = prefix + "-control"
    helper = {
        "name": prefix + "-helper",
        "id": "987",
        "status": "RUNNING",
        "disks": [
            {
                "deviceName": "copy-control",
                "mode": "READ_WRITE",
                "autoDelete": False,
                "source": "https://www.googleapis.com/compute/v1/projects/qtr-jarvis-prod/zones/us-central1-a/disks/"
                + name,
            }
        ],
    }
    disk = {
        "id": identity["copy_disk_id"],
        "sourceDiskId": identity["source_disk_id"],
        "name": name,
        "sizeGb": "30",
        "users": [
            "https://www.googleapis.com/compute/v1/projects/qtr-jarvis-prod/zones/us-central1-a/instances/"
            + prefix
            + "-helper"
        ],
    }
    return helper, disk


@pytest.mark.parametrize(
    "change", ["original", "source", "name", "helper", "users", "boot", "delete", "device"]
)
def test_wrong_cloud_identity_cannot_select_any_native_device(tmp_path, change):
    _, identity, _, _ = layout(tmp_path)
    helper, disk = resources(identity)
    if change == "original":
        disk["id"] = identity["source_disk_id"]
    elif change == "source":
        disk["sourceDiskId"] = "999"
    elif change == "name":
        disk["name"] = "production-control"
    elif change == "helper":
        helper["name"] = "production-control"
    elif change == "users":
        disk["users"].append("another-VM")
    elif change == "boot":
        helper["disks"][0]["boot"] = True
    elif change == "delete":
        helper["disks"][0]["autoDelete"] = True
    else:
        helper["disks"][0]["deviceName"] = "original-control"
    with pytest.raises(ValueError):
        offline.prove_attachment("jarvis-forward-1234abcd", "control", helper, disk, identity)


@pytest.fixture
def mounted(tmp_path):
    backing, identity, hashes, binding = layout(tmp_path)
    helper, disk = resources(identity)
    request = {
        "role": "control",
        "prefix": "jarvis-forward-1234abcd",
        "identity": identity,
        "inventory_sha256": binding,
        "compose_hashes": hashes,
        "action": "stage",
    }
    state = {"ro": True, "clean": True, "unmount_failure": False, "write_failure": False}
    calls = []

    def command(args):
        calls.append(args)
        if args[0] == "systemctl":
            return "masked" if "is-enabled" in args else "inactive"
        if args[:2] == ["blockdev", "--setro"]:
            state["ro"] = True
        elif args[:2] == ["blockdev", "--setrw"]:
            state["ro"] = False
        elif args[:2] == ["blockdev", "--getro"]:
            return "1" if state["ro"] else "0"
        elif args[0] == "lsblk":
            return json.dumps({"blockdevices": [{"path": "/dev/sdz1", "fstype": "ext4"}]})
        elif args[0] == "dumpe2fs":
            return (
                "Filesystem state: " + ("clean" if state["clean"] else "not clean") + "\n"
                "Filesystem UUID: "
                + identity["filesystem_uuid"]
                + "\nFilesystem features: has_journal\n"
            )
        elif args[0] == "mount":
            shutil.copytree(backing, args[-1], dirs_exist_ok=True, symlinks=True)
            if args[-3].startswith("rw") and state["write_failure"]:
                raise OSError("mount failed")
        elif args[0] == "umount":
            if state["unmount_failure"]:
                raise OSError("unmount failed")
            shutil.rmtree(backing)
            shutil.copytree(args[1], backing, symlinks=True)
            for child in __import__("pathlib").Path(args[1]).iterdir():
                if child.is_dir() and not child.is_symlink():
                    shutil.rmtree(child)
                else:
                    child.unlink()
        return ""

    files, source_hashes = payload()
    archive = tmp_path / "postgres.tar"
    archive.write_bytes(b"synthetic-database-archive")
    request["postgres_tar_sha256"] = hashlib.sha256(archive.read_bytes()).hexdigest()

    def run():
        return offline.stage(
            request,
            helper,
            disk,
            files,
            source_hashes,
            command=command,
            mount_base=tmp_path / "mount",
            postgres_archive=archive,
        )

    return run, state, calls, request, backing


def test_actual_files_survive_native_mount_stage_and_final_kernel_readonly(mounted):
    run, state, calls, _, backing = mounted
    result = run()
    assert result["configuration_preservation"]["all10masked"]
    assert state["ro"]
    document = json.loads((backing / contract.CONTRACT).read_text())
    assert contract.verify_preservation(backing, document)["all10masked"]
    assert sum(c[:2] == ["blockdev", "--setrw"] for c in calls) == 1


def test_inventory_only_has_no_rw_transition(mounted):
    run, state, calls, request, _ = mounted
    request["action"] = "inspect"
    assert not run()["clone_writes_performed"]
    assert state["ro"] and not any(c[:2] == ["blockdev", "--setrw"] for c in calls)


def test_incomplete_archive_cannot_publish_boot_readiness(mounted):
    run, state, _, request, backing = mounted
    request["postgres_tar_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="archive hash"):
        run()
    assert state["ro"]
    assert not (backing / "var/lib/jarvis-copy-rehearsal/offline-complete.json").exists()
    document = json.loads((backing / contract.CONTRACT).read_text())
    assert contract.verify_preservation(backing, document)["all10masked"]


@pytest.mark.parametrize("failure", ["clean", "binding", "unmount_failure"])
def test_failure_before_write_always_attempts_kernel_readonly(mounted, failure):
    run, state, calls, request, _ = mounted
    if failure == "binding":
        request["inventory_sha256"] = "0" * 64
    elif failure == "clean":
        state["clean"] = False
    else:
        state["unmount_failure"] = True
    with pytest.raises((ValueError, OSError)):
        run()
    assert state["ro"]
    assert sum(c[:2] == ["blockdev", "--setro"] for c in calls) == 2
    assert not any(c[:2] == ["blockdev", "--setrw"] for c in calls)
