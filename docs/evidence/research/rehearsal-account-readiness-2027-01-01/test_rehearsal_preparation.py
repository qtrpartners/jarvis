import copy
import hashlib
import json
import subprocess
from datetime import timedelta
from pathlib import Path

import prepare_helper as helper
import pytest
import rehearsal_policy as policy

ROOT = Path(__file__).resolve().parent
P = json.loads((ROOT / "plan-draft-private.json").read_text())
NOW = policy.epoch(P["not_before"]) + timedelta(minutes=5)


def approved(p=P):
    a = json.loads((ROOT / "approval-template.json").read_text())
    for k, v in list(a.items()):
        if v is False and k not in [
            "original_changes_allowed",
            "production_deployment_allowed",
        ]:
            a[k] = True
    a.update(
        plan_sha256=policy.sha(p),
        review="https://github.com/qtrpartners/jarvis/blob/"
        + "a" * 40
        + "/docs/fixture.md",
    )
    return a


def test_false_template_has_no_authority():
    with pytest.raises(ValueError):
        policy.approval(
            P, json.loads((ROOT / "approval-template.json").read_text()), NOW
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_head", "a" * 40),
        ("phase_cap_USD", "10.00"),
        ("cumulative_cap_USD", "30.00"),
        ("original_changes_allowed", True),
        ("production_deployment_allowed", True),
        ("production_secret_or_database_access_allowed", True),
        ("image", "vulnerable:latest"),
    ],
)
def test_semantic_drift_remains_forbidden_even_with_synthetic_named_approval(
    field, value
):
    p = copy.deepcopy(P)
    p[field] = value
    with pytest.raises(ValueError):
        policy.approval(p, approved(p), NOW)


@pytest.mark.parametrize("field", list(P["resource_bounds"]))
def test_no_resource_ceiling_can_be_expanded(field):
    p = copy.deepcopy(P)
    p["resource_bounds"][field] += 1
    with pytest.raises(ValueError):
        policy.validate(p)


def test_five_private_vms_four_copies_and_absolute_deadlines():
    result = policy.requests(P, NOW)
    ids = policy.identity(P)
    assert len([x for x in result if x.startswith("create-vm")]) == 5
    assert len([x for x in result if x.startswith("clone-")]) == 4
    assert len([x for x in result if x.startswith("create-firewall")]) == 2
    for role in policy.SLOTS:
        vm = result["create-vm-" + role]["data"]
        assert len(vm["networkInterfaces"]) == 1 and not vm["networkInterfaces"][0].get(
            "accessConfigs"
        )
        expected = NOW + timedelta(seconds=5400 if role in policy.ROLES else 7200)
        assert policy.epoch(vm["scheduling"]["terminationTime"]) == expected
        assert vm["scheduling"]["automaticRestart"] is False
        assert all(
            not d.get("source")
            or d["source"].endswith(
                "/disks/" + ids["disks"][role if d["boot"] else "notebook-data"]
            )
            for d in vm["disks"]
        )
    for role in P["source_disks"]:
        body = result["clone-" + role]["data"]
        assert body["sourceDisk"] == P["source_disks"][role]["selfLink"]
        assert "sourceDiskId" not in body  # output-only; require readback instead
    task = result["create-job"]["data"]["template"]["template"]
    assert (
        task["maxRetries"] == 0
        and task["timeout"] == "120s"
        and not task.get("vpcAccess")
    )


def test_changed_original_as_vm_target_is_rejected_before_any_intent(tmp_path):
    request = policy.requests(P, NOW)["create-vm-control"]
    request["data"]["name"] = "research-prod-control"
    with pytest.raises(ValueError):
        policy.authorize_creation(
            tmp_path, P, approved(), NOW, "create-vm-control", request, NOW
        )
    assert not list(tmp_path.iterdir())


def test_exact_create_is_single_use_and_late_creation_is_denied(tmp_path):
    request = policy.requests(P, NOW)["clone-control"]
    policy.authorize_creation(
        tmp_path, P, approved(), NOW, "clone-control", request, NOW
    )
    with pytest.raises(FileExistsError):
        policy.authorize_creation(
            tmp_path, P, approved(), NOW, "clone-control", request, NOW
        )
    with pytest.raises(ValueError):
        policy.authorize_creation(
            tmp_path,
            P,
            approved(),
            NOW,
            "clone-feed",
            policy.requests(P, NOW)["clone-feed"],
            NOW + timedelta(seconds=1801),
        )


@pytest.mark.parametrize(
    "role,member,resource",
    [
        ("roles/owner", "serviceAccount:unrelated", "project"),
        ("roles/secretmanager.secretAccessor", "serviceAccount:unrelated", "project"),
        ("roles/artifactregistry.reader", "serviceAccount:unrelated", "repository"),
        ("roles/viewer", "serviceAccount:unrelated", "vm/research-prod-control"),
    ],
)
def test_permission_and_member_expansion_is_rejected(role, member, resource):
    with pytest.raises(ValueError):
        policy.policy_change(
            P,
            {"etag": "current", "bindings": []},
            resource,
            role,
            member,
            "2027-01-01T10:00:00Z",
        )


def test_policy_preserves_others_and_scoped_grant_is_removed_exactly():
    old = {
        "etag": "current",
        "bindings": [{"role": "roles/viewer", "members": ["existing-user"]}],
    }
    role, member = next(iter(policy.bindings(P)["vm/control"]))
    new = policy.policy_change(
        P, old, "vm/control", role, member, "2027-01-01T10:00:00Z"
    )
    assert old["bindings"][0] == new["bindings"][0]
    assert len(new["bindings"]) == 2 and new["bindings"][1]["condition"][
        "expression"
    ].endswith("10:00:00Z')")
    restored = policy.policy_change(
        P, new, "vm/control", role, member, "2027-01-01T10:00:00Z", remove=True
    )
    assert restored["bindings"] == old["bindings"]
    with pytest.raises(FileExistsError):
        policy.policy_change(P, new, "vm/control", role, member, "2027-01-01T10:00:00Z")


def test_owned_cleanup_cannot_delete_attached_or_original_disks():
    name = policy.identity(P)["disks"]["control"]
    value = {"name": name, "id": "1234567", "users": ["helper"]}
    ledger = {"disk/" + name: "1234567"}
    with pytest.raises(ValueError):
        policy.owned(P, "disk", value, ledger, deleting=True)
    value["users"] = []
    assert policy.owned(P, "disk", value, ledger, deleting=True)
    value["id"] = P["protected_original_disk_ids"][0]
    ledger["disk/" + name] = value["id"]
    with pytest.raises(ValueError):
        policy.owned(P, "disk", value, ledger, deleting=True)


@pytest.mark.parametrize("wrong", [True, False])
def test_helper_prefetch_has_no_copy_attachment_and_masks_daemons_before_readiness(
    tmp_path, monkeypatch, wrong
):
    c = json.loads((ROOT / "config-helper.json").read_text())
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps(c))
    calls = []

    def metadata(path):
        if path == "instance/name":
            return c["prefix"] + "-helper"
        if path == "instance/id":
            return "1234567"
        if path == "instance/disks/?recursive=true":
            return json.dumps([{"index": 0}] + ([{"index": 1}] if wrong else []))
        raise AssertionError("unexpected metadata")

    monkeypatch.setattr(helper.base, "metadata", metadata)

    def command(args, **kwargs):
        calls.append(args)
        if args[:2] == ["docker", "save"]:
            Path(args[args.index("--output") + 1]).write_bytes(b"fixture-archive")

    monkeypatch.setattr(helper.base, "command", command)
    monkeypatch.setattr(
        helper.base,
        "download_package",
        lambda p, path: path.write_bytes(b"package-fixture"),
    )
    monkeypatch.setattr(
        helper.subprocess,
        "check_output",
        lambda *a, **k: json.dumps([{"Id": c["postgres_image_id"]}]),
    )
    published = []
    monkeypatch.setattr(helper.base, "publish", lambda *v: published.append(v))
    from scripts import maintenance_copy_boot

    observed = []
    monkeypatch.setattr(
        maintenance_copy_boot, "observe_auth", lambda *v: observed.append(v)
    )
    if wrong:
        with pytest.raises(ValueError, match="Copied disks"):
            helper.main(cfg, root_base=tmp_path / "helper")
        assert not calls and not published and not observed
    else:
        helper.main(cfg, root_base=tmp_path / "helper")
        assert calls[-1] == [
            "systemctl",
            "mask",
            "docker.service",
            "docker.socket",
            "containerd.service",
        ]
        assert published[0][1]["daemons_masked"] is True
        assert observed == [(c["prefix"], "helper")]
        assert (
            json.loads(
                (
                    tmp_path / "helper" / c["prefix"] / "postgres-archive.json"
                ).read_text()
            )["postgres_tar_sha256"]
            == hashlib.sha256(b"fixture-archive").hexdigest()
        )


def test_embedded_bootstrap_payloads_compile_and_use_frozen_package_array():
    c = json.loads((ROOT / "config-helper.json").read_text())
    assert isinstance(c["docker_packages"], list) and len(c["docker_packages"]) == 3
    for role in policy.SLOTS:
        text = (ROOT / ("startup-" + role + ".sh")).read_text()
        label = "JARVIS_COPY" if role in policy.ROLES else "JARVIS_PAYLOAD"
        code = text.split("<<'" + label + "'\n", 1)[1].rsplit("\n" + label, 1)[0]
        compile(code, role, "exec")
        subprocess.run(
            ["/bin/bash", "-n", str(ROOT / ("startup-" + role + ".sh"))],
            check=True,
            capture_output=True,
        )
        assert len(text.encode()) < 240 * 1024


def live_values():
    import uuid

    from scripts.maintenance_copy_boot import SOURCE_MODULES
    from scripts.maintenance_copy_contract import digest
    from scripts.maintenance_copy_network import rules

    requests = policy.requests(P, NOW)
    ids = policy.identity(P)
    ledger = {}
    values = {
        "vms": {},
        "disks": {},
        "job": {},
        "watch": {},
        "firewalls": {},
        "ready": {},
        "stage": {},
        "data_uuid": "11111111-2222-3333-4444-555555555555",
        "data_device_suffix": "",
        "postgres_tar_sha256": "e" * 64,
        "identities": {},
    }
    hashes = {
        "scripts/" + n + ".py": P["source_members"]["scripts/" + n + ".py"]
        for n in SOURCE_MODULES
    }
    for i, role in enumerate(policy.ROLES, 1):
        vm = copy.deepcopy(requests["create-vm-" + role]["data"])
        vm.update(id=str(100 + i), status="TERMINATED")
        vm["metadata"]["fingerprint"] = "fixture"
        values["vms"][role] = vm
        ledger["vm/" + vm["name"]] = vm["id"]
        disk = {
            "name": ids["disks"][role],
            "id": str(200 + i),
            "sourceDiskId": P["source_disks"][role]["id"],
        }
        values["disks"][role] = disk
        ledger["disk/" + disk["name"]] = disk["id"]
        measured = {
            "role": role,
            "source_disk_id": P["source_disks"][role]["id"],
            "copy_disk_id": disk["id"],
            "source_vm_id": P["source_vm_ids_by_role"][role],
            "copy_name": P["prefix"] + "-" + role,
            "source_size_GiB": int(P["source_disks"][role]["sizeGb"]),
            "source_review_sha256": P["retained_inventory_sha256"][role],
            "filesystem_uuid": values["data_uuid"],
        }
        values["identities"][role] = measured
        values["stage"][role] = {
            "offline_contract": {
                "contract_sha256": "a" * 64,
                "identity_sha256": digest(measured),
            },
            "offline_receipt_sha256": "b" * 64,
            "configuration_preservation": {"all10masked": True},
            "source_sha256": hashes,
            "original_changes_authorized": False,
        }
        values["ready"][role] = {
            "instance_id": vm["id"],
            "role": role,
            "contract_sha256": "a" * 64,
            "offline_receipt_sha256": "b" * 64,
            "preservation": {"all10masked": True},
            "original_changes_authorized": False,
        }
    values["stage"]["control"]["postgres_tar_sha256"] = values["postgres_tar_sha256"]
    data = {
        "name": ids["disks"]["notebook-data"],
        "id": "204",
        "sourceDiskId": P["source_disks"]["notebook-data"]["id"],
    }
    values["disks"]["notebook-data"] = data
    ledger["disk/" + data["name"]] = data["id"]
    watch = copy.deepcopy(requests["create-vm-watch"]["data"])
    watch.update(id="105", status="RUNNING")
    values["watch"] = watch
    ledger["vm/" + watch["name"]] = watch["id"]
    job = copy.deepcopy(requests["create-job"]["data"])
    job.update(name=ids["job"], uid=str(uuid.uuid4()), etag="fixture")
    values["job"] = job
    ledger["job/" + job["name"]] = job["uid"]
    for i, (name, rule) in enumerate(rules(P["prefix"], P["network"]).items(), 1):
        actual = {**rule, "id": str(300 + i)}
        values["firewalls"][name] = actual
        ledger["firewall/" + name] = actual["id"]
    return values, ledger


def test_closed_live_derivation_passes_exact_source_constructor_without_any_api(
    tmp_path,
):
    from scripts.maintenance_original_copy_runner import OriginalCopyAdapter

    values, ledger = live_values()
    sockets = {r: str(tmp_path / (r + "-master")) for r in policy.ROLES}
    scope = policy.derive_scope(P, ledger, values, NOW, sockets)
    approval = {
        "owner": "joshuamyers22",
        "scope_sha256": policy.sha(scope),
        "one_attempt_authorized": True,
        "original_production_changes_authorized": False,
        "review": "https://github.com/qtrpartners/jarvis/blob/"
        + "a" * 40
        + "/docs/fixture.md",
    }
    adapter = OriginalCopyAdapter(scope, approval, None, None, None)
    assert adapter.authorized and scope["kind"] == "qualification"
    assert (
        policy.epoch(scope["expires"]) - policy.epoch(scope["not_before"])
    ).total_seconds() == 3600
    assert (
        policy.epoch(scope["cleanup_expires"]) - policy.epoch(scope["expires"])
    ).total_seconds() == 1800
    assert (
        scope["hosts"]["notebook"]["notebook_device"]
        == "/dev/disk/by-id/google-jarvis-notebooks"
    )


@pytest.mark.parametrize(
    "change",
    [
        "running",
        "source",
        "stage",
        "source_code",
        "identity",
        "data",
        "fixture",
        "firewall",
        "ledger",
        "data_layout",
    ],
)
def test_closed_derivation_stops_drift_before_key_or_worker(change, tmp_path):
    values, ledger = live_values()
    if change == "running":
        values["vms"]["control"]["status"] = "RUNNING"
    elif change == "source":
        values["disks"]["control"]["sourceDiskId"] = "9999"
    elif change == "stage":
        values["stage"]["control"]["configuration_preservation"]["all10masked"] = False
    elif change == "source_code":
        values["stage"]["control"]["source_sha256"] = {}
    elif change == "identity":
        values["identities"]["control"]["copy_disk_id"] = P[
            "protected_original_disk_ids"
        ][0]
    elif change == "data":
        values["disks"]["notebook-data"]["sourceDiskId"] = "9999"
    elif change == "fixture":
        values["postgres_tar_sha256"] = "f" * 64
    elif change == "firewall":
        next(iter(values["firewalls"].values()))["destinationRanges"] = ["0.0.0.0/0"]
    elif change == "ledger":
        ledger.clear()
    else:
        values["data_device_suffix"] = "../../production"
    with pytest.raises(ValueError):
        policy.derive_scope(
            P, ledger, values, NOW, {r: str(tmp_path / r) for r in policy.ROLES}
        )


def test_owned_control_compiler_preserves_originals_and_has_no_start_operation():
    ids = policy.identity(P)
    helper_vm = {
        "name": ids["vms"]["helper"],
        "id": "801",
        "disks": [{"boot": True}],
        "networkInterfaces": [{}],
        "tags": {**P["iap_tags"], "fingerprint": "fresh"},
    }
    disk = {
        "name": ids["disks"]["control"],
        "id": "802",
        "sourceDiskId": P["source_disks"]["control"]["id"],
        "users": [],
    }
    ledger = {"vm/" + helper_vm["name"]: "801", "disk/" + disk["name"]: "802"}
    request = policy.control_request(
        P, ledger, "attach", "control", disk, helper=helper_vm
    )
    assert (
        request["data"]["mode"] == "READ_WRITE"
        and request["data"]["autoDelete"] is False
    )
    assert request["data"]["source"].endswith("/" + ids["disks"]["control"])
    request = policy.control_request(P, ledger, "isolate-helper", "helper", helper_vm)
    assert request["data"]["items"] == P["iap_tags"]["items"] + [P["prefix"] + "-copy"]
    request = policy.control_request(P, ledger, "stop", "helper", helper_vm)
    assert request["path"].endswith("/" + ids["vms"]["helper"] + "/stop")
    for operation in ["start", "rollback", "shell", "unmask-original"]:
        with pytest.raises(ValueError):
            policy.control_request(P, ledger, operation, "helper", helper_vm)
    original = copy.deepcopy(disk)
    original["id"] = P["protected_original_disk_ids"][0]
    ledger["disk/" + original["name"]] = original["id"]
    with pytest.raises(ValueError):
        policy.control_request(P, ledger, "delete", "disk/control", original)


def test_exact_attach_cannot_add_a_second_helper_copy_or_delete_attached_copy():
    ids = policy.identity(P)
    vm = {
        "name": ids["vms"]["helper"],
        "id": "801",
        "disks": [],
        "networkInterfaces": [{}],
    }
    disk = {
        "name": ids["disks"]["control"],
        "id": "802",
        "sourceDiskId": P["source_disks"]["control"]["id"],
        "users": ["attached"],
    }
    ledger = {"vm/" + vm["name"]: "801", "disk/" + disk["name"]: "802"}
    with pytest.raises(ValueError):
        policy.control_request(P, ledger, "attach", "control", disk, helper=vm)
    with pytest.raises(ValueError):
        policy.control_request(P, ledger, "delete", "disk/control", disk)
