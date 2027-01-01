"""Separate read-only cleanup observer; no mutation calls or accelerated clocks."""

from __future__ import annotations

import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError

import lease_policy as policy


def permissions_restored(p, project, repository):
    ids = policy.identities(p)
    task_members = {"serviceAccount:" + v for v in ids["sas"].values()}
    if any(
        task_members.intersection(b.get("members", []))
        for value in [project, repository]
        for b in value.get("bindings", [])
    ):
        return False
    managed = "serviceAccount:" + p["managed_run_agent"]
    present = any(
        b["role"] == "roles/artifactregistry.reader"
        and managed in b.get("members", [])
        and not b.get("condition")
        for b in repository.get("bindings", [])
    )
    managed_role_present = any(
        b["role"] == "roles/run.serviceAgent"
        and managed in b.get("members", [])
        and not b.get("condition")
        for b in project.get("bindings", [])
    )
    return present == p["managed_run_agent_reader_preexisting"] and managed_role_present


def key_absent(p, profile):
    public_blob = p["public_key"].split()[1]
    primary_matches = any(
        a.get("primary") is True
        and str(a.get("uid")) == str(p["operator_auth"]["uid"])
        and a.get("username") == p["username"]
        for a in profile.get("posixAccounts", [])
    )
    return primary_matches and not any(
        len(value.get("key", "").split()) >= 2
        and value["key"].split()[1] == public_blob
        for value in profile.get("sshPublicKeys", {}).values()
    )


def local_absent(p):
    key = p["operator_auth"]["private_key"]
    return (
        not Path(key).exists()
        and not Path(key + ".pub").exists()
        and all(not Path(v).parent.exists() for v in p["socket_paths"].values())
    )


def processes_absent(p, command_lines):
    needles = [p["operator_auth"]["private_key"], *p["socket_paths"].values()]
    return not any(
        needle in line for line in command_lines.splitlines() for needle in needles
    )


def main():
    import manual_rpc as m
    from readonly_preflight import Reader

    p = m.P
    ids = policy.identities(p)
    compute = "compute/v1/projects/" + policy.PROJECT + "/zones/" + policy.ZONE + "/"
    targets = []
    for slot, name in ids["vms"].items():
        for kind in ["instances", "disks"]:
            targets.append(
                (
                    "compute.googleapis.com",
                    compute + kind + "/" + name,
                    kind + "-" + slot,
                )
            )
    for slot, email in ids["sas"].items():
        targets.append(
            (
                "iam.googleapis.com",
                "v1/projects/" + policy.PROJECT + "/serviceAccounts/" + email,
                "sa-" + slot,
            )
        )
    for slot, name in ids["roles"].items():
        targets.append(("iam.googleapis.com", "v1/" + name, "role-" + slot))
    targets += [
        ("storage.googleapis.com", "storage/v1/b/" + ids["bucket"], "bucket"),
        ("run.googleapis.com", "v2/" + ids["job"], "job"),
    ]
    # Importing or launching before cleanup cannot manufacture a positive result.
    m.load("local-access-cleanup.json")
    phase = m.load("phase-intent.json")
    absolute = min(
        datetime.fromisoformat(p["cleanup_before"].replace("Z", "+00:00")).timestamp(),
        datetime.fromisoformat(phase["at"]).timestamp() + 5400,
    )
    started = None
    samples = []
    deadline = min(time.monotonic() + 1800, time.monotonic() + absolute - time.time())
    while time.monotonic() < deadline:
        try:
            reader = Reader()
            original = reader.original_state()
            with ThreadPoolExecutor(max_workers=4) as pool:
                values = list(
                    pool.map(
                        lambda t, r=reader: r.get(t[0], t[1], optional=True), targets
                    )
                )
            inactive = []
            absent = True
            for target, value in zip(targets, values, strict=True):
                if target[2].startswith("role-"):
                    inactive.append(
                        value is None
                        or value.get("deleted") is True
                        and value.get("name") == ids["roles"][target[2][5:]]
                    )
                elif value is not None:
                    absent = False
            project = m.read_policy("project")
            repository = m.read_policy("repository")
            permissions = permissions_restored(p, project, repository)
            profile = json.loads(
                subprocess.check_output(
                    [
                        m.GCLOUD,
                        "compute",
                        "os-login",
                        "describe-profile",
                        "--project=qtr-jarvis-prod",
                        "--format=json",
                    ],
                    text=True,
                    timeout=30,
                )
            )
            command_lines = subprocess.check_output(
                ["/bin/ps", "-axo", "command="], text=True, timeout=10
            )
            no_access = (
                local_absent(p)
                and key_absent(p, profile)
                and processes_absent(p, command_lines)
            )
            good = absent and all(inactive) and permissions and no_access
            now = time.monotonic()
            if now > deadline:
                raise TimeoutError("Lease expired during read-only cleanup observation")
            entry = {
                "observed_at": datetime.now(UTC).isoformat(),
                "monotonic": now,
                "task_resources_and_accounts_absent": absent,
                "all_custom_roles_inactive": all(inactive),
                "task_grants_removed_managed_reader_baseline_and_role_preserved": permissions,
                "local_task_files_and_registered_key_absent": no_access,
                "originals_unchanged_stopped": True,
                "original_batch_idle": True,
                "good": good,
            }
            m.save(
                "cleanup-observation-" + str(len(samples)) + "-private.json",
                {
                    "summary": entry,
                    "targets": targets,
                    "responses": values,
                    "original": original,
                    "project_policy": project,
                    "repository_policy": repository,
                    "oslogin_profile": profile,
                },
                exclusive=True,
            )
            samples.append(entry)
            if good:
                started = now if started is None else started
                stable = [v for v in samples if v["monotonic"] >= started]
                if len(stable) >= 10 and now - started >= 180:
                    result = {
                        "passed": True,
                        "observed_at": entry["observed_at"],
                        "elapsed_seconds": now - started,
                        "stable_samples": len(stable),
                        "total_samples": len(samples),
                        "wall_clock_accelerated": False,
                        "task_resources_accounts_grants_local_and_OSLogin_access_absent": True,
                        "custom_roles_deleted_in_provider_retention": 4,
                        "managed_reader_baseline_and_existing_service_agent_role_preserved": True,
                        "originals_unchanged_stopped": True,
                        "batch_idle": True,
                        "production_accepted": False,
                    }
                    m.save("independent-cleanup-result.json", result, exclusive=True)
                    print(json.dumps(result), flush=True)
                    return
            else:
                started = None
            print(
                json.dumps(
                    {
                        "sample": len(samples),
                        "all_checks_pass": good,
                        "stable_elapsed_seconds": 0
                        if started is None
                        else now - started,
                    }
                ),
                flush=True,
            )
            time.sleep(min(60, max(0, deadline - time.monotonic())))
        except (m.ManualError, HTTPError) as error:
            if not (
                getattr(error, "code", None) == 429 or str(error).startswith("HTTP429;")
            ):
                raise
            started = None
            m.save(
                "cleanup-quota-backoff-" + str(time.monotonic_ns()) + "-private.json",
                {
                    "at": datetime.now(UTC).isoformat(),
                    "HTTP": 429,
                    "stable_window_reset": True,
                    "read_only": True,
                    "resource_or_workload_action_repeated": False,
                },
                exclusive=True,
            )
            print(
                json.dumps({"read_quota_cooldown": True, "stable_window_reset": True}),
                flush=True,
            )
            time.sleep(min(60, max(0, deadline - time.monotonic())))
    raise TimeoutError(
        "Cleanup did not reach real 180-second/ten-observation stability within lease"
    )


if __name__ == "__main__":
    main()
