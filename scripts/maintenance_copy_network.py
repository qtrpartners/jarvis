"""Task-tagged guest isolation; no shared DNS, routing or host-proxy changes."""

from __future__ import annotations

import re

from scripts.maintenance_copy_application import prefix_valid

VIP = "199.36.153.4/30"
API_HOSTS = (
    "us-central1-docker.pkg.dev",
    "storage.googleapis.com",
    "compute.googleapis.com",
    "run.googleapis.com",
    "iam.googleapis.com",
    "artifactregistry.googleapis.com",
)


def rules(prefix: str, network: str) -> dict:
    prefix_valid(prefix)
    if not re.fullmatch(
        r"https://www\.googleapis\.com/compute/v1/projects/qtr-jarvis-prod/global/networks/[a-z][a-z0-9-]{0,62}",
        network,
    ):
        raise ValueError("Exact existing production-project network required")
    common = {
        "network": network,
        "direction": "EGRESS",
        "targetTags": [prefix + "-copy"],
        "disabled": False,
    }
    allow = {
        **common,
        "name": prefix + "-allow-google",
        "priority": 800,
        "destinationRanges": [VIP],
        "allowed": [{"IPProtocol": "tcp", "ports": ["443"]}],
    }
    deny = {
        **common,
        "name": prefix + "-deny-egress",
        "priority": 900,
        "destinationRanges": ["0.0.0.0/0"],
        "denied": [{"IPProtocol": "all"}],
    }
    return {allow["name"]: allow, deny["name"]: deny}


def validate_manifest(prefix: str, network: str, expected: dict, vms: dict) -> None:
    if expected != rules(prefix, network):
        raise ValueError("Exact task-only allow-Google/deny-egress pair required")
    for vm in vms.values():
        if prefix + "-copy" not in vm.get("tags", {}).get("items", []):
            raise ValueError("Every copied VM must have its unique isolation tag")
        nics = vm.get("networkInterfaces", [])
        if len(nics) != 1 or nics[0].get("network") != network:
            raise ValueError("One owner-bound private NIC required")
        nic = nics[0]
        if (
            nic.get("stackType", "IPV4_ONLY") != "IPV4_ONLY"
            or nic.get("ipv6Address")
            or nic.get("accessConfigs")
            or nic.get("ipv6AccessConfigs")
        ):
            raise ValueError("IPv4-only private VM required for this firewall contract")


def validate_effective(expected: dict, value: dict) -> None:
    if any(value.get(k) for k in ("firewallPolicys", "firewallPolicies")):
        raise ValueError("Higher-level firewall policy requires separate review")
    if set(value) - {"firewalls", "firewallPolicys", "firewallPolicies", "kind", "selfLink"}:
        raise ValueError("Unknown effective-firewall response")
    observed = value.get("firewalls", [])
    if not isinstance(observed, list) or len(observed) > 128:
        raise ValueError("Bounded complete firewall response required")
    named = {v.get("name"): v for v in observed}
    if len(named) != len(observed):
        raise ValueError("Ambiguous effective firewall rules")
    for name, rule in expected.items():
        actual = named.get(name)
        if (
            not actual
            or {k: actual.get(k, False) if k == "disabled" else actual.get(k) for k in rule} != rule
        ):
            raise ValueError("Task isolation rule is absent, disabled or changed")
    for actual in observed:
        if (
            actual.get("name") not in expected
            and actual.get("direction", "INGRESS") == "EGRESS"
            and not actual.get("disabled", False)
            and actual.get("allowed")
            and actual.get("priority", 1000) <= 900
        ):
            raise ValueError("Higher-priority egress allow could bypass task isolation")


def hosts_block() -> str:
    return (
        "# jarvis disposable-copy private API routing\n"
        + "\n".join("199.36.153.4 " + h for h in API_HOSTS)
        + "\n"
    )
