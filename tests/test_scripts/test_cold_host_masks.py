import json
import os

import pytest

from scripts import cold_host_masks as masks


@pytest.fixture
def inert(tmp_path):
    units = tmp_path / "etc/systemd/system"
    units.mkdir(parents=True)
    template = units / "jarvis-compose@.service"
    template.write_text(
        "[Service]\nExecStart=/usr/local/sbin/jarvis-compose supervise %i\n"
        "Environment=PRIVATE=synthetic-secret\n"
    )
    template.chmod(0o640)
    (units / "docker.service").symlink_to("/usr/lib/systemd/system/docker.service")
    (tmp_path / "var/lib").mkdir(parents=True)
    private = tmp_path / "opt/research/control/runtime.env"
    private.parent.mkdir(parents=True)
    private.write_text("synthetic secret must remain untouched")
    data = tmp_path / "var/lib/docker/volumes/data/_data/value"
    data.parent.mkdir(parents=True)
    data.write_text("synthetic persistent data")
    return tmp_path


def test_preserves_local_template_then_masks_and_restores_exact_preimages(inert):
    before = masks.plan(inert)
    private = (inert / "opt/research/control/runtime.env").read_bytes()
    data = (inert / "var/lib/docker/volumes/data/_data/value").read_bytes()
    token = "a" * 32
    result = masks.apply(inert, before, token)
    assert result["result"] == "masked" and not result["production_authorized"]
    assert all((inert / "etc/systemd/system" / name).is_symlink() for name in masks.MASKS)
    assert all(
        os.readlink(inert / "etc/systemd/system" / name) == "/dev/null" for name in masks.MASKS
    )
    assert "synthetic-secret" not in json.dumps(result)
    restored = masks.restore_inert_copy_for_comparison(inert, token)
    assert restored["all_preimages_match"] and not restored["boot_authorized"]
    assert masks.plan(inert) == before
    assert (inert / "opt/research/control/runtime.env").read_bytes() == private
    assert (inert / "var/lib/docker/volumes/data/_data/value").read_bytes() == data


def test_drift_refused_before_first_mask(inert):
    before = masks.plan(inert)
    (inert / "etc/systemd/system/jarvis-compose@.service").write_text("changed")
    with pytest.raises(ValueError, match="preimages changed"):
        masks.apply(inert, before, "a" * 32)
    assert not (inert / "etc/systemd/system/docker.socket").exists()


def test_interrupted_transaction_keeps_inhibition_and_preserves_restorable_preimages(
    inert, monkeypatch
):
    before = masks.plan(inert)
    original = masks.os.replace
    count = 0

    def interrupted(source, target):
        nonlocal count
        if str(target).endswith(("docker.service", "docker.socket", "containerd.service")):
            count += 1
            if count == 3:
                raise OSError("synthetic interrupted write")
        return original(source, target)

    monkeypatch.setattr(masks.os, "replace", interrupted)
    with pytest.raises(OSError):
        masks.apply(inert, before, "a" * 32)
    assert os.readlink(inert / "etc/systemd/system/docker.service") == "/dev/null"
    assert os.readlink(inert / "etc/systemd/system/docker.socket") == "/dev/null"
    # Production failure handling never restores. This explicit inert-copy-only
    # comparison is separate and proves preserved preimages are sufficient.
    monkeypatch.setattr(masks.os, "replace", original)
    masks.restore_inert_copy_for_comparison(inert, "a" * 32)
    assert masks.plan(inert) == before


def test_changed_backup_prevents_any_restoration(inert):
    masks.apply(inert, masks.plan(inert), "a" * 32)
    backup = inert / "var/lib/jarvis-cold-repair" / ("a" * 32) / "jarvis-compose@.service"
    backup.write_text("tampered")
    with pytest.raises(ValueError, match="preimage differs"):
        masks.restore_inert_copy_for_comparison(inert, "a" * 32)
    assert all(
        os.readlink(inert / "etc/systemd/system" / name) == "/dev/null" for name in masks.MASKS
    )


def test_reuse_and_unsafe_parents_cannot_write(inert, tmp_path):
    before = masks.plan(inert)
    with pytest.raises(ValueError):
        masks.apply(inert, before, "../unsafe")
    parent = inert / "var/lib/jarvis-cold-repair"
    parent.symlink_to(tmp_path.parent)
    with pytest.raises(ValueError, match="real directory"):
        masks.apply(inert, before, "a" * 32)
    parent.unlink()
    masks.apply(inert, before, "a" * 32)
    with pytest.raises(ValueError):
        masks.apply(inert, before, "a" * 32)


def test_live_root_and_unit_directory_links_rejected(inert):
    with pytest.raises(ValueError, match="Live root"):
        masks.plan(masks.Path("/"))
    directory = inert / "etc/systemd/system"
    directory.rename(directory.with_name("actual"))
    directory.symlink_to("actual")
    with pytest.raises(ValueError, match="real directory"):
        masks.plan(inert)
