import copy
import hashlib

import pytest

from scripts.maintenance_packet_assets import verify


def packet(tmp_path):
    (tmp_path / "key").mkdir()
    (tmp_path / "key/client").write_text("private fixture")
    public = "ssh-ed25519 public-fixture\n"
    (tmp_path / "key/client.pub").write_text(public)
    (tmp_path / "code.py").write_text("# reviewed fixture\n")
    return {
        "public_key": public,
        "public_key_sha256": hashlib.sha256(public.encode()).hexdigest(),
        "asset_sha256": {
            name: hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()
            for name in ["key/client.pub", "code.py"]
        },
        "tooling_directory": str(tmp_path),
        "source_members": {},
        "tooling_sha256": {},
    }


def test_prestart_still_requires_exact_present_public_key(tmp_path):
    p = packet(tmp_path)
    verify(tmp_path, p)
    (tmp_path / "key/client.pub").unlink()
    with pytest.raises(ValueError, match="asset differs"):
        verify(tmp_path, p)


def test_final_cleanup_accepts_only_reviewed_key_identity_and_absent_pair(tmp_path):
    p = packet(tmp_path)
    with pytest.raises(ValueError, match="must be absent"):
        verify(tmp_path, p, final_cleanup=True)
    (tmp_path / "key/client").unlink()
    (tmp_path / "key/client.pub").unlink()
    verify(tmp_path, p, final_cleanup=True)


@pytest.mark.parametrize("change", ["identity", "code", "missing-code", "source", "symlink"])
def test_final_mode_does_not_waive_any_other_integrity_guard(tmp_path, change):
    p = packet(tmp_path)
    (tmp_path / "key/client").unlink()
    (tmp_path / "key/client.pub").unlink()
    if change == "identity":
        p = copy.deepcopy(p)
        p["public_key"] = "wrong key"
    elif change == "code":
        (tmp_path / "code.py").write_text("changed")
    elif change == "missing-code":
        (tmp_path / "code.py").unlink()
    elif change == "source":
        p["source_members"] = {"missing.py": "0" * 64}
    else:
        (tmp_path / "key/client.pub").symlink_to(tmp_path / "absent")
    with pytest.raises(ValueError):
        verify(tmp_path, p, final_cleanup=True)
