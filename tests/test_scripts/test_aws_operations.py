"""CloudWatch responses must contain actual current observations."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest

from scripts.verify_aws_operations import verify


@pytest.mark.parametrize(
    "result",
    [
        {},
        {"MetricDataResults": []},
        {
            "MetricDataResults": [
                {"Id": "m0", "StatusCode": "Complete", "Timestamps": [], "Values": []}
            ]
        },
    ],
)
def test_empty_successful_api_response_is_unavailable(result):
    client = Mock()
    client.get_metric_data.return_value = result
    metrics = [
        {
            "name": "control",
            "namespace": "Jarvis/v1",
            "metric": "control_up",
            "dimensions": {"environment": "stage"},
            "stat": "Average",
            "max_age_seconds": 900,
        }
    ]
    observed = verify(client, metrics)
    assert observed["result"] == "failed" and "value" not in observed["metrics"][0]


def test_stale_and_future_values_cannot_qualify_metrics():
    now = datetime.now(UTC)
    client = Mock()
    metric = {
        "name": "control",
        "namespace": "Jarvis/v1",
        "metric": "control_up",
        "dimensions": {"environment": "stage"},
        "stat": "Average",
        "max_age_seconds": 900,
    }
    for stamp, state in [
        (now - timedelta(seconds=901), "stale"),
        (now + timedelta(seconds=1), "error"),
        (now, "observed"),
    ]:
        client.get_metric_data.return_value = {
            "MetricDataResults": [
                {"Id": "m0", "StatusCode": "Complete", "Timestamps": [stamp], "Values": [1]}
            ]
        }
        result = verify(client, [metric], now=now)
        assert result["metrics"][0]["state"] == state
        assert result["proves_notification_delivery"] is False
