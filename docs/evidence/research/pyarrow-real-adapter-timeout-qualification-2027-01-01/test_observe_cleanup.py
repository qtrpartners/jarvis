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
        repo["bindings"].append({"role": "roles/artifactregistry.reader", "members": [member]})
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
        p, profile | {"sshPublicKeys": {"hash": {"key": "ssh-ed25519 AAAATEST changed"}}}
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
