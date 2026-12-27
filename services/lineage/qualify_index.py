"""Owned native fixture: publication succeeds during a durable-index outage."""

import hashlib
import json
import os
from pathlib import Path

from jobs.common import harness, storage
from jobs.common.config import get_settings
from jobs.common.lineage import Outbox, Policy, canonical, reconcile


def main():
    os.environ["RP_LOCAL_ROOT"] = "/qualification/index-outage-fixture"
    get_settings.cache_clear()
    prefix = os.environ["RP_LOCAL_ROOT"] + "/owned-report"

    def run(context):
        storage.write_json(prefix + "/result.json", {"fixture": "owned-synthetic-" * 20})
        return harness.JobResult(prefix, 1, expected_artifacts=("result.json",))

    def unavailable(*args):
        raise OSError("owned synthetic journal index outage")

    original = Outbox.enqueue
    try:
        Outbox.enqueue = unavailable
        assert (
            harness.main(
                "lineage_index_fixture",
                run,
                ["--date", "2026-12-20", "--run-id", "owned-index-outage"],
            )
            == 0
        )
    finally:
        Outbox.enqueue = original
    marker = prefix + "/_SUCCESS"
    event = storage.read_json(marker)["lineage"]["event"]
    identity = hashlib.sha256(canonical(event)).hexdigest()
    journal = Outbox(Policy.from_env())
    assert journal.get("events/" + identity + ".json") is None
    assert reconcile(marker) == identity
    assert journal.get("events/" + identity + ".json") == canonical(event)
    report = {
        "publication_succeeded_during_index_outage": True,
        "original_event_reconciled": True,
        "event_id": identity,
        "publication_uri": marker,
    }
    Path("/qualification/index-outage-receipt.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
