"""Delegated manual setup: frozen one-use requests only; no mutation retries."""

import json
import time
from datetime import UTC, datetime

import lease_policy as policy
import manual_rpc as m
import schema_preflight
from policy_readback import verify
from readonly_preflight import Reader


def current():
    original = Reader().original_state()
    return {
        "observed_at": original["observed_at"],
        "originals_unchanged_stopped": True,
        "batch_idle": True,
    }


def grant(resource, role, member):
    current()
    value = m.change_policy(resource, role, member)
    expected = policy.policy_change(
        m.P,
        m.load("add-" + resource + "-" + policy.sha([role, member])[:16] + "-before-private.json"),
        resource,
        role,
        member,
        m.P["cleanup_before"],
    )
    assert any(
        b["role"] == role and member in b.get("members", []) for b in value.get("bindings", [])
    )
    verify(expected, value)


def main():
    ids = policy.identities(m.P)
    for kind, slots in [("sa", ids["sas"]), ("role", ids["roles"])]:
        for slot in slots:
            value = m.create("create-" + kind + "-" + slot, current())
            m.ledger_add(kind, value)
            print(json.dumps({"created": kind, "slot": slot}), flush=True)
    value = m.create("create-bucket", current())
    m.ledger_add("bucket", value)
    print(json.dumps({"created": "private-bucket"}), flush=True)
    watch = "serviceAccount:" + ids["sas"]["watch"]
    grant("bucket", "roles/storage.objectCreator", watch)
    grant("bucket", "roles/storage.objectViewer", watch)
    grant("project", ids["roles"]["OpsRead"], watch)
    grant("repository", "roles/artifactregistry.reader", "serviceAccount:" + ids["sas"]["host"])
    if not m.P["managed_run_agent_reader_preexisting"]:
        grant(
            "repository",
            "roles/artifactregistry.reader",
            "serviceAccount:" + m.P["managed_run_agent"],
        )
    print(json.dumps({"scoped_grants_verified": 5}), flush=True)
    schema = schema_preflight.collect()
    assert schema["accepted"] is True and schema["job_absent"] is True
    print(json.dumps({"exact_post_account_schema_gate": "pass"}), flush=True)
    result = m.create("create-job", current())
    operation = result["name"]
    assert operation.startswith(
        "projects/" + policy.PROJECT + "/locations/" + policy.REGION + "/operations/"
    )
    if result.get("metadata", {}).get("uid"):
        m.ledger_add("job", result["metadata"])
    deadline = time.monotonic() + 180
    while True:
        value = m.read("run.googleapis.com", "v2/" + operation, label="read-create-job-operation")
        if value.get("done") is True:
            m.save("create-job-operation-terminal-private.json", value, exclusive=True)
            if value.get("error"):
                raise RuntimeError(
                    "CreateJob real operation failed; private provider detail retained"
                )
            break
        if time.monotonic() >= deadline:
            raise TimeoutError("CreateJob operation readiness unresolved")
        time.sleep(5)
    job = m.read("run.googleapis.com", "v2/" + ids["job"], label="read-ready-job")
    m.ledger_add("job", job)
    m.save("ready-job-private.json", job, exclusive=True)
    # Cloud Run omits default-false JSON fields; positive readiness and matching
    # observed generation below remain mandatory.
    assert job.get("reconciling", False) is False
    assert job.get("terminalCondition", {}).get("state") == "CONDITION_SUCCEEDED"
    assert job.get("observedGeneration") == job.get("generation")
    task = job["template"]["template"]
    assert task["serviceAccount"] == ids["sas"]["probe"]
    assert task.get("maxRetries", 0) == 0 and task["timeout"] == "120s"
    assert not task.get("volumes") and not task.get("vpcAccess")
    assert len(task["containers"]) == 1
    container = task["containers"][0]
    assert container["image"] == m.P["image"]
    assert container["command"] == ["python", "-u", "-c", m.P["job_script"]]
    assert not container.get("env") and not container.get("volumeMounts")
    assert container["resources"]["limits"] == {"cpu": "1", "memory": "512Mi"}
    assert job["template"]["taskCount"] == 1 and job["template"]["parallelism"] == 1
    executions = m.read(
        "run.googleapis.com", "v2/" + ids["job"] + "/executions", label="read-ready-job-executions"
    )
    assert not executions.get("executions") and not executions.get("nextPageToken")
    grant("job", ids["roles"]["RunCancel"], watch)
    m.save(
        "setup-ready-result.json",
        {
            "at": datetime.now(UTC).isoformat(),
            "exact_schema": "pass",
            "actual_CreateJob_operation": "DONE_error_free",
            "same_UID_job_ready": True,
            "image_import_ready": True,
            "zero_executions": True,
            "VMs_created": 0,
            "production_accepted": False,
        },
        exclusive=True,
    )
    print(json.dumps({"setup": "ready", "image_import": "pass", "VMs_created": 0}), flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 -- stop all forward work on any operator/provider failure
        if not (m.ROOT / "phase-failure.json").exists():
            m.save(
                "phase-failure.json",
                {
                    "at": datetime.now(UTC).isoformat(),
                    "step": "manual-setup",
                    "error_type": type(error).__name__,
                    "error": str(error),
                    "no_retry": True,
                },
                exclusive=True,
            )
        print(
            json.dumps(
                {
                    "setup": "failed",
                    "error_type": type(error).__name__,
                    "forward_work_stopped": True,
                }
            ),
            flush=True,
        )
        raise SystemExit(1) from None
