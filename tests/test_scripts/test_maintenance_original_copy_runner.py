import hashlib
from pathlib import Path

import pytest

from scripts import maintenance_copy_application as app
from scripts import maintenance_copy_network as network
from scripts import maintenance_native_hosts as native
from scripts import maintenance_original_copy_runner as runner
from scripts.maintenance_cloud_adapter import COMPUTE
from scripts.maintenance_cloud_io import FileState, digest
from scripts.maintenance_native_connector import Connector
from scripts.maintenance_supervisor import pulse
from tests.test_scripts.test_maintenance_cloud_adapter import API, Clock, Hosts, scope_fixture
from tests.test_scripts.test_maintenance_native_hosts import configured


def scope():
    clock = Clock()
    value = scope_fixture(clock)
    value["image"] = app.APP_IMAGE
    value["hosts"] = {r: {"retained_commands": app.COMMANDS[r]} for r in app.COMMANDS}
    net = "https://www.googleapis.com/compute/v1/projects/qtr-jarvis-prod/global/networks/fixture"
    fw = network.rules(value["prefix"], net)
    extra = {
        "roles": {},
        "original_changes_authorized": False,
        "production_database_access_from_applications": False,
        "original_vm_ids": ["801", "802", "803"],
        "original_disk_ids": ["901", "902", "903", "904"],
        "notebook_data_copy": {
            "id": "104",
            "name": value["prefix"] + "-notebook-data",
            "source_disk_id": "904",
        },
        "network": net,
        "firewalls": fw,
        "firewall_ids": {n: str(600 + i) for i, n in enumerate(fw)},
    }
    for i, (role, vm) in enumerate(value["vms"].items(), 1):
        vm["networkInterfaces"] = [{"network": net, "stackType": "IPV4_ONLY"}]
        vm["tags"] = {"items": [value["prefix"] + "-copy"]}
        value["boot_disks"][role]["sourceDiskId"] = str(900 + i)
        extra["roles"][role] = {"source_disk_id": str(900 + i), "copy_disk_id": str(100 + i)}
    value["vms"]["notebook"]["disks"].append(
        {
            "boot": False,
            "deviceName": "jarvis-notebooks",
            "source": "https://www.googleapis.com/"
            + COMPUTE
            + "/disks/"
            + extra["notebook_data_copy"]["name"],
        }
    )
    value["original_copy_rehearsal"] = extra
    return value, clock


class CopyAPI(API):
    def __init__(self, scope):
        super().__init__(scope)
        self.extra = scope["original_copy_rehearsal"]
        self.disks[self.extra["notebook_data_copy"]["name"]] = {"id": "104", "sourceDiskId": "904"}
        self.firewalls = {
            n: {**v, "id": self.extra["firewall_ids"].get(n, "600")}
            for n, v in self.extra["firewalls"].items()
        }

    def dispatch(self, path, method, data, query):
        if path.endswith("/getEffectiveFirewalls"):
            return {"firewalls": list(self.firewalls.values())}
        if "/firewalls/" in path:
            return self.firewalls[path.rsplit("/", 1)[1]]
        return super().dispatch(path, method, data, query)


def adapter(tmp_path, value=None):
    value, clock = scope() if value is None else (value, Clock())
    api, state = CopyAPI(value), FileState(tmp_path)
    approval = {
        "owner": "joshuamyers22",
        "scope_sha256": digest(value),
        "one_attempt_authorized": True,
        "original_production_changes_authorized": False,
        "review": "https://github.com/qtrpartners/jarvis/blob/" + "a" * 40 + "/docs/fixture.md",
    }
    result = runner.OriginalCopyAdapter(
        value, approval, api, state, Hosts(value), clock=clock.time, sleep=clock.sleep
    )
    pulse(result, "999", "heartbeat")
    return result, api


def test_all_copy_and_network_bindings_are_read_before_forward_mutation(tmp_path):
    a, api = adapter(tmp_path)
    for role in app.COMMANDS:
        a.read_vm(role)
    a.mutation_allowed()
    assert sum("getEffectiveFirewalls" in c[2] for c in api.calls) == 3
    assert all(c[1] == "GET" for c in api.calls)


@pytest.mark.parametrize(
    "change", ["original", "duplicate", "wrong_data", "command", "firewall_id", "public"]
)
def test_scope_cannot_authorize_original_or_ambiguous_copies(tmp_path, change):
    value, _ = scope()
    extra = value["original_copy_rehearsal"]
    if change == "original":
        extra["original_disk_ids"][0] = value["boot_disks"]["control"]["id"]
    elif change == "duplicate":
        extra["roles"]["control"]["source_disk_id"] = "902"
    elif change == "wrong_data":
        extra["notebook_data_copy"]["name"] = "production-data"
    elif change == "command":
        value["hosts"]["control"]["retained_commands"] = {}
    elif change == "firewall_id":
        extra["firewall_ids"] = {}
    else:
        value["vms"]["control"]["networkInterfaces"][0]["accessConfigs"] = [{}]
    with pytest.raises(ValueError):
        adapter(tmp_path, value)


@pytest.mark.parametrize("change", ["boot_source", "data_id", "firewall_id", "firewall_allow"])
def test_provider_drift_blocks_before_any_write(tmp_path, change):
    a, api = adapter(tmp_path)
    if change == "boot_source":
        api.disks[a.scope["boot_disks"]["control"]["name"]]["sourceDiskId"] = "9999"
    elif change == "data_id":
        api.disks[a.copy["notebook_data_copy"]["name"]]["id"] = "9999"
    elif change == "firewall_id":
        next(iter(api.firewalls.values()))["id"] = "9999"
    else:
        next(iter(api.firewalls.values()))["destinationRanges"] = ["0.0.0.0/0"]
    with pytest.raises(ValueError):
        a.read_vm("control")
        a.read_vm("notebook")
        a.mutation_allowed()
    assert all(c[1] == "GET" for c in api.calls)


def test_capsule_selection_is_hash_bound_and_cannot_select_arbitrary_file(tmp_path):
    value = configured(tmp_path)
    with pytest.raises(ValueError, match="selectable"):
        native.NativeHosts(value, capsule_name="other.py")
    with pytest.raises(ValueError, match="source differs"):
        native.NativeHosts(value, capsule_name="maintenance_original_host_agent.py")
    value["host_agent_sha256"] = hashlib.sha256(
        Path(native.__file__).with_name("maintenance_original_host_agent.py").read_bytes()
    ).hexdigest()
    assert native.NativeHosts(value, capsule_name="maintenance_original_host_agent.py")


def test_helper_connector_cannot_authenticate_an_original_or_any_role_outside_its_scope(tmp_path):
    value = configured(tmp_path)
    value["vms"] = {"helper": {"name": value["prefix"] + "-helper", "id": "123"}}
    connector = Connector(value, None, helper_only=True)
    with pytest.raises(ValueError, match="outside"):
        connector.connect("control")
    with pytest.raises(ValueError, match="Production authentication"):
        Connector(value, None)
    value["vms"]["helper"]["name"] = "research-prod-control"
    with pytest.raises(ValueError, match="Production authentication"):
        Connector(value, None, helper_only=True)
