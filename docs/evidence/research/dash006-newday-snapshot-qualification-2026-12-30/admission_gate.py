"""Read-only native UTC-day and full-journey reservation gate."""

import hashlib
import json
import sys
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

REQUIRED_DAY = "2026-12-30"
SMALL_RESERVATIONS_PER_BROWSER = 12
RESOURCE_SOURCE = "760469fcc262fa6d4c64c8d000a898c21d451e4a7d5e30f7811fe1e92a49c4a3"


def counter(value):
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, Decimal))
        or value != int(value)
        or value < 0
    ):
        raise RuntimeError("InvalidAdmissionMetadata")
    return int(value)


def require_budget(day, cpu, memory, active, owners, browsers):
    if day != REQUIRED_DAY or type(browsers) is not int or browsers not in {1, 2}:
        raise RuntimeError("NativeNewUTCDayRequired")
    shape = resource_class("small")
    envelopes = browsers * SMALL_RESERVATIONS_PER_BROWSER
    cpu_needed = envelopes * shape["cpu"] * (shape["timeout_seconds"] + GRACE_SECONDS)
    memory_needed = (
        envelopes * shape["memory_gib"] * (shape["timeout_seconds"] + GRACE_SECONDS)
    )
    if (
        counter(active) != 0
        or counter(cpu) + cpu_needed > CATALOG["daily_cpu_seconds"]
        or counter(memory) + memory_needed > CATALOG["daily_memory_gib_seconds"]
        or set(owners) != {"alice", "bob"}
        or any(
            counter(value) + cpu_needed > MANAGED_POLICY["per_owner_cpu_seconds"]
            for value in owners.values()
        )
    ):
        raise RuntimeError("InsufficientFullJourneyAdmissionBudget")
    return {
        "server_utc_day": day,
        "remaining_browsers": browsers,
        "reserved_small_envelopes_per_browser": SMALL_RESERVATIONS_PER_BROWSER,
        "minimum_CPU_seconds_required": cpu_needed,
        "minimum_memory_GiB_seconds_required": memory_needed,
        "charged_CPU_seconds_today": counter(cpu),
        "charged_memory_GiB_seconds_today": counter(memory),
        "current_unexpired_running_count": counter(active),
        "synthetic_actor_charged_CPU_seconds": {
            k: counter(v) for k, v in owners.items()
        },
        "read_only": True,
        "quota_and_history_unchanged": True,
        "budget_is_preflight_not_an_exclusive_reservation": True,
    }


def read(w, browsers):
    config = HubConfig.model_validate(w["config"])
    if config.environment != "dev" or not config.admission.managed:
        raise RuntimeError("UnexpectedRetainedAdmissionPolicy")
    if (
        hashlib.sha256(
            Path(sys.modules[Admission.__module__].__file__).read_bytes()
        ).hexdigest()
        != RESOURCE_SOURCE
    ):
        raise RuntimeError("NativeAdmissionSourceMismatch")
    ledger = Admission(
        config.admission.model_copy(update={"initialize": False}), w["env"]
    )
    try:
        if not ledger.store.postgres:
            raise RuntimeError("NativePostgresRequired")
        store = ledger.store
        store.connection.rollback()
        store.execute("SET TRANSACTION READ ONLY")
        store.execute("SET LOCAL statement_timeout='5s'")
        scope = config.environment
        for key, digest in [
            (scope, CATALOG_DIGEST),
            (scope + ":managed", MANAGED_DIGEST),
        ]:
            row = store.execute(
                "SELECT revision FROM resource_scope WHERE scope=?", (key,)
            ).fetchone()
            if row is None or row[0] != digest:
                raise RuntimeError("NativeAdmissionCatalogueMismatch")
        epoch = float(
            store.execute("SELECT EXTRACT(EPOCH FROM clock_timestamp())").fetchone()[0]
        )
        day = datetime.fromtimestamp(epoch, UTC).date().isoformat()
        if day != REQUIRED_DAY:
            raise RuntimeError("NativeNewUTCDayRequired")
        cpu, memory = store.execute(
            "SELECT COALESCE(sum(cpu_seconds),0),COALESCE(sum(memory_seconds),0) FROM resource_attempt WHERE scope=? AND day=?",
            (scope, day),
        ).fetchone()
        active = store.execute(
            "SELECT count(*) FROM resource_attempt WHERE scope=? AND status='running' AND expires>?",
            (scope, epoch),
        ).fetchone()[0]
        owners = {}
        for actor in ["alice", "bob"]:
            owners[actor] = store.execute(
                "SELECT COALESCE(sum(cpu_seconds),0) FROM resource_attempt WHERE scope=? AND day=? AND labels::jsonb->>'cost_owner'=?",
                (scope, day, w["users"][actor]["analysis"]["principal"]),
            ).fetchone()[0]
        result = require_budget(day, cpu, memory, active, owners, browsers)
        result.update(
            scope=scope,
            scope_from_actual_HubConfig=True,
            base_and_managed_catalogues_match=True,
            resource_module_sha256=RESOURCE_SOURCE,
            identifiers_labels_principals_and_dataset_rows_excluded=True,
        )
        return result
    finally:
        ledger.close()


def main():
    from provider_runtime import metadata, world

    if (
        metadata("project/project-id") != "qtr-jarvis-stage"
        or metadata("instance/id") != "6192284370663884062"
    ):
        raise RuntimeError("ForeignAdmissionTarget")
    print(json.dumps(read(world(), int(sys.argv[1]))))


if __name__ == "__main__":
    main()
