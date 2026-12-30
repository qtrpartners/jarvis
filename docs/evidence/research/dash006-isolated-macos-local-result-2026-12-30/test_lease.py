import json
from pathlib import Path

import pytest

import lease_guard as guard
import watchdog


@pytest.fixture
def plan():
    return json.loads((Path(__file__).parent / "plan.json").read_text())


def test_no_owner_grant_cannot_use_local_VM_lease(tmp_path, plan):
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    with pytest.raises(RuntimeError, match="OwnerVMLeaseRequired"):
        guard.require_owner(tmp_path)
    assert sorted(x.name for x in tmp_path.iterdir()) == ["plan.json"]


@pytest.mark.parametrize("fault", ["uuid", "name", "home", "multiple"])
def test_wrong_VM_or_storage_is_never_a_stop_target(plan, fault, tmp_path):
    value = {
        "uuid": plan["vm_uuid"],
        "name": plan["vm_name"],
        "home": plan["vm_parent"] + "/guest.macvm",
    }
    if fault == "uuid":
        value["uuid"] = "held-Windows-identifier"
    if fault == "name":
        value["name"] = "unrelated-owner-VM"
    if fault == "home":
        value["home"] = str(tmp_path / "foreign.macvm")
    if fault == "multiple":
        value = [value, value]
    with pytest.raises(RuntimeError):
        guard.own_vm(plan, value)


def test_correct_readback_accepts_braced_Parallels_uuid(plan):
    assert (
        guard.own_vm(
            plan,
            [
                {
                    "ID": "{" + plan["vm_uuid"] + "}",
                    "Name": plan["vm_name"],
                    "Home": plan["vm_parent"] + "/guest.macvm",
                    "State": "stopped",
                }
            ],
        )["state"]
        == "stopped"
    )


def test_disk_reserve_boundary_is_exact(plan):
    required = plan["scratch_volume_max_bytes"] + plan["minimum_host_free_reserve_bytes"]
    guard.capacity(plan, required)
    with pytest.raises(RuntimeError, match="InsufficientHostStorageReserve"):
        guard.capacity(plan, required - 1)


@pytest.mark.parametrize(
    "field,value",
    [
        ("GCP_starts", 1),
        ("Windows_actions", True),
        ("host_trust_proxy_DNS_changes", True),
        ("guest_memory_MiB", 8192),
    ],
)
def test_scope_change_rejects_before_any_resource_command(tmp_path, plan, field, value):
    plan[field] = value
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    with pytest.raises(RuntimeError):
        guard.read_plan(tmp_path)


def test_watchdog_cannot_extend_approved_runtime(tmp_path, plan, monkeypatch):
    monkeypatch.setattr(watchdog, "ROOT", tmp_path)
    monkeypatch.setattr(watchdog, "require_owner", lambda _: plan)
    (tmp_path / "runtime.json").write_text(
        json.dumps(
            {
                "vm_uuid": plan["vm_uuid"],
                "started_at_epoch": 100,
                "work_deadline_epoch": 3701,
            }
        )
    )
    monkeypatch.setattr(
        watchdog.subprocess,
        "run",
        lambda *a, **k: pytest.fail("must reject before VM command"),
    )
    with pytest.raises(RuntimeError, match="RuntimeExceedsApprovedLease"):
        watchdog.main()


def test_watchdog_refuses_foreign_runtime_before_process_call(tmp_path, plan, monkeypatch):
    monkeypatch.setattr(watchdog, "ROOT", tmp_path)
    monkeypatch.setattr(watchdog, "require_owner", lambda _: plan)
    (tmp_path / "runtime.json").write_text(json.dumps({"vm_uuid": "held-Windows-id"}))
    monkeypatch.setattr(
        watchdog.subprocess,
        "run",
        lambda *a, **k: pytest.fail("must not touch a foreign guest"),
    )
    with pytest.raises(RuntimeError, match="ForeignRuntime"):
        watchdog.main()


def test_consumed_lease_cannot_be_reused_even_with_an_approval_receipt(tmp_path, plan):
    value = plan
    (tmp_path / "plan.json").write_text(json.dumps(value))
    _, sha = guard.read_plan(tmp_path)
    (tmp_path / "owner-vm-lease.json").write_text(
        json.dumps(
            {
                "owner_approved": True,
                "plan_sha256": sha,
                "one_local_installation_lifecycle": True,
                "GCP_starts": 0,
                "host_trust_proxy_DNS_changes": False,
                "maximum_work_seconds": 3600,
                "cleanup_seconds": 300,
            }
        )
    )
    (tmp_path / "lease-closed.json").write_text("{}")
    with pytest.raises(RuntimeError, match="LocalVMLeaseConsumed"):
        guard.require_owner(tmp_path)
