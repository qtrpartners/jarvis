"""Bounded, row-free metric events. Standalone stdlib module also baked into hosts."""

from __future__ import annotations

import json
import math
import os
import sys
import threading
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CATALOG = json.loads(Path(__file__).with_name("platform-metrics.v1.json").read_text())
_LOCK = threading.Lock()
# The independently qualified AWS host uses Python 3.9 for this stdlib module.
UTC = timezone.utc  # noqa: UP017


def bounded(label: str, value: str) -> str:
    allowed = CATALOG["label_values"][label]
    return value if value in allowed else "other" if "other" in allowed else "unknown"


def event(name: str, value: float, **labels: str) -> dict[str, Any]:
    definition = CATALOG["metrics"][name]
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value < 0
    ):
        raise ValueError("metrics require finite nonnegative numeric values")
    if value > definition.get("max_value", float("inf")):
        raise ValueError("metric observation exceeds its catalog range")
    if definition["kind"] == "counter" and value != 1:
        raise ValueError("counter events must carry exactly one occurrence")
    if set(labels) != set(definition["labels"]) or any(
        value not in CATALOG["label_values"][key] for key, value in labels.items()
    ):
        raise ValueError("metric dimensions must match the bounded catalog")
    environment = os.environ.get("RP_ENV", "dev")
    cloud = os.environ.get("RP_CLOUD") or os.environ.get("RP_IMAGE_CLOUD", "local")
    return {
        "schema_version": 1,
        "timestamp": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
        "msg": "platform.metric",
        "metric": name,
        "value": value,
        "environment": environment if environment in {"dev", "stage", "prod"} else "unknown",
        "cloud": cloud if cloud in {"local", "gcp", "aws", "azure"} else "unknown",
        "dimensions": labels,
    }


def _write(payload: dict[str, Any]) -> None:
    if payload["cloud"] == "aws":
        payload = embedded_metric(payload)
    raw = json.dumps(payload, allow_nan=False, separators=(",", ":"))
    with _LOCK:
        sys.stdout.write(raw + "\n")
        sys.stdout.flush()


def embedded_metric(payload: dict[str, Any]) -> dict[str, Any]:
    """CloudWatch EMF with only catalogue dimensions and no per-run series.

    The original structured event remains available to log readers. CloudWatch
    extracts one metric/dimension set, avoiding implicit extra paid rollups.
    Delivery is at least once, so counters are operational observations rather
    than an accounting authority; the admission database remains authoritative.
    """
    name = payload["metric"]
    definition = CATALOG["metrics"][name]
    units = {"1": "Count", "s": "Seconds", "By": "Bytes", "%": "Percent"}
    stamp = datetime.fromisoformat(payload["timestamp"].replace("Z", "+00:00"))
    return {
        **payload,
        **payload["dimensions"],
        name: payload["value"],
        "_aws": {
            "Timestamp": int(stamp.timestamp() * 1000),
            "CloudWatchMetrics": [
                {
                    "Namespace": "Jarvis/v1",
                    "Dimensions": [["environment", *definition["labels"]]],
                    "Metrics": [{"Name": name, "Unit": units.get(definition["unit"], "None")}],
                }
            ],
        },
    }


def emit(name: str, value: float, **labels: str) -> bool:
    """Telemetry cannot change a job/transaction result; no driver details escape."""
    try:
        _write(event(name, value, **labels))
        return True
    except Exception:
        with suppress(Exception):
            _write(event("metric_export_errors", 1))
        return False
