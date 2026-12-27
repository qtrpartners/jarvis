"""Conservative receipt replay into an isolated PostgreSQL admission restore.

The operator must drain work, capture trusted terminal receipts and verify the
connection targets the isolated restore. This module opens no connections,
launches no jobs and never deletes/refunds history or changes a policy revision.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable, Mapping
from datetime import date
from typing import Any

from jobs.common.resources import (
    CATALOG,
    CATALOG_DIGEST,
    GRACE_SECONDS,
    MANAGED_DIGEST,
    ResourceError,
    resource_class,
)

COLUMNS = (
    "id",
    "scope",
    "class",
    "day",
    "expires",
    "cpu",
    "memory",
    "cpu_seconds",
    "memory_seconds",
    "status",
    "labels",
)
TERMINAL = {"complete", "failed", "timeout", "cancelled", "idle", "ttl"}


class ResourceRecoveryError(RuntimeError):
    """Receipt provenance, policy or restored state failed validation."""


def _receipt(value: Mapping[str, Any], scope: str) -> tuple:
    try:
        if set(value) != set(COLUMNS):
            raise ValueError
        shape = resource_class(value["class"])
        duration = shape["timeout_seconds"] + GRACE_SECONDS
        if (
            not re.fullmatch(r"[0-9a-f]{32}", value["id"])
            or value["scope"] != scope
            or date.fromisoformat(value["day"]).isoformat() != value["day"]
            or type(value["expires"]) not in {int, float}
            or not math.isfinite(value["expires"])
            or value["expires"] <= 0
            or value["status"] not in TERMINAL
            or any(
                type(value[key]) is not int
                for key in ("cpu", "memory", "cpu_seconds", "memory_seconds")
            )
            or value["cpu"] != shape["cpu"]
            or value["memory"] != shape["memory_gib"]
            or value["cpu_seconds"] != shape["cpu"] * duration
            or value["memory_seconds"] != shape["memory_gib"] * duration
        ):
            raise ValueError
        labels = json.loads(value["labels"])
        if set(labels) != {
            "resource_class",
            "resource_policy",
            "environment",
            "cost_project",
            "cost_owner",
        }:
            raise ValueError
        if (
            labels["resource_class"] != value["class"]
            or labels["resource_policy"] != CATALOG["revision"]
            or labels["environment"] != scope
            or any(not re.fullmatch(r"[a-z][a-z0-9_-]{0,62}", item) for item in labels.values())
        ):
            raise ValueError
        normalized = dict(value, labels=json.dumps(labels, sort_keys=True))
        return tuple(normalized[key] for key in COLUMNS)
    except (KeyError, TypeError, ValueError, ResourceError):
        raise ResourceRecoveryError("invalid terminal receipt or reservation envelope") from None


def reconcile_receipts(
    connection: Any,
    *,
    scope: str,
    revision: str,
    receipts: Iterable[Mapping[str, Any]],
    managed_revision: str | None = None,
) -> dict[str, Any]:
    """Replay verified terminal receipts atomically, preserving all full charges.

    Existing immutable fields must match. A matching running row may advance to
    its acknowledged terminal status. Other conflicts fail the entire transaction.
    Unknown restored rows remain untouched; repeated replay never charges twice.
    """
    if scope not in {"dev", "stage", "prod"} or revision != CATALOG_DIGEST:
        raise ResourceRecoveryError("unknown scope or catalog; explicit migration required")
    rows = [_receipt(value, scope) for value in receipts]
    if len(rows) > 10000 or len({row[0] for row in rows}) != len(rows):
        raise ResourceRecoveryError("duplicate receipts or oversized reconciliation batch")
    managed = any(row[2] == "gpu-l4" or row[9] in {"idle", "ttl", "cancelled"} for row in rows)
    if managed and managed_revision != MANAGED_DIGEST:
        raise ResourceRecoveryError("managed receipts require the exact managed policy revision")
    inserted = completed = 0
    try:
        with connection.transaction():
            connection.execute("SET LOCAL statement_timeout = '30s'")
            connection.execute("SET LOCAL lock_timeout = '5s'")
            connection.execute(
                "INSERT INTO resource_scope VALUES (%s,%s) ON CONFLICT(scope) DO NOTHING",
                (scope, revision),
            )
            actual = connection.execute(
                "SELECT revision FROM resource_scope WHERE scope=%s FOR UPDATE", (scope,)
            ).fetchone()[0]
            if actual != revision:
                raise ResourceRecoveryError(
                    "restored catalog conflicts; explicit migration required"
                )
            if managed:
                connection.execute(
                    "INSERT INTO resource_scope VALUES (%s,%s) ON CONFLICT(scope) DO NOTHING",
                    (scope + ":managed", managed_revision),
                )
                restored_managed = connection.execute(
                    "SELECT revision FROM resource_scope WHERE scope=%s FOR UPDATE",
                    (scope + ":managed",),
                ).fetchone()[0]
                if restored_managed != managed_revision:
                    raise ResourceRecoveryError("restored managed policy conflicts")
            for row in rows:
                existing = connection.execute(
                    "SELECT " + ",".join(COLUMNS) + " FROM resource_attempt WHERE id=%s", (row[0],)
                ).fetchone()
                if existing:
                    # Normalize labels but keep the restored status for transition validation.
                    old = dict(zip(COLUMNS, existing, strict=True))
                    old_status = old["status"]
                    old["status"] = row[9]
                    normalized = _receipt(old, scope)
                    if normalized != row or old_status not in TERMINAL | {"running"}:
                        raise ResourceRecoveryError(
                            "restored receipt conflicts with acknowledged state"
                        )
                    if old_status == "running":
                        connection.execute(
                            "UPDATE resource_attempt SET status=%s WHERE id=%s", (row[9], row[0])
                        )
                        completed += 1
                    elif old_status != row[9]:
                        raise ResourceRecoveryError("terminal receipt status conflicts")
                else:
                    connection.execute(
                        "INSERT INTO resource_attempt ("
                        + ",".join(COLUMNS)
                        + ") VALUES ("
                        + ",".join(["%s"] * len(COLUMNS))
                        + ")",
                        row,
                    )
                    inserted += 1
            totals = connection.execute(
                "SELECT day,SUM(cpu_seconds),SUM(memory_seconds) FROM resource_attempt "
                "WHERE scope=%s GROUP BY day ORDER BY day",
                (scope,),
            ).fetchall()
            minimum: dict[str, tuple[int, int]] = {}
            for row in rows:
                cpu, memory = minimum.get(row[3], (0, 0))
                minimum[row[3]] = (cpu + row[7], memory + row[8])
            charged = {day: (int(cpu), int(memory)) for day, cpu, memory in totals}
            if any(
                charged.get(day, (0, 0))[0] < cpu or charged.get(day, (0, 0))[1] < memory
                for day, (cpu, memory) in minimum.items()
            ):
                raise ResourceRecoveryError("restored totals undercount acknowledged charges")
            return {
                "inserted": inserted,
                "completed": completed,
                "charges_by_day": {
                    day: {"cpu_seconds": int(cpu), "memory_gib_seconds": int(memory)}
                    for day, cpu, memory in totals
                },
            }
    except ResourceRecoveryError:
        raise
    except Exception:
        raise ResourceRecoveryError(
            "receipt reconciliation failed; transaction rolled back"
        ) from None
