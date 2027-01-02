"""Real inert filesystem preservation; no original disk or cloud calls."""

import hashlib
import json
import os

import pytest

from scripts import cold_host_inventory as inventory
from scripts import cold_host_masks as masks
from scripts import maintenance_copy_contract as copy


def layout(tmp_path, role="control"):
    root = tmp_path / role
    units = root / "etc/systemd/system"
    units.mkdir(parents=True)
    (root / "var/lib").mkdir(parents=True)
    (root / "etc/fstab").write_text("# synthetic fixture\n")
    (units / "jarvis-compose@.service").write_text(
        "[Service]\nExecStart=/usr/local/sbin/jarvis-compose\n"
    )
    base = root / "opt/research" / role
    (base / "compose").mkdir(parents=True)
    (base / "runtime.env").write_text("PRIVATE_TOKEN=DO-NOT-EXPORT\n")
    (base / ".env.tag").write_text("IMAGE_TAG=old\n")
    raw = b"services: {}\n"
    (base / "compose" / (role + ".yml")).write_bytes(raw)
    hashes = {role + ".yml": hashlib.sha256(raw).hexdigest()}
    binding = hashlib.sha256(
        json.dumps(
            {"inventory": inventory.inventory(root, role), "preimages": masks.plan(root)},
            sort_keys=True,
        ).encode()
    ).hexdigest()
    identity = {
        "role": role,
        "source_disk_id": "123",
        "copy_disk_id": "456",
        "source_vm_id": "789",
        "copy_name": "jarvis-forward-1234abcd-" + role,
        "source_size_GiB": 30,
        "source_review_sha256": binding,
        "filesystem_uuid": "11111111-2222-3333-4444-555555555555",
    }
    return root, identity, hashes, binding


@pytest.mark.parametrize("role", copy.ROLES)
def test_preserves_private_configuration_and_every_preimage(tmp_path, role):
    root, identity, hashes, binding = layout(tmp_path, role)
    before = (root / f"opt/research/{role}/runtime.env").read_bytes()
    result = copy.prepare_copy(root, role, identity, hashes, binding, "a" * 32)
    assert result["all_original_units_masked"]
    assert not result["original_changes_authorized"]
    assert "DO-NOT-EXPORT" not in json.dumps(result)
    contract = json.loads((root / copy.CONTRACT).read_text())
    assert "DO-NOT-EXPORT" not in json.dumps(contract)
    assert not contract["boot_qualified"]
    assert copy.verify_preservation(root, contract)["all10masked"]
    assert (root / f"opt/research/{role}/runtime.env").read_bytes() == before
    assert (root / "var/lib/jarvis-cold-repair" / ("a" * 32) / "jarvis-compose@.service").is_file()


@pytest.mark.parametrize(
    "field,value",
    [
        ("copy_disk_id", "123"),
        ("source_disk_id", "0"),
        ("copy_disk_id", True),
        ("source_vm_id", "foreign"),
        ("copy_name", "production-control"),
        ("source_size_GiB", -1),
        ("source_size_GiB", True),
        ("filesystem_uuid", "unknown"),
        ("source_review_sha256", "wrong"),
        ("role", "feed"),
    ],
)
def test_unreviewed_or_original_identity_cannot_mutate(tmp_path, field, value):
    root, identity, hashes, binding = layout(tmp_path)
    identity[field] = value
    with pytest.raises(ValueError):
        copy.prepare_copy(root, "control", identity, hashes, binding, "a" * 32)
    assert not (root / copy.CONTRACT).exists()
    assert not (root / "etc/systemd/system/docker.service").exists()


def test_live_root_is_never_an_offline_copy():
    with pytest.raises(ValueError, match="inert"):
        copy.prepare_copy(__import__("pathlib").Path("/"), "control", {}, {}, "", "")


def test_preservation_rejects_later_configuration_or_mask_drift(tmp_path):
    root, identity, hashes, binding = layout(tmp_path)
    copy.prepare_copy(root, "control", identity, hashes, binding, "a" * 32)
    contract = json.loads((root / copy.CONTRACT).read_text())
    env = root / "opt/research/control/runtime.env"
    env.write_text("changed")
    with pytest.raises(ValueError, match="drift"):
        copy.verify_preservation(root, contract)


@pytest.mark.parametrize("kind", ["link", "parent_link", "hardlink", "oversize", "outside"])
def test_hash_reader_refuses_ambiguous_or_out_of_scope_paths(tmp_path, kind):
    root, _, _, _ = layout(tmp_path)
    relative = "opt/research/control/runtime.env"
    path = root / relative
    if kind == "link":
        path.unlink()
        path.symlink_to(root / "etc/fstab")
    elif kind == "parent_link":
        parent = path.parent
        moved = parent.with_name("moved")
        parent.rename(moved)
        parent.symlink_to(moved)
    elif kind == "hardlink":
        os.link(path, root / "linked")
    elif kind == "oversize":
        path.write_bytes(b"x" * (2 * 1024**2 + 1))
    else:
        relative = "etc/shadow"
    with pytest.raises(ValueError):
        copy.fingerprint(root, relative)


def test_second_prepare_cannot_overwrite_the_preserved_transaction(tmp_path):
    root, identity, hashes, binding = layout(tmp_path)
    copy.prepare_copy(root, "control", identity, hashes, binding, "a" * 32)
    original = (root / copy.CONTRACT).read_bytes()
    with pytest.raises((ValueError, FileExistsError)):
        copy.prepare_copy(root, "control", identity, hashes, binding, "b" * 32)
    assert (root / copy.CONTRACT).read_bytes() == original
