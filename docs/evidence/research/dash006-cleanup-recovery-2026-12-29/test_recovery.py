"""Snapshot/metadata failures must not again skip exact task residue cleanup."""

import json
import sys

import pytest

import execute_recovery as coordinator
import remote_cleanup as remote

OP = "e7581b60383445f2a980d2d0af9338e3"


@pytest.mark.parametrize("value", [None, {}, "wrong_scope"])
def test_missing_or_wrong_receipt_blocks_before_any_run_or_cloud(
    tmp_path, monkeypatch, value
):
    monkeypatch.setattr(coordinator, "ROOT", tmp_path)
    if value is not None:
        (tmp_path / "owner-start.json").write_text(json.dumps(value))
    with pytest.raises(RuntimeError, match="OwnerCleanupStartRequired"):
        coordinator.require_owner("a" * 64)
    assert (
        not (tmp_path / "runs").exists()
        and not (tmp_path / "one-start-cleanup.json").exists()
    )


@pytest.mark.parametrize(
    "field", [None, "maximum_provider_seconds", "manifest_sha256", "diagnostic_only"]
)
def test_only_exact_cleanup_authority_receipt_passes(tmp_path, monkeypatch, field):
    monkeypatch.setattr(coordinator, "ROOT", tmp_path)
    receipt = coordinator.receipt("a" * 64)
    if field == "maximum_provider_seconds":
        receipt[field] = 800
    elif field == "manifest_sha256":
        receipt[field] = "b" * 64
    elif field:
        receipt[field] = True
    (tmp_path / "owner-start.json").write_text(json.dumps(receipt))
    if field:
        with pytest.raises(RuntimeError):
            coordinator.require_owner("a" * 64)
    else:
        coordinator.require_owner("a" * 64)


@pytest.mark.parametrize(
    "length,guard,passes",
    [(1, 16, True), (16, 16, True), (17, 16, False), (0, 16, False)],
)
def test_dump_size_is_measured_by_file_metadata_without_reading_contents(
    length, guard, passes, monkeypatch
):
    original = remote.tempfile.TemporaryFile

    class NoRead:
        def __init__(self, stream):
            self.stream = stream

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.stream.close()

        def __getattr__(self, name):
            return getattr(self.stream, name)

        def read(self, *args):
            raise AssertionError("PrivateDumpReadForbidden")

    monkeypatch.setattr(
        remote.tempfile, "TemporaryFile", lambda *a, **kw: NoRead(original(*a, **kw))
    )
    command = [
        sys.executable,
        "-c",
        'import sys;sys.stdout.buffer.write(b"x"*' + str(length) + ")",
    ]
    result = remote.measure_dump(command, guard=guard, bound=1024 * 1024)
    assert (
        result["stdout_bytes"] == length
        and result["existing_guard_would_pass"] is passes
    )
    assert (
        result["new_archive_created"] is False
        and result["backup_contents_read_or_exposed"] is False
    )
    assert remote.SQL_DUMP_GUARD == 50_000_000


def test_metadata_failure_does_not_skip_owned_cleanup(monkeypatch):
    events = []

    def failed(*args):
        raise RuntimeError("NEVEREXPORT")

    monkeypatch.setattr(remote, "publication_metadata", failed)
    monkeypatch.setattr(
        remote,
        "remove_owned",
        lambda op: events.append(op) or {"operation_directory_removed": True},
    )
    # A missing source also fails measurement; both failures remain while cleanup runs.
    result = remote.recover(OP, "0" * 64, "start", "end")
    assert (
        events == [OP]
        and result["owned_cleanup"]["operation_directory_removed"] is True
    )
    assert result["errors"] and "NEVEREXPORT" not in json.dumps(result)
    assert result["snapshot_guard_changed"] is False


@pytest.mark.parametrize("symlink", [False, True])
def test_only_exact_operation_directory_and_marker_can_be_removed(
    tmp_path, monkeypatch, symlink
):
    old = tmp_path / ("dash006-client-" + OP)
    outside = tmp_path / "unrelated"
    outside.mkdir()
    (outside / "keep").write_text("keep")
    if symlink:
        old.symlink_to(outside, target_is_directory=True)
    else:
        old.mkdir()
        (old / "owned").write_text("owned")
    other = tmp_path / ("dash006-client-" + "b" * 32)
    other.mkdir()
    marker = tmp_path / ("dash006-" + OP + "-macos-arm64-chrome.json")
    marker.write_text(
        json.dumps({"operation": OP, "case": "macos-arm64-chrome", "actions": []})
    )
    commands = []

    def docker(args, text):
        commands.append(args)
        assert "label=com.jarvis.task=dash006-client-" + OP[:16] in args
        return ""

    monkeypatch.setattr(remote.subprocess, "check_output", docker)
    if symlink:
        with pytest.raises(ValueError):
            remote.remove_owned(OP, tmp_path)
        assert marker.exists()
    else:
        result = remote.remove_owned(OP, tmp_path)
        assert result["operation_directory_removed"] and result["owned_marker_removed"]
        assert commands
    assert (outside / "keep").read_text() == "keep" and other.is_dir()


def test_cleanup_and_metadata_code_embeds_only_reviewed_target_and_time_window():
    value = {
        "target_operation": OP,
        "backup_source_sha256": "a" * 64,
        "failed_started_at": "2026-12-29T19:19:43.488639+00:00",
        "failed_completed_at": "2026-12-29T19:23:20.061328+00:00",
    }
    code = coordinator.repr_call(value)
    assert code.startswith("recover(") and OP in code
    compile(code, "<reviewed>", "eval")


def test_main_requires_approval_before_constructing_run(tmp_path, monkeypatch):
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}")
    monkeypatch.setattr(coordinator, "ROOT", tmp_path)
    monkeypatch.setattr(coordinator, "MANIFEST", manifest)
    monkeypatch.setattr(
        coordinator, "Recovery", lambda: pytest.fail("unapproved run constructed")
    )
    with pytest.raises(RuntimeError, match="OwnerCleanupStartRequired"):
        coordinator.main()
    assert not (tmp_path / "runs").exists()


@pytest.mark.parametrize("viewer_verified", [False, True])
def test_recovery_cannot_claim_resource_cleanup_without_viewer_and_stop_proof(
    viewer_verified,
):
    run = coordinator.Recovery.__new__(coordinator.Recovery)
    run.state = {
        "owned_operation_removed": True,
        "viewer_cleanup_verified": viewer_verified,
        "original_scheduling_restored": True,
    }
    run.save = lambda: None
    run.finish()
    assert run.state["resource_cleanup_verified"] is viewer_verified
