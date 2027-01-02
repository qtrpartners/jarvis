import json
import os
from pathlib import Path

import pytest

from scripts import cold_host_inventory as inventory


def put(root, path, text):
    file = root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    return file


def test_resolves_omitted_aliases_inside_inert_root_without_exporting_values(tmp_path):
    put(
        tmp_path,
        "usr/lib/systemd/system/systemd-timesyncd.service",
        "[Service]\nExecStart=/usr/lib/systemd/systemd-timesyncd --private=NEVER-EXPORT\n"
        "Environment=TOKEN=NEVER-EXPORT\n[Install]\nWantedBy=sysinit.target\n",
    )
    local = tmp_path / "etc/systemd/system"
    local.mkdir(parents=True)
    (local / "dbus-org.freedesktop.timesync1.service").symlink_to(
        "/usr/lib/systemd/system/systemd-timesyncd.service"
    )
    result = inventory.inventory(tmp_path, "control")
    assert (
        result["previously_omitted_local_units"][0]["name"]
        == "dbus-org.freedesktop.timesync1.service"
    )
    row = next(r for r in result["units"] if r["path"].startswith("etc/"))
    assert row["resolved_path"] == "usr/lib/systemd/system/systemd-timesyncd.service"
    assert row["executables"][0]["binary"] == "/usr/lib/systemd/systemd-timesyncd"
    assert row["environment_directive_present"]
    assert "NEVER-EXPORT" not in json.dumps(result)
    assert not result["boot_safety_established"]


@pytest.mark.parametrize(
    "target", ["/etc/shadow", "/opt/research/control/runtime.env", "../../../outside.service"]
)
def test_unit_alias_cannot_open_environment_or_files_outside_units(tmp_path, target):
    local = tmp_path / "etc/systemd/system"
    local.mkdir(parents=True)
    (local / "unknown.service").symlink_to(target)
    put(tmp_path, "opt/research/control/runtime.env", "DO-NOT-OPEN=secret\n")
    put(tmp_path, "etc/shadow", "DO-NOT-OPEN\n")
    # Missing targets are inventoried, present disallowed targets must fail.
    if target.startswith("/"):
        with pytest.raises(ValueError, match="outside allowlist"):
            inventory.inventory(tmp_path, "control")
    else:
        result = inventory.inventory(tmp_path, "control")
        assert result["units"][0]["missing_target"]


def test_masks_and_dependency_links_are_recorded_without_reading_dev_null(tmp_path):
    local = tmp_path / "etc/systemd/system"
    local.mkdir(parents=True)
    (local / "docker.service").symlink_to("/dev/null")
    wants = local / "multi-user.target.wants"
    wants.mkdir()
    (wants / "docker.service").symlink_to("../docker.service")
    result = inventory.inventory(tmp_path, "feed")
    assert next(r for r in result["units"] if r["path"].endswith("system/docker.service"))["masked"]
    # The second link resolves to /dev/null inside the inert root. No helper
    # /dev/null bytes or unrelated helper filesystem are read.
    assert result["files_read"] == 0


def test_mount_map_and_compose_hashes_do_not_open_environment_or_container_config(tmp_path):
    identifier = "a" * 64
    put(
        tmp_path,
        f"var/lib/docker/containers/{identifier}/hostconfig.json",
        json.dumps(
            {
                "RestartPolicy": {"Name": "no"},
                "Binds": [
                    "/mnt/jarvis-notebooks:/home/research/notebooks:rw",
                    "research-state:/state:ro",
                ],
            }
        ),
    )
    put(tmp_path, f"var/lib/docker/containers/{identifier}/config.v2.json", "DO-NOT-OPEN")
    put(tmp_path, "opt/research/notebook/runtime.env", "DO-NOT-OPEN")
    put(
        tmp_path,
        "opt/research/notebook/compose/notebook.yml",
        "services:\n  notebook:\n    environment:\n      PASSWORD: NEVER-EXPORT\n",
    )
    put(
        tmp_path,
        "etc/fstab",
        "UUID=abc / ext4 defaults 0 1\n"
        "/dev/disk/by-id/google-notebooks /mnt/jarvis-notebooks ext4 defaults,nofail 0 2\n",
    )
    result = inventory.inventory(tmp_path, "notebook")
    assert result["containers"][0]["binds"][0]["source"] == "/mnt/jarvis-notebooks"
    assert result["containers"][0]["binds"][1]["kind"] == "volume"
    assert result["containers"][0]["binds"][1]["read_only"]
    assert result["files_read"] == 3
    assert "DO-NOT-OPEN" not in json.dumps(result) and "NEVER-EXPORT" not in json.dumps(result)
    assert result["runtime_environment_files_read"] is False


def test_secret_bearing_network_fstab_source_is_rejected_without_echoing(tmp_path):
    put(tmp_path, "etc/fstab", "user:secret@server:/share /mnt nfs defaults 0 0\n")
    with pytest.raises(ValueError, match="no raw value exported") as error:
        inventory.inventory(tmp_path, "control")
    assert "secret" not in str(error.value)


def test_hardlinked_unit_and_dependency_directory_link_are_rejected(tmp_path):
    unit = put(
        tmp_path, "etc/systemd/system/custom.service", "[Service]\nExecStart=/usr/bin/true\n"
    )
    os.link(unit, tmp_path / "elsewhere")
    with pytest.raises(ValueError, match="type/size"):
        inventory.inventory(tmp_path, "control")
    (tmp_path / "elsewhere").unlink()
    (unit.parent / "multi-user.target.wants").symlink_to("/tmp")
    with pytest.raises(ValueError, match="dependency directory"):
        inventory.inventory(tmp_path, "control")


def test_root_and_role_scope_rejected():
    with pytest.raises(ValueError):
        inventory.inventory(Path("/"), "control")
    with pytest.raises(ValueError):
        inventory.inventory(Path("/tmp"), "other")
