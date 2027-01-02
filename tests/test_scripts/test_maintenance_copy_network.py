import copy

import pytest

from scripts import maintenance_copy_network as network

PREFIX = "jarvis-forward-1234abcd"
NETWORK = "https://www.googleapis.com/compute/v1/projects/qtr-jarvis-prod/global/networks/test"


def test_isolation_targets_only_new_tag_and_restricted_api_vip():
    rules = network.rules(PREFIX, NETWORK)
    vms = {
        "control": {
            "tags": {"items": [PREFIX + "-copy"]},
            "networkInterfaces": [{"network": NETWORK}],
        }
    }
    network.validate_manifest(PREFIX, NETWORK, rules, vms)
    effective = {
        "firewalls": list(copy.deepcopy(rules).values())
        + [{"name": "existing-ingress", "direction": "INGRESS", "allowed": [{"IPProtocol": "tcp"}]}]
    }
    for row in effective["firewalls"]:
        row.pop("disabled", None)
    network.validate_effective(rules, effective)
    assert all(r["targetTags"] == [PREFIX + "-copy"] for r in rules.values())
    assert "metadata.google.internal" not in network.hosts_block()


@pytest.mark.parametrize(
    "change", ["absent", "disabled", "range", "duplicate", "policy", "unknown", "allow", "priority"]
)
def test_network_drift_blocks_forward_work(change):
    rules = network.rules(PREFIX, NETWORK)
    value = {"firewalls": list(copy.deepcopy(rules).values())}
    if change == "absent":
        value["firewalls"].pop()
    elif change == "disabled":
        value["firewalls"][0]["disabled"] = True
    elif change == "range":
        value["firewalls"][0]["destinationRanges"] = ["0.0.0.0/0"]
    elif change == "duplicate":
        value["firewalls"].append(value["firewalls"][0])
    elif change == "policy":
        value["firewallPolicys"] = [{"name": "organization"}]
    elif change == "unknown":
        value["unknownPolicy"] = {}
    else:
        value["firewalls"].append(
            {
                "name": "bypass",
                "direction": "EGRESS",
                "priority": 800 if change == "priority" else 900,
                "allowed": [{"IPProtocol": "all"}],
            }
        )
    with pytest.raises(ValueError):
        network.validate_effective(rules, value)


@pytest.mark.parametrize(
    "field,value",
    [
        ("accessConfigs", [{}]),
        ("stackType", "IPV4_IPV6"),
        ("ipv6Address", "::1"),
        ("network", NETWORK + "x"),
    ],
)
def test_public_or_unbound_network_is_rejected(field, value):
    nic = {"network": NETWORK, field: value}
    vms = {"control": {"tags": {"items": [PREFIX + "-copy"]}, "networkInterfaces": [nic]}}
    with pytest.raises(ValueError):
        network.validate_manifest(PREFIX, NETWORK, network.rules(PREFIX, NETWORK), vms)
