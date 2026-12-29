"""Policy installation is source-bound and touches only its reviewed code files."""

import hashlib
from pathlib import Path

import pytest

import snapshot_policy as policy


@pytest.fixture
def installation(tmp_path):
    root, payload = tmp_path / "server", tmp_path / "payload"
    root.mkdir()
    payload.mkdir()
    target = root / "provider_backup.py"
    target.write_text("# synthetic old policy\n")
    target.chmod(0o640)
    files = {}
    for name in ["provider_backup_candidate.py", "provider_snapshot_stream.py"]:
        path = payload / name
        path.write_text("# synthetic new policy " + name + "\n")
        files[name] = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    manifest = {
        "snapshot_policy": {
            "previous_source_sha256": policy.digest(target),
            "previous_dump_limit_bytes": 50_000_000,
            "dump_limit_bytes": 64_000_000,
        },
        "files": files,
    }
    return root, payload, manifest


def test_exact_policy_install_preserves_data_backups_mode_and_owner(installation):
    root, payload, manifest = installation
    database = root / "private-database"
    database.write_text("DO NOT OPEN")
    backups = root / "backups"
    backups.mkdir()
    old = backups / "private-backup"
    old.write_text("DO NOT OPEN")
    before_db, before_backup = database.stat(), old.stat()
    result = policy.install(root, payload, manifest)
    assert result["snapshot_policy_installed"] is True
    assert (
        policy.digest(root / "provider_backup.py")
        == manifest["files"]["provider_backup_candidate.py"]["sha256"]
    )
    assert (root / "provider_backup.py").stat().st_mode & 0o777 == 0o640
    assert database.stat() == before_db and old.stat() == before_backup


@pytest.mark.parametrize("fault", ["baseline", "helper", "symlink", "payload", "limit"])
def test_foreign_or_changed_code_fails_without_overwriting_it(installation, fault):
    root, payload, manifest = installation
    target = root / "provider_backup.py"
    if fault == "baseline":
        target.write_text("# foreign")
    elif fault == "helper":
        (root / "provider_snapshot_stream.py").write_text("# foreign")
    elif fault == "symlink":
        target.unlink()
        target.symlink_to(payload / "provider_backup_candidate.py")
    elif fault == "payload":
        (payload / "provider_snapshot_stream.py").write_text("# changed")
    else:
        manifest["snapshot_policy"]["dump_limit_bytes"] = 80_000_000
    before = target.read_bytes()
    with pytest.raises(RuntimeError):
        policy.install(root, payload, manifest)
    assert target.read_bytes() == before


def test_partial_install_failure_removes_only_its_new_helper(installation, monkeypatch):
    root, payload, manifest = installation
    old = (root / "provider_backup.py").read_bytes()
    real = policy.atomic

    def fail_source(path, data, original, expected):
        if path.name == "provider_backup.py":
            raise OSError("SyntheticWriteFailure")
        return real(path, data, original, expected)

    monkeypatch.setattr(policy, "atomic", fail_source)
    with pytest.raises(OSError):
        policy.install(root, payload, manifest)
    assert (root / "provider_backup.py").read_bytes() == old
    assert not (root / "provider_snapshot_stream.py").exists()


def test_only_snapshot_and_restore_validation_change_in_provider_entrypoint():
    import ast

    root = Path(__file__).resolve().parent
    baseline = ast.parse((root / "provider_backup_baseline.py").read_text())
    candidate = ast.parse((root / "provider_backup_candidate.py").read_text())
    for name in ["snapshot", "restore"]:
        before = next(
            node
            for node in baseline.body
            if isinstance(node, ast.FunctionDef) and node.name == name
        )
        after = next(
            node
            for node in candidate.body
            if isinstance(node, ast.FunctionDef) and node.name == name
        )
        baseline.body.remove(before)
        candidate.body.remove(after)
        if name == "snapshot":
            assert len(after.body) == 2
        else:
            assert "validate_restore_members" in ast.unparse(after)
    baseline.body = [
        node
        for node in baseline.body
        if not (
            isinstance(node, ast.Import)
            and len(node.names) == 1
            and node.names[0].name == "io"
        )
    ]
    assert ast.dump(baseline) == ast.dump(candidate)
