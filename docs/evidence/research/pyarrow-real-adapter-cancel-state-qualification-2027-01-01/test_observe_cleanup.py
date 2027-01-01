"""Pure cleanup-proof guards for newly scoped managed-reader access."""

from copy import deepcopy
from importlib import import_module

import pytest

cleanup = import_module("observe_cleanup")


def fixture(preexisting=False):
    p = {
        "prefix": "jarvis-forward-test",
        "managed_run_agent": "managed@example.test",
        "managed_run_agent_reader_preexisting": preexisting,
    }
    member = "serviceAccount:" + p["managed_run_agent"]
    project = {"bindings": [{"role": "roles/run.serviceAgent", "members": [member]}]}
    repo = {"bindings": []}
    if preexisting:
        repo["bindings"].append(
            {"role": "roles/artifactregistry.reader", "members": [member]}
        )
    return p, project, repo


@pytest.mark.parametrize("preexisting", [False, True])
def test_cleanup_requires_exact_managed_reader_baseline(preexisting):
    p, project, repo = fixture(preexisting)
    assert cleanup.permissions_restored(p, project, repo)
    changed = deepcopy(repo)
    changed["bindings"] = (
        []
        if preexisting
        else [
            {
                "role": "roles/artifactregistry.reader",
                "members": ["serviceAccount:managed@example.test"],
            }
        ]
    )
    assert not cleanup.permissions_restored(p, project, changed)


def test_existing_service_agent_role_must_survive_cleanup():
    p, _, repo = fixture()
    assert not cleanup.permissions_restored(p, {"bindings": []}, repo)


@pytest.mark.parametrize("where", ["project", "repository"])
def test_any_remaining_task_member_refuses_cleanup(where):
    from lease_policy import identities

    p, project, repo = fixture()
    target = project if where == "project" else repo
    target["bindings"].append(
        {
            "role": "roles/viewer",
            "members": ["serviceAccount:" + identities(p)["sas"]["watch"]],
        }
    )
    assert not cleanup.permissions_restored(p, project, repo)


def test_registered_key_compares_material_not_comment():
    p = {
        "public_key": "ssh-ed25519 AAAATEST task",
        "username": "tester",
        "operator_auth": {"uid": "1001"},
    }
    profile = {
        "posixAccounts": [{"primary": True, "uid": "1001", "username": "tester"}],
        "sshPublicKeys": {},
    }
    assert cleanup.key_absent(p, profile)
    assert not cleanup.key_absent(p, {})
    assert not cleanup.key_absent(
        p,
        profile | {"sshPublicKeys": {"hash": {"key": "ssh-ed25519 AAAATEST changed"}}},
    )


def test_local_cleanup_requires_key_pair_and_socket_directory_absence(tmp_path):
    key = tmp_path / "client"
    socket_dir = tmp_path / "control"
    p = {
        "operator_auth": {"private_key": str(key)},
        "socket_paths": {"control": str(socket_dir / "m")},
    }
    assert cleanup.local_absent(p)
    key.with_suffix(".pub").write_text("public")
    assert not cleanup.local_absent(p)
    key.with_suffix(".pub").unlink()
    socket_dir.mkdir()
    assert not cleanup.local_absent(p)


def test_absent_socket_file_cannot_hide_still_running_owned_master():
    p = {
        "operator_auth": {"private_key": "/task/key/client"},
        "socket_paths": {"control": "/tmp/owned/m"},
    }
    assert cleanup.processes_absent(p, "python observe_cleanup.py\nssh unrelated")
    assert not cleanup.processes_absent(p, "ssh -S /tmp/owned/m target")
    assert not cleanup.processes_absent(p, "ssh -i /task/key/client target")


@pytest.mark.parametrize("failure", ["quota_once", "forbidden", "quota_to_deadline"])
def test_quota_backoff_requires_a_full_new_window(monkeypatch, failure):
    import json
    import sys
    import types
    from datetime import UTC, datetime
    from urllib.error import HTTPError

    p, project, repo = fixture()
    epoch = datetime(2027, 1, 1, 4, tzinfo=UTC).timestamp()
    p["cleanup_before"] = "2027-01-01T05:30:00Z"
    clock = [0.0]
    saved = {}
    calls = {"original": 0, "project": 0, "repository": 0, "targets": 0}

    class ManualError(RuntimeError):
        pass

    class Reader:
        def original_state(self):
            calls["original"] += 1
            return {"unchanged": True}

        def get(self, *args, **kwargs):
            calls["targets"] += 1

    def read_policy(where):
        calls[where] += 1
        if where == "project":
            if failure == "forbidden":
                raise HTTPError("https://example.test", 403, "forbidden", None, None)
            if (
                failure == "quota_once" and calls[where] == 5
            ) or failure == "quota_to_deadline":
                raise ManualError("HTTP429; read quota")
        return project if where == "project" else repo

    def save(name, value, exclusive):
        assert exclusive and name not in saved
        saved[name] = value

    def load(name):
        return {"at": "2027-01-01T04:00:00Z"} if name == "phase-intent.json" else {}

    manual = types.SimpleNamespace(
        P=p,
        GCLOUD="never-called",
        ManualError=ManualError,
        load=load,
        save=save,
        read_policy=read_policy,
    )
    monkeypatch.setitem(sys.modules, "manual_rpc", manual)
    monkeypatch.setitem(
        sys.modules, "readonly_preflight", types.SimpleNamespace(Reader=Reader)
    )
    monkeypatch.setattr(cleanup.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(cleanup.time, "time", lambda: epoch + clock[0])
    monkeypatch.setattr(cleanup.time, "monotonic_ns", lambda: int(clock[0] * 1e9))
    monkeypatch.setattr(
        cleanup.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds)
    )
    monkeypatch.setattr(
        cleanup.subprocess, "check_output", lambda *a, **k: json.dumps({})
    )
    monkeypatch.setattr(cleanup, "local_absent", lambda _: True)
    monkeypatch.setattr(cleanup, "key_absent", lambda *a: True)
    monkeypatch.setattr(cleanup, "processes_absent", lambda *a: True)
    if failure == "quota_once":
        cleanup.main()
        result = saved["independent-cleanup-result.json"]
        assert result["stable_samples"] == 10 and result["total_samples"] == 14
        assert result["elapsed_seconds"] == 540
        assert calls["project"] == calls["original"] == 15
        assert calls["repository"] == 14 and calls["targets"] == 15 * 17
        assert sum("quota-backoff-" in name for name in saved) == 1
    else:
        with pytest.raises(HTTPError if failure == "forbidden" else TimeoutError):
            cleanup.main()
        assert "independent-cleanup-result.json" not in saved
        if failure == "forbidden":
            assert calls["original"] == 1 and clock[0] == 0
        else:
            assert clock[0] == 1800
