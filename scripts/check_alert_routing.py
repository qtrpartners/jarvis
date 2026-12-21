"""Read-only routing preflight. Configuration cannot prove actual delivery or acknowledgement."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def check(contract: dict, policies=None, channels=None) -> dict:
    project = contract["project_id"]
    environment = contract["environment"]
    if not re.fullmatch(r"[a-z][a-z0-9-]{4,61}[a-z0-9]", project) or environment not in {
        "dev",
        "stage",
        "prod",
    }:
        raise ValueError("invalid routing scope")
    critical = set(contract["critical_channels"])
    result: dict = {
        "schema_version": 1,
        "scope": "configuration_only",
        "environment": environment,
        "delivery_verified": False,
        "acknowledgement_verified": False,
        "ready_for_staging_drill": False,
        "checks": [],
    }
    if not critical:
        return result | {"critical_route": "deferred_unbound"}
    if policies is None or channels is None:
        raise ValueError("bound routes require actual metadata clients")
    required_channels = critical | set(contract["warning_channels"])
    for name in sorted(required_channels):
        if not re.fullmatch(rf"projects/{re.escape(project)}/notificationChannels/[0-9]+", name):
            raise ValueError("channel belongs to another project or has invalid identity")
        try:
            channel = channels.get_notification_channel(name=name, timeout=10)
            ok = (
                channel.name == name
                and bool(channel.enabled)
                and int(channel.verification_status) == 2
            )
        except Exception:
            ok = False
        result["checks"].append({"name": name, "kind": "channel", "matches": ok})
    expected = [
        (
            item["name"],
            critical if item["severity"] == "critical" else set(contract["warning_channels"]),
        )
        for item in contract["policies"].values()
    ]
    expected += [(name, critical) for name in contract["missing_policies"].values()]
    expected += [(contract["storage_growth_policy"], set(contract["warning_channels"]))]
    expected += [
        (name, set(contract["warning_channels"]))
        for name in contract.get("capacity_policies", {}).values()
    ]
    expected += [
        (name, set(contract["warning_channels"]))
        for name in contract.get("canary_missing_policies", {}).values()
    ]
    for name, recipients in expected:
        if not re.fullmatch(rf"projects/{re.escape(project)}/alertPolicies/[0-9]+", name):
            raise ValueError("policy belongs to another project or has invalid identity")
        try:
            policy = policies.get_alert_policy(name=name, timeout=10)
            ok = (
                policy.name == name
                and set(policy.notification_channels) == recipients
                and bool(policy.enabled) == contract["enabled"]
            )
        except Exception:
            ok = False
        result["checks"].append({"name": name, "kind": "policy", "matches": ok})
    if not re.fullmatch(
        rf"projects/{re.escape(project)}/alertPolicies/[0-9]+", contract["route_drill_policy"]
    ):
        raise ValueError("invalid drill policy identity")
    try:
        drill = policies.get_alert_policy(name=contract["route_drill_policy"], timeout=10)
        drill_ok = bool(drill.enabled) and set(drill.notification_channels) == critical
    except Exception:
        drill_ok = False
    result["critical_route"] = "configured_unverified_delivery"
    result["configuration_matches"] = all(item["matches"] for item in result["checks"])
    result["ready_for_staging_drill"] = (
        result["configuration_matches"]
        and contract["enabled"]
        and environment != "prod"
        and drill_ok
    )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", required=True, type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.contract.read_text())
        data = data.get("platform_alerting", data)
        data = data.get("value", data)
        if data["critical_channels"]:
            from google.cloud import monitoring_v3

            result = check(
                data,
                monitoring_v3.AlertPolicyServiceClient(),
                monitoring_v3.NotificationChannelServiceClient(),
            )
        else:
            result = check(data)
    except Exception:
        parser.exit(2, "invalid/unavailable routing contract or observer credentials\n")
    print(json.dumps(result, indent=2))
    return 0 if result["ready_for_staging_drill"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
