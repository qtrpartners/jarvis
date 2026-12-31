import copy
import hashlib
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest

import inspection_controls as c


@pytest.fixture
def scope(tmp_path):
    base = "https://www.googleapis.com/compute/v1/projects/qtr-jarvis-prod/"
    plan = {
        "prefix": "jarvis-coldnative-20261231-abcdef01",
        "source_vms": {},
        "source_boot_disks": {},
        "network": base + "global/networks/research-prod",
        "subnetwork": base + "regions/us-central1/subnetworks/research-prod",
        "helper_image": {
            "id": "100",
            "status": "READY",
            "architecture": "X86_64",
            "selfLink": "https://www.googleapis.com/compute/v1/projects/debian-cloud/global/images/pinned",
        },
        "start_before": "2999-01-01T00:00:00Z",
        "start_not_before": "2020-01-01T00:00:00Z",
        "code_sha256": {},
    }
    current = {
        "production_vms": {},
        "boot_disks": {},
        "project_boot_script_keys": [],
        "proposed_clean_helper_image": plan["helper_image"],
    }
    current["observed_at"] = datetime.now(UTC).isoformat()
    current["new_resource_names_absent"] = True
    clones = {}
    for index, role in enumerate(c.ROLES, 1):
        name = "research-prod-" + role
        vm = {
            "name": name,
            "id": str(index),
            "status": "TERMINATED",
            "deletionProtection": True,
            "networkInterfaces": [{"network": plan["network"]}],
            "disks": [
                {"boot": True, "source": base + "zones/us-central1-a/disks/" + name}
            ],
        }
        disk = {
            "name": name,
            "id": str(index + 10),
            "sizeGb": "200" if role == "notebook" else "30",
            "type": base + "zones/us-central1-a/diskTypes/pd-standard",
            "status": "READY",
            "users": [base + "zones/us-central1-a/instances/" + name],
        }
        plan["source_vms"][role] = copy.deepcopy(vm)
        plan["source_boot_disks"][role] = copy.deepcopy(disk)
        current["production_vms"][role] = vm
        current["boot_disks"][role] = disk
        clones[role] = {
            **disk,
            "name": c.new_name(plan, role),
            "id": str(index + 20),
            "sourceDisk": base + "zones/us-central1-a/disks/" + name,
            "sourceDiskId": disk["id"],
            "users": [],
            "labels": {"jarvis-inspection": plan["prefix"]},
        }
    plan.update(
        source_commit="f" * 40,
        username="fixture",
        private_root=str(tmp_path),
        expected_idle_batch_uid="fixture-job",
        expected_idle_batch_image="registry.invalid/fixture@sha256:fixture",
        creation_deadline="2999-01-01T00:15:00Z",
    )
    current.update(
        source_head="f" * 40,
        exact_head_checks_passing=50,
        exact_head_checks_total=50,
        exact_head_failures=0,
        batch_job={
            "uid": "fixture-job",
            "template": {
                "template": {
                    "containers": [{"image": plan["expected_idle_batch_image"]}]
                }
            },
        },
        batch_executions={"executions": []},
        hourly_N1_quote_USD="0.04749975",
        quota_headroom={"CPUS": 1, "DISKS_TOTAL_GB": 280, "INSTANCES": 1},
    )
    for name in c.ASSETS:
        shutil.copyfile(Path(__file__).parent / name, tmp_path / name)
        plan["code_sha256"][name] = hashlib.sha256(
            (tmp_path / name).read_bytes()
        ).hexdigest()
    (tmp_path / "key-registration-intent.json").write_text(
        json.dumps({"plan_sha256": c.canonical_sha(plan)})
    )
    (tmp_path / "key-registration-verified.json").write_text(
        json.dumps(
            {
                "public_sha256": plan["code_sha256"]["client_key.pub"],
                "expires_at_epoch": datetime.now(UTC).timestamp() + 3600,
            }
        )
    )
    approval = {
        "owner": "joshuamyers22",
        "inspection_only_authorized": True,
        "helper_logging_startup_authorized": True,
        "one_task_key_registration_authorized": True,
        "manual_inspection_delegation_authorized": True,
        "shortened_notice_authorized": True,
        "inert_clone_rw_rehearsal_authorized": True,
        "original_production_boot_or_disk_write_authorized": False,
        "deployment_authorized": False,
        "plan_sha256": c.canonical_sha(plan),
        "review": "https://github.com/qtrpartners/jarvis/blob/"
        + "a" * 40
        + "/docs/cold-review.md",
        "inspection_cap_usd": "0.50",
        "cumulative_maintenance_cap_usd": "8.50",
        "starts_allowed": 1,
        "starts_used": 0,
        "start_before": plan["start_before"],
        "start_not_before": plan["start_not_before"],
    }
    return tmp_path, plan, approval, current, clones


def test_plan_contains_only_new_clone_and_helper_creations(scope):
    _, plan, _, _, _ = scope
    commands = c.creation_commands(plan)
    assert set(commands) == {
        "clone-control",
        "clone-feed",
        "clone-notebook",
        "create-helper",
    }
    assert all(args[4].startswith(plan["prefix"] + "-") for args in commands.values())
    vm = commands["create-helper"]
    assert (
        "--max-run-duration=1500s" in vm
        and "--instance-termination-action=DELETE" in vm
    )
    assert "--no-service-account" in vm and "--no-scopes" in vm
    assert not [x for x in vm if x.startswith("--disk=")]
    attachments = c.attachment_commands(plan)
    assert len(attachments) == 3
    assert all(
        "--mode=rw" in args and args[4] == c.new_name(plan, "helper")
        for args in attachments.values()
    )
    assert all(
        "start" not in args[1:4] and "attach-disk" not in args
        for args in commands.values()
    )


@pytest.mark.parametrize(
    "field,bad",
    [
        ("inspection_only_authorized", False),
        ("manual_inspection_delegation_authorized", False),
        ("shortened_notice_authorized", False),
        ("inert_clone_rw_rehearsal_authorized", False),
        ("original_production_boot_or_disk_write_authorized", True),
        ("deployment_authorized", True),
        ("plan_sha256", "different"),
        ("inspection_cap_usd", "0.49"),
        ("cumulative_maintenance_cap_usd", "5.00"),
        ("cumulative_maintenance_cap_usd", "8.00"),
        ("starts_used", 1),
        ("review", "unfrozen"),
    ],
)
def test_absent_drifted_or_wrong_scope_approval_writes_no_intent(scope, field, bad):
    root, plan, approval, current, _ = scope
    approval[field] = bad
    with pytest.raises(ValueError):
        c.authorize_begin(root, plan, approval, current)
    assert not (root / "execution-intent.json").exists()


def test_authorization_and_each_create_step_are_one_use(scope):
    root, plan, approval, current, _ = scope
    c.authorize_begin(root, plan, approval, current)
    with pytest.raises(FileExistsError):
        c.authorize_begin(root, plan, approval, current)
    c.authorize_step(root, plan, "create-helper", current)
    with pytest.raises(FileExistsError):
        c.authorize_step(root, plan, "create-helper", current)


def test_changed_local_collector_blocks_approval(scope):
    root, plan, approval, current, _ = scope
    (root / "guest_payload.zip").write_text("changed")
    with pytest.raises(ValueError, match="code changed"):
        c.authorize_begin(root, plan, approval, current)


@pytest.mark.parametrize(
    "change", ["running", "disk_id", "disk_size", "disk_encryption", "startup_script"]
)
def test_source_state_or_attachment_drift_blocks_scope(scope, change):
    _, plan, _, current, _ = scope
    if change == "running":
        current["production_vms"]["feed"]["status"] = "RUNNING"
    elif change == "disk_id":
        current["boot_disks"]["control"]["id"] = "unknown"
    elif change == "disk_size":
        current["boot_disks"]["control"]["sizeGb"] = "31"
    elif change == "disk_encryption":
        current["boot_disks"]["control"]["diskEncryptionKey"] = {"sha256": "key"}
    else:
        current["project_boot_script_keys"] = ["startup-script"]
    with pytest.raises(ValueError):
        c.validate_sources(plan, current)


def test_helper_creation_precedes_any_clone_and_requires_registration(scope):
    root, plan, approval, current, _ = scope
    c.authorize_begin(root, plan, approval, current)
    assert c.authorize_step(root, plan, "create-helper", current)[4] == c.new_name(
        plan, "helper"
    )
    with pytest.raises(FileNotFoundError):
        c.authorize_step(root, plan, "clone-control", current)


@pytest.mark.parametrize(
    "field,bad",
    [
        ("sourceDiskId", "wrong"),
        ("id", "11"),
        ("sizeGb", "999"),
        ("status", "CREATING"),
    ],
)
def test_unproved_or_unbounded_clone_is_rejected(scope, field, bad):
    _, plan, _, _, clones = scope
    value = copy.deepcopy(clones["control"])
    value[field] = bad
    with pytest.raises(ValueError):
        c.validate_clone(plan, "control", value)


def test_cleanup_never_accepts_original_identity_or_attached_disk(scope):
    _, plan, _, _, clones = scope
    value = copy.deepcopy(clones["control"])
    ledger = {"disks/" + value["name"]: value["id"]}
    assert c.cleanup_command(plan, "disks", value, ledger)[4] == value["name"]
    value["users"] = ["unexpected"]
    with pytest.raises(ValueError):
        c.cleanup_command(plan, "disks", value, ledger)
    value = {**value, "id": "11", "users": []}
    with pytest.raises(ValueError):
        c.cleanup_command(plan, "disks", value, {"disks/" + value["name"]: "11"})


def test_unknown_attachment_blocks_helper_deletion(scope):
    _, plan, _, _, _ = scope
    value = {
        "name": c.new_name(plan, "helper"),
        "id": "99",
        "disks": [
            {
                "source": "https://www.googleapis.com/compute/v1/projects/qtr-jarvis-prod/zones/us-central1-a/disks/research-prod-control"
            }
        ],
    }
    with pytest.raises(ValueError):
        c.cleanup_command(
            plan, "instances", value, {"instances/" + value["name"]: "99"}
        )


@pytest.mark.parametrize(
    "change",
    [
        None,
        "public_ip",
        "service_account",
        "wrong_mode",
        "wrong_lifetime",
        "large_boot",
        "unknown_disk",
    ],
)
def test_only_exact_private_writable_clone_bounded_helper_is_accepted(scope, change):
    _, plan, _, _, clones = scope
    base = "https://www.googleapis.com/compute/v1/projects/qtr-jarvis-prod/zones/us-central1-a/disks/"
    vm = {
        "name": c.new_name(plan, "helper"),
        "id": "99",
        "machineType": "zones/us-central1-a/machineTypes/n1-standard-1",
        "networkInterfaces": [
            {"network": plan["network"], "subnetwork": plan["subnetwork"]}
        ],
        "serviceAccounts": [],
        "scheduling": {
            "instanceTerminationAction": "DELETE",
            "maxRunDuration": {"seconds": "1500"},
            "automaticRestart": False,
        },
        "disks": [
            {
                "boot": True,
                "diskSizeGb": "20",
                "source": base + c.new_name(plan, "helper"),
                "autoDelete": True,
            }
        ]
        + [
            {
                "boot": False,
                "deviceName": "cold-" + role,
                "source": base + value["name"],
                "mode": "READ_WRITE",
                "autoDelete": False,
            }
            for role, value in clones.items()
        ],
    }
    if change == "public_ip":
        vm["networkInterfaces"][0]["accessConfigs"] = [{}]
    elif change == "service_account":
        vm["serviceAccounts"] = [{"email": "unexpected"}]
    elif change == "wrong_mode":
        vm["disks"][1]["mode"] = "READ_ONLY"
    elif change == "wrong_lifetime":
        vm["scheduling"]["maxRunDuration"]["seconds"] = "1501"
    elif change == "large_boot":
        vm["disks"][0]["diskSizeGb"] = "21"
    elif change == "unknown_disk":
        vm["disks"][1]["source"] = base + "research-prod-control"
    if change is None:
        c.validate_helper(plan, vm, clones)
    else:
        with pytest.raises(ValueError):
            c.validate_helper(plan, vm, clones)


@pytest.mark.parametrize("problem", ["stale", "collision"])
def test_old_snapshot_or_occupied_resource_name_cannot_begin(scope, problem):
    root, plan, approval, current, _ = scope
    if problem == "stale":
        current["observed_at"] = "2026-01-01T00:00:00Z"
    else:
        current["new_resource_names_absent"] = False
    with pytest.raises(ValueError):
        c.authorize_begin(root, plan, approval, current)
    assert not (root / "execution-intent.json").exists()


@pytest.mark.parametrize(
    "field,value",
    [
        ("start_not_before", "2998-01-01T00:00:00Z"),
        ("start_before", "2026-01-01T00:00:00Z"),
    ],
)
def test_even_matching_owner_approval_cannot_start_outside_reviewed_window(
    scope, field, value
):
    root, plan, approval, current, _ = scope
    plan[field] = value
    approval[field] = value
    approval["plan_sha256"] = c.canonical_sha(plan)
    with pytest.raises(ValueError):
        c.authorize_begin(root, plan, approval, current)
    assert not (root / "execution-intent.json").exists()


def test_clone_attachment_cannot_precede_clean_helper_boot(scope):
    root, plan, approval, current, clones = scope
    c.authorize_begin(root, plan, approval, current)
    for role, value in clones.items():
        (root / ("clone-" + role + "-metadata.json")).write_text(json.dumps(value))
    with pytest.raises(FileNotFoundError):
        c.authorize_step(root, plan, "attach-control", current)
    proof = {
        "name": c.new_name(plan, "helper"),
        "id": "99",
        "image_id": plan["helper_image"]["id"],
        "root_filesystem_from_helper_boot": True,
        "clone_disks_attached_at_boot": 0,
        "boot_disk_id": "98",
    }
    (root / "helper-clean-boot-verified.json").write_text(json.dumps(proof))
    from test_guest_scope import prepared

    (root / "execution-intent.json").unlink()
    prepared(scope)
    assert c.authorize_step(root, plan, "attach-control", current)[3] == "attach-disk"


@pytest.mark.parametrize(
    "field,bad",
    [
        ("clone_disks_attached_at_boot", 1),
        ("image_id", "wrong"),
        ("id", "1"),
        ("root_filesystem_from_helper_boot", False),
        ("boot_disk_id", "11"),
    ],
)
def test_original_or_unproved_boot_cannot_unlock_clone_attachment(scope, field, bad):
    _, plan, _, _, _ = scope
    proof = {
        "name": c.new_name(plan, "helper"),
        "id": "99",
        "image_id": plan["helper_image"]["id"],
        "root_filesystem_from_helper_boot": True,
        "clone_disks_attached_at_boot": 0,
        "boot_disk_id": "98",
    }
    proof[field] = bad
    with pytest.raises(ValueError):
        c.validate_clean_boot_proof(plan, proof)


def test_new_resource_creation_ceiling_cannot_be_extended_by_a_late_control_call(scope):
    from datetime import timedelta

    root, plan, approval, current, _ = scope
    c.authorize_begin(root, plan, approval, current)
    path = root / "execution-intent.json"
    intent = json.loads(path.read_text())
    intent["requested_at"] = (datetime.now(UTC) - timedelta(seconds=901)).isoformat()
    path.write_text(json.dumps(intent))
    with pytest.raises(ValueError, match="15-minute"):
        c.authorize_step(root, plan, "clone-control", current)
    assert not (root / "clone-control-intent.json").exists()
