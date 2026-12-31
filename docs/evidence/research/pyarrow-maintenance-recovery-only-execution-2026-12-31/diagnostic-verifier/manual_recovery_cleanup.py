"""Read-only terminal-operation fallback after a deleted-target list denial."""

import json
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

from lease_observer import GCLOUD, discover, requested_sql_targets, run_proof, snapshot
from qualification_controller import save
from staging_pause import metadata

ROOT = Path(__file__).resolve().parent
FOLDER = ROOT / "phase-b"
RUN = "52973016601"
TARGET = "recovery-drill-20261231t133507z-25be2f5b-sql"
# Recovered from paired, successful server admin-activity first/last records.
OPERATIONS = {
    "CLONE": "2bf98bf1-6b42-47be-87e1-e2d500000032",
    "DELETE": "1c8774e8-e3ff-4802-b396-f32500000032",
}


def read(args):
    return json.loads(subprocess.check_output(args, text=True, timeout=90))


def verify_operation(value, kind):
    if not (
        value.get("name") == OPERATIONS[kind]
        and value.get("targetId") == TARGET
        and value.get("operationType") == kind
        and value.get("status") == "DONE"
        and value.get("endTime")
        and not value.get("error")
    ):
        raise ValueError("Exact server operation must be terminal and successful")


def observe():
    proof = read_file(FOLDER / "qualification-verified.json")
    assert proof["trusted_qualification_validation"] == "pass"
    assert str(proof["run"]) == RUN
    baseline = read_file(FOLDER / "baseline.json")
    ledger = read_file(FOLDER / "latest.json")["resources"]
    assert len(ledger) == 5 and "sql/" + TARGET in ledger
    logs = subprocess.check_output(
        ["gh", "run", "view", RUN, "--repo", "qtrpartners/jarvis", "--log"],
        text=True,
        timeout=90,
    )
    assert requested_sql_targets(logs) == {TARGET}
    assert (
        len([x for x in logs.splitlines() if "$ gcloud sql instances clone " in x]) == 1
    )
    started = time.monotonic()
    observations = []
    while True:
        run = run_proof("recovery", RUN)
        assert run["status"] == "completed" and run["conclusion"] == "success"
        current = snapshot()
        assert discover(baseline, current, ledger, "recovery", RUN) == ledger
        present = {
            kind + "/" + x["name"]
            for kind in ("sql", "instances", "disks", "snapshots", "jobs")
            for x in current[kind]
        }
        assert not (set(ledger) & present), "An owned active resource remains"
        operations = {}
        for kind, name in OPERATIONS.items():
            value = read(
                [
                    GCLOUD,
                    "sql",
                    "operations",
                    "describe",
                    name,
                    "--project=qtr-jarvis-stage",
                    "--format=json(name,status,operationType,targetId,startTime,endTime,error)",
                ]
            )
            verify_operation(value, kind)
            operations[kind] = value
        # The deleted target's denied list call is not used as absence evidence.
        # Exact create/delete DONE records establish no pending operation on it.
        for instance in sorted({x["name"] for x in baseline["sql"] + current["sql"]}):
            values = read(
                [
                    GCLOUD,
                    "sql",
                    "operations",
                    "list",
                    "--instance=" + instance,
                    "--project=qtr-jarvis-stage",
                    "--filter=operationType=CLONE AND status!=DONE",
                    "--format=json(name,status,operationType,targetId)",
                ]
            )
            assert isinstance(values, list) and not values
        source = metadata()
        assert source == {"id": "1655388099525320374", "status": "TERMINATED"}
        assert not (FOLDER / "pause-supervisor-error.json").exists()
        elapsed = time.monotonic() - started
        item = {
            "at": datetime.now(UTC).isoformat(),
            "elapsed_monotonic_seconds": round(elapsed, 3),
            "active_owned_resources": 0,
            "exact_SQL_operations": operations,
            "known_current_instance_pending_clone_operations": 0,
            "source_same_identity_terminated": True,
        }
        observations.append(item)
        save(FOLDER / "manual-absence-observations-private.json", observations)
        print(
            json.dumps({k: v for k, v in item.items() if k != "exact_SQL_operations"}),
            flush=True,
        )
        if elapsed >= 180 and len(observations) >= 2:
            save(
                FOLDER / "active-resources-absent.json",
                {
                    "run_id": RUN,
                    "phase": "recovery",
                    "method": "manual read-only fallback: exact run/log/immutable resource identities; paired server operation IDs directly DONE; inventory and known-instance operation readbacks",
                    "original_observer_result": "failed at deleted-target operations list; retained, not converted to an empty list",
                    "repeated_absence_observation_window_seconds": round(elapsed, 3),
                    "observation_window_is_server_cleanup_duration": False,
                    "observation_count": len(observations),
                    "readback_completed_at": datetime.now(UTC).isoformat(),
                    "active_owned_resources": 0,
                    "exact_SQL_operations": operations,
                    "source_restoration": "separate supervisor/readback required",
                    "retained_snapshot_cost": "recycle-bin storage remains reserved",
                    "new_resource_start": False,
                },
            )
            return
        time.sleep(30)


def read_file(path):
    return json.loads(path.read_text())


if __name__ == "__main__":
    observe()
