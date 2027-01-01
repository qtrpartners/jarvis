"""Pure lease/bundle boundary tests; no network, IAM or resource mutation."""

import hashlib
import json
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

# The frozen helpers are siblings in the private execution directory.
# isort: split
import bootstrap_guest as bootstrap
import lease_policy as policy

ROOT = Path(__file__).resolve().parent


@pytest.fixture
def plan():
    return json.loads((ROOT / "plan-private.json").read_text())


@pytest.fixture
def current(plan):
    return {
        "registry_preflight": {
            "observed_at": datetime.now(UTC).isoformat(),
            "manifest_exists": True,
            "immutable_reference_sha256": hashlib.sha256(
                plan["image"].encode()
            ).hexdigest(),
            "managed_agent_sha256": hashlib.sha256(
                plan["managed_run_agent"].encode()
            ).hexdigest(),
            "managed_agent_role_confirmed": True,
            "managed_reader_preexisting": plan["managed_run_agent_reader_preexisting"],
            "operator_exact_repository_permissions": True,
            "publication_or_promotion_performed": False,
        },
        "schema_preflight": json.loads((ROOT / "schema-reference.json").read_text()),
        "observed_at": datetime.now(UTC).isoformat(),
        "original_observed_at": datetime.now(UTC).isoformat(),
        "all_names_absent": True,
        "originals_unchanged_stopped": True,
        "batch_idle": True,
        "source_head": plan["source_head"],
        "checks_passing": 50,
        "checks_total": 50,
        "headroom": {"CPUS": 4, "DISKS_TOTAL_GB": 110, "INSTANCES": 4},
        "hourly_quote_USD": ".04749975",
    }


def test_reviewed_plan(plan):
    policy.validate_plan(plan)


def test_retained_prototype_preserves_executed_head_and_binds_unchanged_request(
    plan, current
):
    proof = current["schema_preflight"]
    assert proof["source_head"] == "775c7c3fbbf190446de65ea92933a6d0c82e1764"
    assert proof["applies_to_source_head"] == plan["source_head"]
    assert proof["source_head"] != proof["applies_to_source_head"]
    policy.validate_admission(plan, current)


def test_retained_prototype_wrong_candidate_applicability_is_refused(plan, current):
    current["schema_preflight"]["applies_to_source_head"] = "0" * 40
    with pytest.raises(ValueError, match="prototype schema"):
        policy.validate_admission(plan, current)


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_head", "0" * 40),
        ("cpu_count", 5),
        ("phase_cap_USD", "2.00"),
        ("cumulative_cap_USD", "14.51"),
        ("original_changes_allowed", True),
        ("production_deployment_allowed", True),
        ("retained_prior_USD", "8.00"),
        ("new_phase_reservation_USD", "2.00"),
    ],
)
def test_scope_or_budget_expansion_rejected(plan, field, value):
    plan[field] = value
    with pytest.raises(ValueError):
        policy.validate_plan(plan)


def test_permission_expansion_rejected(plan):
    plan["custom_permissions"]["VmStop"].append("compute.instances.start")
    with pytest.raises(ValueError):
        policy.validate_plan(plan)


@pytest.mark.parametrize(
    "field,value",
    [
        ("all_names_absent", False),
        ("batch_idle", False),
        ("originals_unchanged_stopped", False),
        ("checks_passing", 49),
        ("source_head", "0" * 40),
        ("hourly_quote_USD", ".11"),
    ],
)
def test_admission_closed(plan, current, field, value):
    current[field] = value
    with pytest.raises(ValueError):
        policy.validate_admission(plan, current)


def test_admission_original_age_cannot_be_hidden(plan, current):
    current["original_observed_at"] = (
        datetime.now(UTC) - timedelta(seconds=61)
    ).isoformat()
    with pytest.raises(ValueError):
        policy.validate_admission(plan, current)


def test_full_headroom(plan, current):
    policy.validate_admission(plan, current)
    current["headroom"]["DISKS_TOTAL_GB"] = 109
    with pytest.raises(ValueError):
        policy.validate_admission(plan, current)


def test_no_implicit_approval(plan):
    a = json.loads((ROOT / "approval-template.json").read_text())
    with pytest.raises(ValueError):
        policy.validate_approval(plan, a)


def test_creation_inventory_deadlines_and_private_network(plan):
    start = datetime.fromisoformat(plan["not_before"].replace("Z", "+00:00"))
    requests = policy.create_requests(plan, start)
    assert len(requests) == 13  # 3 identities,4 custom roles,bucket,4 VMs,one job
    for role in policy.SLOTS:
        vm = requests["create-vm-" + role]["data"]
        assert all(not n.get("accessConfigs") for n in vm["networkInterfaces"])
        assert len(vm["disks"]) == 1 and not vm["disks"][0].get("source")
        assert (
            vm["disks"][0]["initializeParams"]["diskSizeGb"] == plan["boot_GiB"][role]
        )
        scheduling = vm["scheduling"]
        assert scheduling["automaticRestart"] is False
        assert datetime.fromisoformat(
            scheduling["terminationTime"]
        ) == start + timedelta(seconds=5400 if role == "watch" else 3600)
        assert scheduling["instanceTerminationAction"] == (
            "DELETE" if role == "watch" else "STOP"
        )
    task = requests["create-job"]["data"]["template"]["template"]
    assert task["maxRetries"] == 0 and task["timeout"] == "120s"
    assert not task.get("vpcAccess") and not task["containers"][0].get("env")
    with pytest.raises(ValueError):
        policy.create_requests(plan, start + timedelta(days=1))


def test_cas_policy_preserves_unrelated_bindings(plan):
    ids = policy.identities(plan)
    member = "serviceAccount:" + ids["sas"]["watch"]
    old = {
        "etag": "fresh-etag",
        "version": 3,
        "bindings": [{"role": "roles/viewer", "members": ["user:someone@example.com"]}],
        "auditConfigs": [{"service": "allServices", "auditLogConfigs": []}],
    }
    new = policy.policy_change(
        plan, old, "project", ids["roles"]["OpsRead"], member, plan["cleanup_before"]
    )
    assert (
        new["etag"] == old["etag"]
        and new["bindings"][0] == old["bindings"][0]
        and new["auditConfigs"] == old["auditConfigs"]
    )
    assert len(old["bindings"]) == 1
    with pytest.raises(FileExistsError):
        policy.policy_change(
            plan,
            new,
            "project",
            ids["roles"]["OpsRead"],
            member,
            plan["cleanup_before"],
        )
    # Cleanup reads a fresh policy, so a concurrent owner's unrelated edit survives.
    new["etag"] = "later-etag"
    new["bindings"].append(
        {"role": "roles/browser", "members": ["user:other@example.com"]}
    )
    cleaned = policy.policy_change(
        plan,
        new,
        "project",
        ids["roles"]["OpsRead"],
        member,
        plan["cleanup_before"],
        remove=True,
    )
    assert cleaned["etag"] == "later-etag" and len(cleaned["bindings"]) == 2


@pytest.mark.parametrize(
    "resource,role,member",
    [
        ("project", "roles/owner", "serviceAccount:other@example.com"),
        (
            "vm-production",
            "roles/compute.instanceAdmin.v1",
            "serviceAccount:other@example.com",
        ),
    ],
)
def test_broad_or_original_iam_rejected(plan, resource, role, member):
    with pytest.raises(ValueError):
        policy.policy_change(
            plan, {"etag": "e"}, resource, role, member, plan["cleanup_before"]
        )


def test_missing_etag_and_extended_expiry_rejected(plan):
    ids = policy.identities(plan)
    args = ("project", ids["roles"]["OpsRead"], "serviceAccount:" + ids["sas"]["watch"])
    with pytest.raises(ValueError):
        policy.policy_change(plan, {}, *args, plan["cleanup_before"])
    with pytest.raises(ValueError):
        policy.policy_change(plan, {"etag": "e"}, *args, "2099-01-01T00:00:00Z")


def test_attached_disk_identity_is_not_delete_authority(plan):
    name = policy.identities(plan)["vms"]["control"]
    disk = {
        "name": name,
        "id": "123456789",
        "sizeGb": "30",
        "type": "zones/us-central1-a/diskTypes/pd-standard",
        "users": ["new-task-instance"],
        "sourceImageId": plan["helper_image"]["id"],
    }
    ledger = {"disk/" + name: disk["id"]}
    assert policy.validate_owned(plan, "disk", disk, ledger)
    with pytest.raises(ValueError):
        policy.validate_owned(plan, "disk", disk, ledger, deleting=True)
    disk["id"] = plan["protected_numeric_ids"][0]
    ledger["disk/" + name] = disk["id"]
    with pytest.raises(ValueError):
        policy.validate_owned(plan, "disk", disk, ledger)


def test_single_private_boot_only(plan):
    name = policy.identities(plan)["vms"]["feed"]
    start = datetime.fromisoformat(plan["not_before"].replace("Z", "+00:00"))
    vm = policy.create_requests(plan, start)["create-vm-feed"]["data"]
    vm["id"] = "123456789"
    vm["disks"] = [{"boot": True, "source": "zones/us-central1-a/disks/" + name}]
    ledger = {"vm/" + name: vm["id"]}
    assert policy.validate_owned(plan, "vm", vm, ledger)
    vm["networkInterfaces"][0]["accessConfigs"] = [{"type": "ONE_TO_ONE_NAT"}]
    with pytest.raises(ValueError):
        policy.validate_owned(plan, "vm", vm, ledger)


def test_frozen_startup_shell_and_payload(plan, tmp_path):
    for role in policy.SLOTS:
        subprocess.run(
            ["/bin/bash", "-n", str(ROOT / ("startup-" + role + ".sh"))], check=True
        )
    config = json.loads((ROOT / "config-watch.json").read_text())
    bootstrap.install_code(config, tmp_path)
    for name, expected in config["bundle_members"].items():
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == expected
    config["bundle_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        bootstrap.install_code(config, tmp_path)


def test_guest_refuses_original_identity_before_install(plan, monkeypatch):
    monkeypatch.setattr(
        bootstrap.sys, "argv", ["bootstrap.py", str(ROOT / "config-control.json")]
    )
    monkeypatch.setattr(
        bootstrap,
        "metadata",
        lambda path: "research-prod-control" if path == "instance/name" else "123",
    )
    monkeypatch.setattr(
        bootstrap,
        "install_code",
        lambda *_: pytest.fail("Must reject before writing guest payload"),
    )
    with pytest.raises(ValueError, match="Original/non-task"):
        bootstrap.main()


def test_asset_mutation_before_creation_rejected(plan, current, tmp_path):
    # An approval is explicit in this fixture only; it is never written to task state.
    a = json.loads((ROOT / "approval-template.json").read_text())
    a.update(
        {
            k: True
            for k, v in a.items()
            if v is False
            and k not in ["original_changes_allowed", "production_deployment_allowed"]
        }
    )
    a["review"] = (
        "https://github.com/qtrpartners/jarvis/blob/" + "a" * 40 + "/docs/frozen.md"
    )
    fake = tmp_path / "asset"
    fake.write_text("changed")
    plan["asset_sha256"] = {"asset": "0" * 64}
    a["plan_sha256"] = policy.sha(plan)
    start = datetime.fromisoformat(plan["not_before"].replace("Z", "+00:00"))
    # Exercise an explicit valid frozen time before testing the asset boundary.
    policy.validate_approval(plan, a, start)
    # Creation uses phase time but checks every frozen asset again.
    (tmp_path / "phase-intent.json").write_text(
        json.dumps(
            {"at": datetime.now(UTC).isoformat(), "plan_sha256": policy.sha(plan)}
        )
    )
    monkey_time = datetime.now(UTC)
    plan["not_before"] = (monkey_time - timedelta(seconds=1)).isoformat()
    plan["start_before"] = (monkey_time + timedelta(seconds=3600)).isoformat()
    a["plan_sha256"] = policy.sha(plan)
    (tmp_path / "phase-intent.json").write_text(
        json.dumps({"at": monkey_time.isoformat(), "plan_sha256": policy.sha(plan)})
    )
    with pytest.raises(ValueError, match="asset drift"):
        policy.authorize_creation(tmp_path, plan, a, "create-bucket", current)
    assert not (tmp_path / "create-bucket-intent.json").exists()


def test_custom_role_uses_definition_and_creation_etag(plan):
    role = next(iter(policy.role_definitions(plan).values()))
    role["etag"] = "creation-etag"
    ledger = {"role/" + role["name"]: "creation-etag"}
    assert policy.validate_owned(plan, "role", role, ledger)
    role["includedPermissions"].append("compute.instances.start")
    with pytest.raises(ValueError):
        policy.validate_owned(plan, "role", role, ledger)


def test_bootstrap_journal_contract_and_observer_lifetime(plan, tmp_path):
    import re
    import sys

    sys.path.insert(0, "/Users/josh/Projects/jarvis-maintenance-cloud-adapter-20261231")
    from scripts.maintenance_host_agent import MASKS, Agent

    token = json.loads((ROOT / "config-control.json").read_text())["inhibition_token"]
    assert re.fullmatch(r"[0-9a-f]{32}", token)
    for role in policy.SLOTS:
        text = (ROOT / ("startup-" + role + ".sh")).read_text()
        assert ("--kill-after=15 " + ("5400" if role == "watch" else "1800")) in text
    journal = tmp_path / "var/lib/jarvis-cold-repair" / token
    journal.mkdir(parents=True)
    raw = json.dumps(
        {
            "result": "masked",
            "applied": list(MASKS),
            "preimages": {"units": {n: {"kind": "absent"} for n in MASKS}},
        }
    ).encode()
    (journal / "journal.json").write_bytes(raw)
    request = {
        "role": "control",
        "action": "inhibited",
        "image": plan["image"],
        "instance_id": "123",
        "expires": plan["cleanup_before"],
        "prefix": plan["prefix"],
        "host": {
            "inhibition_token": token,
            "inhibition_journal_sha256": hashlib.sha256(raw).hexdigest(),
        },
    }
    agent = Agent(request, root=tmp_path, runner=lambda _: None)
    assert agent.daemon_preimages() == journal


@pytest.mark.parametrize(
    "drift", ["metadata", "attachment", "batch-active", "batch-image"]
)
def test_original_guard_cannot_hide_containment_drift(drift):
    from original_guard import validate_sources

    base = json.loads((ROOT / "baseline-plan-private.json").read_text())
    value = json.loads((ROOT / "readonly-originals-private.json").read_text())
    validate_sources(base, value)
    if drift == "metadata":
        value["production_vms"]["control"]["metadata"]["fingerprint"] = "changed"
    elif drift == "attachment":
        value["production_vms"]["feed"]["disks"][0]["source"] = "foreign-disk"
    elif drift == "batch-active":
        value["batch_executions"] = {"executions": [{"runningCount": 1}]}
    else:
        value["batch_job"]["template"]["template"]["containers"][0]["image"] = (
            "unreviewed"
        )
    with pytest.raises(ValueError):
        validate_sources(base, value)


def test_iam_requests_have_no_original_vm_or_disk_endpoint(plan):
    ids = policy.identities(plan)
    for role in policy.ROLES:
        for kind, collection in [("vm", "instances"), ("disk", "disks")]:
            path = policy.iam_endpoints(plan, kind + "-" + role)["write"]
            assert path.endswith(
                "/" + collection + "/" + ids["vms"][role] + "/setIamPolicy"
            )
            assert "research-prod-" not in path
    with pytest.raises(ValueError):
        policy.iam_endpoints(plan, "vm-production")
    assert policy.iam_endpoints(plan, "project")["read_method"] == "POST"
    assert policy.iam_endpoints(plan, "bucket")["wrapper"] is False


def test_repository_fix_omits_unsupported_condition_and_preserves_members(plan):
    host = "serviceAccount:" + policy.identities(plan)["sas"]["host"]
    old = {
        "version": 1,
        "etag": "repository-etag",
        "bindings": [
            {
                "role": "roles/artifactregistry.reader",
                "members": ["user:existing@example.com"],
            }
        ],
    }
    before = json.loads(json.dumps(old))
    new = policy.policy_change(
        plan,
        old,
        "repository",
        "roles/artifactregistry.reader",
        host,
        plan["cleanup_before"],
    )
    assert new["version"] == 1 and new["etag"] == old["etag"]
    assert new["bindings"][0]["members"] == ["user:existing@example.com", host]
    assert "condition" not in new["bindings"][0]
    assert old == before
    cleaned = policy.policy_change(
        plan,
        new,
        "repository",
        "roles/artifactregistry.reader",
        host,
        plan["cleanup_before"],
        remove=True,
    )
    assert cleaned == before


def test_repository_expiry_exception_cannot_expand_to_project_reader(plan):
    host = "serviceAccount:" + policy.identities(plan)["sas"]["host"]
    with pytest.raises(ValueError):
        policy.policy_change(
            plan,
            {"etag": "e"},
            "project",
            "roles/artifactregistry.reader",
            host,
            plan["cleanup_before"],
        )


def test_repository_unexpected_conditions_are_not_silently_removed(plan):
    host = "serviceAccount:" + policy.identities(plan)["sas"]["host"]
    old = {
        "version": 3,
        "etag": "e",
        "bindings": [
            {
                "role": "roles/artifactregistry.reader",
                "members": ["user:existing@example.com"],
                "condition": {"title": "unexpected", "expression": "true"},
            }
        ],
    }
    with pytest.raises(ValueError, match="Unexpected repository condition"):
        policy.policy_change(
            plan,
            old,
            "repository",
            "roles/artifactregistry.reader",
            host,
            plan["cleanup_before"],
        )


def test_owner_must_explicitly_approve_repository_exception(plan):
    a = json.loads((ROOT / "approval-template.json").read_text())
    for key, value in a.items():
        if value is False and key not in [
            "original_changes_allowed",
            "production_deployment_allowed",
        ]:
            a[key] = True
    a["review"] = (
        "https://github.com/qtrpartners/jarvis/blob/" + "a" * 40 + "/docs/frozen.md"
    )
    a["repository_unconditional_binding_authorized"] = False
    start = datetime.fromisoformat(plan["not_before"].replace("Z", "+00:00"))
    with pytest.raises(ValueError):
        policy.validate_approval(plan, a, start)


def test_admission_requires_matching_server_schema_proof(plan, current):
    policy.validate_admission(plan, current)
    current["schema_preflight"]["normalized_request_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="schema admission"):
        policy.validate_admission(plan, current)


def test_exact_creation_rejects_stale_schema_acceptance(plan, current):
    request = policy.create_requests(
        plan, datetime.fromisoformat(plan["not_before"].replace("Z", "+00:00"))
    )["create-job"]
    proof = {
        "accepted": True,
        "validateOnly": True,
        "job_absent": True,
        "resource_creation_requested": False,
        "source_head": plan["source_head"],
        "request_sha256": policy.sha(request),
        "operation_ephemeral": True,
        "observed_at": (datetime.now(UTC) - timedelta(seconds=121)).isoformat(),
    }
    with pytest.raises(ValueError, match="Fresh exact server schema"):
        policy.validate_exact_schema(plan, proof, request)


def test_create_job_requires_fresh_exact_validation_before_intent(
    plan, current, tmp_path
):
    plan["asset_sha256"] = {}
    a = json.loads((ROOT / "approval-template.json").read_text())
    for key, value in a.items():
        if value is False and key not in [
            "original_changes_allowed",
            "production_deployment_allowed",
        ]:
            a[key] = True
    a["plan_sha256"] = policy.sha(plan)
    a["review"] = (
        "https://github.com/qtrpartners/jarvis/blob/" + "a" * 40 + "/docs/frozen.md"
    )
    started = datetime.now(UTC)
    (tmp_path / "phase-intent.json").write_text(
        json.dumps({"at": started.isoformat(), "plan_sha256": policy.sha(plan)})
    )
    with pytest.raises(FileNotFoundError):
        policy.authorize_creation(tmp_path, plan, a, "create-job", current)
    assert not (tmp_path / "create-job-intent.json").exists()
    request = policy.create_requests(plan, started)["create-job"]
    proof = {
        "observed_at": datetime.now(UTC).isoformat(),
        "accepted": True,
        "validateOnly": True,
        "job_absent": True,
        "source_head": plan["source_head"],
        "request_sha256": policy.sha(request),
        "resource_creation_requested": False,
        "operation_ephemeral": True,
    }
    (tmp_path / "schema-preflight-result.json").write_text(json.dumps(proof))
    actual = policy.authorize_creation(tmp_path, plan, a, "create-job", current)
    assert actual == request and "name" not in actual["data"]
    with pytest.raises(FileExistsError):
        policy.authorize_creation(tmp_path, plan, a, "create-job", current)


def test_changed_template_cannot_reuse_prototype_or_exact_receipt(plan, current):
    plan["job_script"] = 'print("changed payload")'
    with pytest.raises(ValueError, match="prototype schema"):
        policy.validate_admission(plan, current)


def test_only_exact_managed_service_agent_may_get_staged_reader(plan):
    policy.allowed_binding(
        plan,
        "repository",
        "roles/artifactregistry.reader",
        "serviceAccount:" + plan["managed_run_agent"],
    )
    with pytest.raises(ValueError):
        policy.allowed_binding(
            plan,
            "repository",
            "roles/artifactregistry.reader",
            "serviceAccount:other@example.com",
        )
    assert policy.iam_endpoints(plan, "repository")["write"].startswith(
        "v1/projects/qtr-jarvis-stage/"
    )


def test_registry_absence_stops_phase_before_intent(plan, current):
    current["registry_preflight"]["manifest_exists"] = False
    with pytest.raises(ValueError, match="registry prerequisites"):
        policy.validate_admission(plan, current)


def test_new_owner_grant_must_name_managed_reader_scope(plan):
    a = json.loads((ROOT / "approval-template.json").read_text())
    for key, value in a.items():
        if value is False and key not in [
            "original_changes_allowed",
            "production_deployment_allowed",
        ]:
            a[key] = True
    a["review"] = (
        "https://github.com/qtrpartners/jarvis/blob/" + "a" * 40 + "/docs/frozen.md"
    )
    a["staging_managed_agent_reader_authorized"] = False
    with pytest.raises(ValueError):
        policy.validate_approval(
            plan, a, datetime.fromisoformat(plan["not_before"].replace("Z", "+00:00"))
        )


def test_managed_reader_cleanup_refuses_without_owned_add_receipts(plan, tmp_path):
    a = json.loads((ROOT / "approval-template.json").read_text())
    for key, value in a.items():
        if value is False and key not in [
            "original_changes_allowed",
            "production_deployment_allowed",
        ]:
            a[key] = True
    a["review"] = (
        "https://github.com/qtrpartners/jarvis/blob/" + "a" * 40 + "/docs/frozen.md"
    )
    (tmp_path / "phase-intent.json").write_text(
        json.dumps(
            {"at": datetime.now(UTC).isoformat(), "plan_sha256": policy.sha(plan)}
        )
    )
    with pytest.raises(FileNotFoundError):
        policy.iam_change_request(
            tmp_path,
            plan,
            a,
            {"etag": "e"},
            "repository",
            "roles/artifactregistry.reader",
            "serviceAccount:" + plan["managed_run_agent"],
            remove=True,
        )
