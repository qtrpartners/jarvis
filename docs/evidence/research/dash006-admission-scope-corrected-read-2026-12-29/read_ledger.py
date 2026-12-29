"""Read-only admission aggregates for the runtime-configured synthetic environment."""

import hashlib
import json
import math
import sqlite3
import sys
import time
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from jobs.common.resources import (
    CATALOG,
    CATALOG_DIGEST,
    GRACE_SECONDS,
    MANAGED_DIGEST,
    MANAGED_POLICY,
    Admission,
    resource_class,
)
from jobs.common.workspaces.models import HubConfig

DAYS = ("2026-12-28", "2026-12-29")
CLASSES = {"small", "medium", "large-memory", "gpu-l4"}


def read(config, env, scope, allowed_root=Path("/opt/jarvis-dash005")):
    if scope != "dev":
        raise ValueError("UnexpectedRetainedEnvironment")
    source = config.state
    store = connection = ledger = None
    try:
        if source.plugin == "postgresql":
            ledger = Admission(config.model_copy(update={"initialize": False}), env)
            if not ledger.store.postgres:
                raise ValueError("ExpectedNativePostgres")
            store = ledger.store
            store.connection.rollback()
            store.execute("SET TRANSACTION READ ONLY")
            store.execute("SET LOCAL statement_timeout='5s'")
            execute = store.execute
            now = float(
                execute("SELECT EXTRACT(EPOCH FROM clock_timestamp())").fetchone()[0]
            )
        elif source.plugin == "sqlite":
            path = Path(source.path)
            if (
                not path.is_file()
                or path.is_symlink()
                or not path.resolve().is_relative_to(allowed_root.resolve())
                or "backups" in path.parts
            ):
                raise ValueError("UnsafeAdmissionStatePath")
            connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
            connection.execute("PRAGMA query_only=ON")
            execute = connection.execute
            now = time.time()
        else:
            raise ValueError("UnsupportedAdmissionMetadataSource")
        revision = execute(
            "SELECT revision FROM resource_scope WHERE scope=?", (scope,)
        ).fetchone()
        if revision is None:
            raise ValueError("AdmissionScopeNotRegistered")
        managed_revision = execute(
            "SELECT revision FROM resource_scope WHERE scope=?", (scope + ":managed",)
        ).fetchone()
        rows = execute(
            "SELECT day,class,count(*),sum(cpu_seconds),sum(memory_seconds),min(expires-cpu_seconds*1.0/cpu),max(expires-cpu_seconds*1.0/cpu) FROM resource_attempt WHERE scope=? AND day IN (?,?) GROUP BY day,class",
            (scope, *DAYS),
        ).fetchall()
        if len(rows) > 8:
            raise ValueError("AdmissionMetadataRecordLimit")
        groups = []
        for day, name, count, cpu, memory, first, last in rows:
            if (
                day not in DAYS
                or name not in CLASSES
                or any(
                    isinstance(x, bool)
                    or not isinstance(x, (int, Decimal))
                    or x != int(x)
                    or int(x) < 0
                    for x in [count, cpu, memory]
                )
            ):
                raise ValueError("InvalidAdmissionAggregate")
            if not all(math.isfinite(float(x)) for x in [first, last]):
                raise ValueError("InvalidAdmissionClock")
            groups.append(
                {
                    "day": day,
                    "class": name,
                    "count": int(count),
                    "charged_cpu_seconds": int(cpu),
                    "charged_memory_gib_seconds": int(memory),
                    "derived_first_reservation_at": datetime.fromtimestamp(
                        float(first), UTC
                    ).isoformat(),
                    "derived_last_reservation_at": datetime.fromtimestamp(
                        float(last), UTC
                    ).isoformat(),
                }
            )
        active = execute(
            "SELECT count(*) FROM resource_attempt WHERE scope=? AND status='running' AND expires>?",
            (scope, now),
        ).fetchone()[0]
        shape = resource_class("small")
        next_cpu = shape["cpu"] * (shape["timeout_seconds"] + GRACE_SECONDS)
        charged = sum(
            x["charged_cpu_seconds"] for x in groups if x["day"] == "2026-12-29"
        )
        return {
            "scope": scope,
            "days": list(DAYS),
            "server_utc_day": datetime.fromtimestamp(now, UTC).date().isoformat(),
            "read_only": True,
            "initialization_disabled_for_this_read": True,
            "scope_registered": revision is not None,
            "registered_catalogue_matches_runtime": revision is not None
            and revision[0] == CATALOG_DIGEST,
            "runtime_catalogue_digest": CATALOG_DIGEST,
            "scope_from_native_HubConfig_environment": True,
            "managed_policy_enabled": config.managed,
            "managed_scope_registered": managed_revision is not None,
            "managed_catalogue_matches_runtime": managed_revision is not None
            and managed_revision[0] == MANAGED_DIGEST,
            "runtime_managed_catalogue_digest": MANAGED_DIGEST,
            "managed_per_owner_cpu_seconds_limit": MANAGED_POLICY[
                "per_owner_cpu_seconds"
            ],
            "managed_per_owner_concurrency_limit": MANAGED_POLICY[
                "per_owner_concurrency"
            ],
            "resource_module_sha256": hashlib.sha256(
                Path(sys.modules[Admission.__module__].__file__).read_bytes()
            ).hexdigest(),
            "daily_cpu_seconds_limit": CATALOG["daily_cpu_seconds"],
            "daily_memory_gib_seconds_limit": CATALOG["daily_memory_gib_seconds"],
            "next_small_reservation_cpu_seconds": next_cpu,
            "dec29_charged_cpu_seconds": charged,
            "dec29_next_small_exceeds_daily_CPU": charged + next_cpu
            > CATALOG["daily_cpu_seconds"],
            "current_unexpired_running_count": active,
            "aggregates": groups,
            "reservation_timestamps_derived_from_expiry_minus_reserved_duration": True,
            "identifiers_labels_usernames_dataset_rows_excluded": True,
            "charges_quotas_and_policies_unchanged": True,
            "backups_read": False,
        }
    finally:
        if ledger is not None:
            ledger.close()
        if connection is not None:
            connection.close()


def read_failure_sessions(w, owner, started, completed):
    output = []
    allowed = {
        "starting",
        "running",
        "stopping",
        "stopped",
        "revoked",
        "failed",
        "ttl",
        "idle",
    }
    with owner(w) as db:
        db.execute("SET TRANSACTION READ ONLY")
        db.execute("SET LOCAL statement_timeout='5s'")
        for actor in ["alice", "bob"]:
            rows = db.execute(
                "SELECT status,attempt_id IS NOT NULL,count(*) FROM workspace_session WHERE hub=%s AND username=%s AND created_at>=%s::timestamptz AND created_at<=%s::timestamptz GROUP BY status,attempt_id IS NOT NULL",
                (
                    w["config"]["hub"],
                    w["accounts"][actor]["username"],
                    started,
                    completed,
                ),
            ).fetchall()
            if len(rows) > 16:
                raise ValueError("SessionMetadataLimit")
            for status, has_attempt, count in rows:
                if (
                    status not in allowed
                    or type(has_attempt) is not bool
                    or type(count) is not int
                    or count < 0
                ):
                    raise ValueError("InvalidSessionMetadata")
                output.append(
                    {
                        "actor": actor,
                        "status": status,
                        "has_admission_attempt": has_attempt,
                        "count": count,
                    }
                )
    return {
        "failed_run_window_only": True,
        "aggregates": output,
        "identifiers_usernames_and_payloads_excluded": True,
        "read_only": True,
    }


def main():
    from provider_runtime import metadata, world

    assert (
        metadata("project/project-id") == "qtr-jarvis-stage"
        and metadata("instance/id") == "6192284370663884062"
    )
    w = world()
    config = HubConfig.model_validate(w["config"])
    assert config.environment == "dev"
    result = read(config.admission, w["env"], config.environment)
    from provider_pilot import owner

    result["original_run_session_aggregates"] = read_failure_sessions(
        w, owner, "2026-12-29T18:41:20.091103+00:00", "2026-12-29T18:47:58.505010+00:00"
    )
    print(json.dumps(result))
