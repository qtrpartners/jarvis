"""Read-only current original-state guard for individually selected operations."""

import json
from datetime import UTC, datetime
from pathlib import Path

import readonly_originals
from original_guard import validate_sources

from scripts.maintenance_operation_inventory import reconcile_journal

PARENT = Path("/Users/josh/jarvis-maintenance-corrected-rehearsal-20270101")


def fresh_originals(plan):
    reader = readonly_originals.Reader()
    originals = reader.original_state()
    source = plan["source_disks"]["notebook-data"]
    data = reader.get(
        "compute.googleapis.com",
        "compute/v1/projects/qtr-jarvis-prod/zones/us-central1-a/disks/" + source["name"],
        "name,id,status,sizeGb,type,users,diskEncryptionKey",
    )
    if (
        any(data.get(k) != source.get(k) for k in ["name", "id", "sizeGb", "type", "users"])
        or data["status"] != "READY"
        or data.get("diskEncryptionKey")
    ):
        raise ValueError("Original data disk changed; no forward mutation")
    operations = reconcile_journal(reader, PARENT / "operator-transactions")
    if not operations["complete_reconciliation"]:
        raise ValueError("Unresolved new-phase operation blocks forward work")
    value = {
        "operations": operations,
        "observed_at": datetime.now(UTC).isoformat(),
        "originals": originals,
        "fourth_disk": data,
    }
    (PARENT / "current-original-guard-private.json").write_text(json.dumps(value, indent=2) + "\n")
    return reader, value


def require_fresh(plan, guard):
    when = datetime.fromisoformat(guard["observed_at"].replace("Z", "+00:00"))
    if not 0 <= (datetime.now(UTC) - when).total_seconds() < 60:
        raise ValueError("Fresh original readback required before forward mutation")
    if not guard.get("operations", {}).get("complete_reconciliation"):
        raise ValueError("Complete exact operation reconciliation required")
    base = json.loads((PARENT / "baseline-plan-private.json").read_text())
    validate_sources(base, guard["originals"])
    source, data = plan["source_disks"]["notebook-data"], guard["fourth_disk"]
    if any(data.get(k) != source.get(k) for k in ["name", "id", "sizeGb", "type", "users"]):
        raise ValueError("Original data binding differs")
