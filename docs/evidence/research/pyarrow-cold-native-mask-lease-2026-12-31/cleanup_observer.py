"""Read-only final cleanup observer; no creation, start, update or delete commands."""

import json
import subprocess
import time
import traceback
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from urllib.request import Request, urlopen

import inspection_controls as controls
from runtime_reads import PLAN, ROOT, save


def observation():
    token = subprocess.check_output(
        [controls.GCLOUD, "auth", "print-access-token"], text=True, timeout=30
    ).strip()

    def read(host, path, fields, extra=None):
        query = {"fields": fields, **(extra or {})}
        request = Request(
            "https://" + host + "/" + path + "?" + urllib.parse.urlencode(query),
            headers={"Authorization": "Bearer " + token},
        )
        with urlopen(request, timeout=20) as response:
            return json.load(response)

    vm_fields = "name,id,status,deletionProtection,disks,networkInterfaces,tags,metadata/fingerprint,metadata/items/key"
    disk_fields = "name,id,status,sizeGb,type,users,diskEncryptionKey/kmsKeyName,diskEncryptionKey/sha256"
    project = "compute/v1/projects/qtr-jarvis-prod"
    zone = project + "/zones/us-central1-a"
    calls = {}
    for role in controls.ROLES:
        calls["vm-" + role] = (
            "compute.googleapis.com",
            zone + "/instances/research-prod-" + role,
            vm_fields,
            None,
        )
        calls["disk-" + role] = (
            "compute.googleapis.com",
            zone + "/disks/" + PLAN["source_boot_disks"][role]["name"],
            disk_fields,
            None,
        )
    for kind in ("instances", "disks"):
        calls[kind] = (
            "compute.googleapis.com",
            zone + "/" + kind,
            "items/name,nextPageToken",
            {"filter": "name eq " + PLAN["prefix"] + ".*"},
        )
    calls["project"] = (
        "compute.googleapis.com",
        project,
        "commonInstanceMetadata/items/key",
        None,
    )
    calls["image"] = (
        "compute.googleapis.com",
        "compute/v1/projects/debian-cloud/global/images/"
        + PLAN["helper_image"]["name"],
        "name,id,selfLink,status,deprecated,architecture",
        None,
    )
    base = "v2/projects/qtr-jarvis-prod/locations/us-central1/jobs/research-job"
    calls["job"] = (
        "run.googleapis.com",
        base,
        "uid,template/template/containers/image",
        None,
    )
    calls["executions"] = (
        "run.googleapis.com",
        base + "/executions",
        "executions/completionTime,executions/runningCount,nextPageToken",
        {"pageSize": 100},
    )
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {key: pool.submit(read, *args) for key, args in calls.items()}
        values = {key: future.result() for key, future in futures.items()}
    current = {
        "production_vms": {r: values["vm-" + r] for r in controls.ROLES},
        "boot_disks": {r: values["disk-" + r] for r in controls.ROLES},
        "project_boot_script_keys": [
            x["key"]
            for x in values["project"]
            .get("commonInstanceMetadata", {})
            .get("items", [])
            if any(
                s in x["key"].lower()
                for s in ("startup", "shutdown", "user-data", "container-declaration")
            )
        ],
        "proposed_clean_helper_image": values["image"],
        "batch_job": values["job"],
        "batch_executions": values["executions"],
    }
    controls.validate_sources(PLAN, current)
    for role in controls.ROLES:
        assert (
            current["production_vms"][role]["metadata"]["fingerprint"]
            == PLAN["source_vms"][role]["metadata"]["fingerprint"]
        )
    for kind in ("instances", "disks"):
        assert not values[kind].get("nextPageToken") and not values[kind].get("items")
    assert values["job"]["uid"] == PLAN["expected_idle_batch_uid"]
    assert [
        x["image"].split("@")[-1]
        for x in values["job"]["template"]["template"]["containers"]
    ] == [PLAN["expected_idle_batch_image"].split("@")[-1]]
    assert not values["executions"].get("nextPageToken")
    assert all(
        x.get("completionTime") and x.get("runningCount", 0) == 0
        for x in values["executions"].get("executions", [])
    )
    return {
        "at": datetime.now(UTC).isoformat(),
        "all_task_resources_absent": True,
        "original_identity_and_stop_state_verified": True,
        "batch_uid_and_baseline_unchanged": True,
        "active_batch_executions": 0,
    }


def main():
    records = []
    deadline = datetime.fromisoformat(PLAN["cleanup_deadline"].replace("Z", "+00:00"))
    intent = json.loads((ROOT / "execution-intent.json").read_text())
    phase_deadline = datetime.fromisoformat(intent["requested_at"]) + timedelta(
        seconds=4500
    )
    deadline = min(deadline, phase_deadline, datetime.now(UTC) + timedelta(seconds=600))
    while True:
        if datetime.now(UTC) >= deadline:
            raise RuntimeError("Independent cleanup observation deadline exceeded")
        records.append(observation())
        start = datetime.fromisoformat(records[0]["at"])
        end = datetime.fromisoformat(records[-1]["at"])
        elapsed = (end - start).total_seconds()
        complete = elapsed >= 180 and len(records) >= 10
        value = {
            "samples": records,
            "elapsed_seconds": elapsed,
            "complete": complete,
            "independent_of_mutation_calls": True,
            "read_failure_policy": "Any failure exits with private diagnostics; no missing read is absence and no automatic mutation retry is permitted.",
        }
        save("independent-absence-final-private.json", value)
        if complete:
            print(
                json.dumps(
                    {
                        "cleanup": "pass",
                        "elapsed_seconds": elapsed,
                        "samples": len(records),
                        "originals": "stopped and unchanged",
                        "active_batch_executions": 0,
                    }
                ),
                flush=True,
            )
            return
        time.sleep(20)


if __name__ == "__main__":
    try:
        main()
    except BaseException:  # noqa: BLE001 - preserve read-only failure diagnostics before exit
        (ROOT / "independent-absence-final-failure-private.txt").write_text(
            traceback.format_exc()
        )
        (ROOT / "independent-absence-final-failure-private.txt").chmod(0o600)
        print(
            "Read-only cleanup verification failed; private diagnostic retained, no mutations attempted.",
            flush=True,
        )
        raise SystemExit(1)
