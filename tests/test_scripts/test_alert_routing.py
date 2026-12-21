"""Read-only metadata preflight never claims delivery or acknowledgement."""

from unittest.mock import Mock

import pytest
from google.cloud import monitoring_v3

from scripts.check_alert_routing import check

PREFIX = "projects/jarvis-research-dev/"
CRITICAL = PREFIX + "notificationChannels/1"
WARNING = PREFIX + "notificationChannels/2"


@pytest.fixture
def contract():
    return {
        "project_id": "jarvis-research-dev",
        "environment": "stage",
        "enabled": True,
        "critical_channels": [CRITICAL],
        "warning_channels": [WARNING],
        "policies": {"fault": {"name": PREFIX + "alertPolicies/1", "severity": "critical"}},
        "missing_policies": {"source": PREFIX + "alertPolicies/2"},
        "storage_growth_policy": PREFIX + "alertPolicies/3",
        "capacity_policies": {},
        "route_drill_policy": PREFIX + "alertPolicies/4",
    }


@pytest.fixture
def clients():
    policies, channels = Mock(), Mock()
    channels.get_notification_channel.side_effect = lambda name, **kwargs: (
        monitoring_v3.NotificationChannel(name=name, enabled=True, verification_status=2)
    )
    policies.get_alert_policy.side_effect = lambda name, **kwargs: monitoring_v3.AlertPolicy(
        name=name,
        enabled=True,
        notification_channels=[WARNING if name.endswith("/3") else CRITICAL],
    )
    return policies, channels


def test_deferred_routes_need_no_clients(contract):
    contract["critical_channels"] = []
    result = check(contract)
    assert result["critical_route"] == "deferred_unbound"
    assert not result["ready_for_staging_drill"]
    assert not result["delivery_verified"]


def test_exact_metadata_ready_is_not_delivery(contract, clients):
    result = check(contract, *clients)
    assert result["ready_for_staging_drill"]
    assert result["configuration_matches"]
    assert not result["delivery_verified"]
    assert not result["acknowledgement_verified"]
    for client in clients:
        assert not client.create_alert_policy.called
        assert not client.create_notification_channel.called


@pytest.mark.parametrize(
    "failure", ["unverified", "disabled", "wrong_route", "unavailable", "prod"]
)
def test_incomplete_routing_never_ready(contract, clients, failure):
    policies, channels = clients
    if failure == "prod":
        contract["environment"] = "prod"
    elif failure in {"unverified", "disabled"}:
        channels.get_notification_channel.side_effect = lambda name, **kwargs: (
            monitoring_v3.NotificationChannel(
                name=name,
                enabled=failure != "disabled",
                verification_status=0 if failure == "unverified" else 2,
            )
        )
    elif failure == "wrong_route":
        policies.get_alert_policy.side_effect = lambda name, **kwargs: monitoring_v3.AlertPolicy(
            name=name, enabled=True, notification_channels=[WARNING]
        )
    else:
        policies.get_alert_policy.side_effect = RuntimeError("do not log provider details")
    assert not check(contract, policies, channels)["ready_for_staging_drill"]


@pytest.mark.parametrize("field", ["critical_channels", "route_drill_policy"])
def test_cross_project_identity_rejected(contract, clients, field):
    value = "projects/other-project/" + (
        "notificationChannels/1" if field == "critical_channels" else "alertPolicies/4"
    )
    contract[field] = [value] if field == "critical_channels" else value
    with pytest.raises(ValueError):
        check(contract, *clients)
