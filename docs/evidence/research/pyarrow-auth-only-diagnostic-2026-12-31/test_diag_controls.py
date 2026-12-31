import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest

import diag_controls as c


@pytest.fixture
def scope(tmp_path):
    for name in ["diag_controls.py", "auth_observer.py"]:
        shutil.copyfile(Path(__file__).parent / name, tmp_path / name)
    (tmp_path / "client_key.pub").write_text("ssh-ed25519 synthetic fixture\n")
    (tmp_path / "client_key").write_text("synthetic private fixture")
    (tmp_path / "client_key").chmod(0o600)
    p = {
        "prefix": "jarvis-authdiag-20261231-abcdef01",
        "start_not_before": "2020-01-01T00:00:00+00:00",
        "start_before": "2999-01-01T00:00:00+00:00",
        "helper_image": {
            "selfLink": "https://www.googleapis.com/compute/v1/projects/debian-cloud/global/images/pinned",
            "id": "100",
        },
        "network": "network",
        "subnetwork": "subnet",
        "username": "fixture",
        "source_vms": {
            "control": {"id": "1"},
            "feed": {"id": "2"},
            "notebook": {"id": "3"},
        },
        "source_boot_disks": {
            "control": {"id": "11"},
            "feed": {"id": "12"},
            "notebook": {"id": "13"},
        },
        "code_sha256": {
            n: c.sha((tmp_path / n).read_bytes())
            for n in ["diag_controls.py", "auth_observer.py", "client_key.pub"]
        },
    }
    a = {
        "owner": "joshuamyers22",
        "auth_diagnostic_authorized": True,
        "one_key_registration_authorized": True,
        "new_helper_logging_startup_authorized": True,
        "shortened_notice_authorized": True,
        "manual_operator_delegation_authorized": True,
        "original_change_authorized": False,
        "production_copies_authorized": False,
        "merge_or_production_deploy_authorized": False,
        "plan_sha256": c.canonical(p),
        "phase_cap_usd": "0.05",
        "cumulative_cap_usd": "7.00",
        "starts_allowed": 1,
        "starts_used": 0,
        "start_before": p["start_before"],
        "start_not_before": p["start_not_before"],
        "review": "https://github.com/qtrpartners/jarvis/blob/"
        + "a" * 40
        + "/docs/review.md",
    }
    current = {
        "at": datetime.now(UTC).isoformat(),
        "originals_stopped_and_unchanged": True,
        "new_names_absent": True,
        "active_batch_executions": 0,
        "hourly_N1_USD": "0.04749975",
    }
    (tmp_path / "key-registration-verified.json").write_text(
        json.dumps(
            {
                "public_sha256": p["code_sha256"]["client_key.pub"],
                "expires_at_epoch": datetime.now(UTC).timestamp() + 3600,
            }
        )
    )
    return tmp_path, p, a, current


def test_one_registration_and_one_sole_helper_without_copies(scope):
    root, p, a, current = scope
    args = c.register(root, p, a)
    assert "--ttl=1h" in args
    with pytest.raises(FileExistsError):
        c.register(root, p, a)
    args = c.begin(root, p, a, current)
    assert (
        "--max-run-duration=300s" in args
        and "--no-service-account" in args
        and "--no-scopes" in args
    )
    assert "--boot-disk-size=20GB" in args and not any(
        "--source-disk=" in v or "--disk=" in v for v in args
    )
    with pytest.raises(FileExistsError):
        c.begin(root, p, a, current)


@pytest.mark.parametrize(
    "field,value",
    [
        ("auth_diagnostic_authorized", False),
        ("one_key_registration_authorized", False),
        ("new_helper_logging_startup_authorized", False),
        ("original_change_authorized", True),
        ("production_copies_authorized", True),
        ("merge_or_production_deploy_authorized", True),
        ("phase_cap_usd", "0.10"),
        ("starts_used", 1),
        ("review", "unfrozen"),
    ],
)
def test_wrong_or_incomplete_scope_never_starts(scope, field, value):
    root, p, a, current = scope
    a[field] = value
    with pytest.raises(ValueError):
        c.begin(root, p, a, current)
    assert not (root / "execution-intent.json").exists()


@pytest.mark.parametrize(
    "field,value",
    [
        ("originals_stopped_and_unchanged", False),
        ("new_names_absent", False),
        ("active_batch_executions", 1),
        ("hourly_N1_USD", "0.11"),
        ("at", "2020-01-01T00:00:00+00:00"),
    ],
)
def test_failed_fresh_preflight_does_not_acquire(scope, field, value):
    root, p, a, current = scope
    current[field] = value
    with pytest.raises(ValueError):
        c.begin(root, p, a, current)
    assert not (root / "execution-intent.json").exists()


def helper(p):
    n = c.name(p)
    boot = {"name": n, "id": "199", "sizeGb": "20", "sourceImageId": "100"}
    vm = {
        "name": n,
        "id": "99",
        "status": "RUNNING",
        "machineType": "types/n1-standard-1",
        "networkInterfaces": [{"network": p["network"], "subnetwork": p["subnetwork"]}],
        "disks": [{"source": "disks/" + n, "boot": True, "autoDelete": True}],
        "scheduling": {
            "maxRunDuration": {"seconds": "300"},
            "instanceTerminationAction": "DELETE",
            "automaticRestart": False,
        },
    }
    ledger = {"instances/" + n: "99", "disks/" + n: "199"}
    return vm, boot, ledger


def test_probe_waits_for_guest_key_and_logging_and_uses_no_gcloud_ssh(scope):
    root, p, a, current = scope
    c.begin(root, p, a, current)
    vm, boot, ledger = helper(p)
    (root / "create-helper-command-result.json").write_text(
        json.dumps({"started": datetime.now(UTC).isoformat()})
    )
    state = {
        "observer_sha256": p["code_sha256"]["auth_observer.py"],
        "helper_only": True,
        "production_copies_attached": False,
        "auth_policy_changed": False,
        "authorized_keys_helper_ready": True,
        "expected_task_key_visible": False,
        "sshd_settings": {"loglevel": "DEBUG3"},
        "server_clock_epoch": datetime.now(UTC).timestamp(),
    }
    with pytest.raises(ValueError):
        c.probe(root, p, a, vm, boot, ledger, state)
    assert not (root / "ssh-probe-intent.json").exists()
    state["expected_task_key_visible"] = True
    state["server_clock_epoch"] = datetime.now(UTC).timestamp() - 90
    with pytest.raises(ValueError):
        c.probe(root, p, a, vm, boot, ledger, state)
    assert not (root / "ssh-probe-intent.json").exists()
    state["server_clock_epoch"] = datetime.now(UTC).timestamp()
    args = c.probe(root, p, a, vm, boot, ledger, state)
    assert (
        args[0] == "/usr/bin/ssh" and "-vvv" in args and "-oIdentityAgent=none" in args
    )
    assert not any("compute ssh" in v for v in args)
    assert any("start-iap-tunnel" in v for v in args)
    assert "-oStrictHostKeyChecking=yes" in args
    with pytest.raises(FileExistsError):
        c.probe(root, p, a, vm, boot, ledger, state)


def test_cleanup_cannot_target_original_or_unknown_attachments(scope):
    _, p, _, _ = scope
    vm, boot, ledger = helper(p)
    assert c.cleanup(p, "instances", vm, ledger)[4] == c.name(p)
    vm["disks"].append({"source": "disks/research-prod-control", "autoDelete": True})
    with pytest.raises(ValueError):
        c.cleanup(p, "instances", vm, ledger)
    boot.update(id="11", users=[])
    with pytest.raises(ValueError):
        c.cleanup(p, "disks", boot, {"disks/" + boot["name"]: "11"})
