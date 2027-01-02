import hashlib
import json

import pytest

from scripts import maintenance_copy_boot as boot
from scripts import maintenance_copy_contract as contract
from tests.test_scripts.test_maintenance_copy_contract import layout


def payload():
    files = {"scripts/" + n + ".py": ("# " + n + "\n").encode() for n in boot.SOURCE_MODULES}
    return files, {p: hashlib.sha256(v).hexdigest() for p, v in files.items()}


@pytest.mark.parametrize("role", contract.ROLES)
def test_full_offline_stage_preserves_config_and_rotates_only_copy_identity(tmp_path, role):
    root, identity, hashes, binding = layout(tmp_path, role)
    (root / "etc/ssh").mkdir()
    (root / "etc/ssh/ssh_host_ed25519_key").write_text("synthetic-private-key")
    files, source_hashes = payload()
    result = boot.stage_copy(root, role, identity, hashes, binding, "a" * 32, files, source_hashes)
    assert result["configuration_preservation"]["all10masked"]
    assert result["copied_host_key_files_removed"] == 1
    assert not result["copy_boot_performed"]
    assert not (root / "etc/ssh/ssh_host_ed25519_key").exists()
    assert (root / "etc/cloud/cloud-init.disabled").is_file()
    config = json.loads((root / "opt/jarvis-copy-rehearsal/bootstrap.json").read_text())
    assert config["copy_contract_sha256"] == result["offline_contract"]["contract_sha256"]
    assert "199.36.153.4" in (root / "etc/hosts").read_text()
    assert "synthetic-private-key" not in json.dumps(result)
    assert "DO-NOT-EXPORT" not in json.dumps(result)


@pytest.mark.parametrize(
    "route",
    [
        "etc/rc.local",
        "etc/systemd/system-generators/custom",
        "var/spool/cron/crontabs/root",
        "etc/cron.daily/custom",
    ],
)
def test_unknown_startup_route_stops_before_mask_or_payload_write(tmp_path, route):
    root, identity, hashes, binding = layout(tmp_path)
    path = root / route
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("unreviewed startup")
    files, source_hashes = payload()
    with pytest.raises(ValueError):
        boot.stage_copy(root, "control", identity, hashes, binding, "a" * 32, files, source_hashes)
    assert not (root / contract.CONTRACT).exists()
    assert not (root / "opt/jarvis-copy-rehearsal").exists()


def test_scheduled_package_bytes_checked_and_modified_bytes_rejected(tmp_path):
    root, *_ = layout(tmp_path)
    path = root / "etc/cron.daily/logrotate"
    path.parent.mkdir()
    raw = b"# synthetic package script\n"
    path.write_bytes(raw)
    info = root / "var/lib/dpkg/info"
    info.mkdir(parents=True)
    (info / "logrotate.md5sums").write_text(
        hashlib.md5(raw, usedforsecurity=False).hexdigest() + "  etc/cron.daily/logrotate\n"
    )
    assert boot.boot_surface(root)["installed_package_consistency_only"]
    path.write_bytes(raw + b"changed\n")
    with pytest.raises(ValueError, match="unreviewed or modified"):
        boot.boot_surface(root)


@pytest.mark.parametrize("directive", ["HostKey /outside/key", "HostCertificate /etc/ssh/old-cert"])
def test_custom_host_identity_blocks_boot(tmp_path, directive):
    root, *_ = layout(tmp_path)
    (root / "etc/ssh").mkdir()
    (root / "etc/ssh/sshd_config").write_text(directive + "\n")
    with pytest.raises(ValueError):
        boot.boot_surface(root)


@pytest.mark.parametrize("change", ["missing", "hash", "path"])
def test_source_inventory_rejected_before_any_write(tmp_path, change):
    root, identity, hashes, binding = layout(tmp_path)
    files, source_hashes = payload()
    if change == "missing":
        files.pop("scripts/__init__.py")
        source_hashes.pop("scripts/__init__.py")
    elif change == "hash":
        source_hashes["scripts/__init__.py"] = "0" * 64
    else:
        files["../arbitrary"] = b"x"
        source_hashes["../arbitrary"] = hashlib.sha256(b"x").hexdigest()
    with pytest.raises(ValueError):
        boot.stage_copy(root, "control", identity, hashes, binding, "a" * 32, files, source_hashes)
    assert not (root / contract.CONTRACT).exists()


def test_late_stage_failure_never_restores_unsafe_units_or_claims_boot_ready(tmp_path, monkeypatch):
    root, identity, hashes, binding = layout(tmp_path)
    files, source_hashes = payload()
    original = boot.write_owned

    def fail(root, relative, raw, mode=0o600):
        if relative == "etc/hostname":
            raise OSError("injected disk failure")
        return original(root, relative, raw, mode)

    monkeypatch.setattr(boot, "write_owned", fail)
    with pytest.raises(OSError):
        boot.stage_copy(root, "control", identity, hashes, binding, "a" * 32, files, source_hashes)
    document = json.loads((root / contract.CONTRACT).read_text())
    assert contract.verify_preservation(root, document)["all10masked"]
    assert not (root / "var/lib/jarvis-copy-rehearsal/staging.json").exists()
