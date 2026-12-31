"""Independent operator-side metadata observer; mutations require the lease flag."""

import argparse
import json
import re
import shlex
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

PROJECT = "qtr-jarvis-stage"
ZONE = "us-central1-a"
REGION = "us-central1"
GCLOUD = "/Users/josh/.local/share/jarvis-bootstrap/tools/google-cloud-sdk/bin/gcloud"
SUFFIX = {
    "sql": "sql",
    "snapshots": "notebook",
    "disks": "(?:notebook-restore|notebook-host)",
    "instances": "notebook-host",
}
LEASE = re.compile(
    r"https://github\.com/qtrpartners/jarvis/blob/[0-9a-f]{40}/docs/[A-Za-z0-9_./-]+\.md"
)
APPROVED_BASE = "41bdd689b99c42e903fda8d82e0ce25b6e59e4ce"
APPROVED_HEAD = "0dc2add9297d33dc7592ef503f8e4f2dcbcd204d"
APPROVED_TREE = "17ff50df7d026b05f2412ae9bfa3321173bb25cc"
HARNESS = APPROVED_HEAD
CALL_LOG = None


def run_proof(phase, run_id):
    value = json.loads(
        command(["gh", "api", f"repos/qtrpartners/jarvis/actions/runs/{run_id}"]).stdout
    )
    expected = (
        "maintenance-staging"
        if phase == "integration"
        else "maintenance-staging-recovery"
    )
    if not (
        bool(re.fullmatch(r"[0-9a-f]{40}", value["head_sha"]))
        and value["head_branch"] == "main"
        and value["event"] == "workflow_dispatch"
        and value["run_attempt"] == 1
        and value["actor"]["login"] == "joshuamyers22"
        and value["path"] == f".github/workflows/{expected}.yml"
    ):
        raise ValueError(
            "run differs from the exact owner-approved harness and workflow"
        )
    merged = json.loads(
        command(
            ["gh", "api", "repos/qtrpartners/jarvis/git/commits/" + value["head_sha"]]
        ).stdout
    )
    validate_merge(merged)
    return value


def validate_merge(value):
    if value.get("tree", {}).get("sha") != APPROVED_TREE or [
        p.get("sha") for p in value.get("parents", [])
    ] != [APPROVED_BASE, APPROVED_HEAD]:
        raise ValueError(
            "harness is not the approved normal merge with the exact reviewed tree"
        )


def proven_resources(phase, run_id, ledger):
    run_proof(phase, run_id)
    if phase == "integration":
        return set(ledger)
    logs = command(
        ["gh", "run", "view", run_id, "--repo", "qtrpartners/jarvis", "--log"],
        check=False,
    )
    if logs.returncode:
        return set()
    # Bind deletion to this exact protected run's recorded creation commands,
    # rather than trusting a resource-name prefix from another operator.
    lines = [
        x
        for x in logs.stdout.splitlines()
        if "$ gcloud " in x and (" create " in x or " clone " in x)
    ]
    text = "\n".join(lines)
    return {
        key
        for key, item in ledger.items()
        if re.search(
            r"(?<![a-z0-9-])" + re.escape(item["name"]) + r"(?![a-z0-9-])", text
        )
    }


def command(args, *, check=True):
    started = time.monotonic()
    result = subprocess.run(
        args, capture_output=True, text=True, timeout=90, check=False
    )
    if CALL_LOG:
        with CALL_LOG.open("a") as output:
            output.write(
                json.dumps(
                    {
                        "at": datetime.now(UTC).isoformat(),
                        "command_prefix": args[:5],
                        "exit": result.returncode,
                        "control_call_seconds": round(time.monotonic() - started, 3),
                        "duration_is_resource_runtime": False,
                    }
                )
                + "\n"
            )
    if check and result.returncode:
        raise RuntimeError(f"metadata/control call failed: {args[:4]}")
    return result


def snapshot():
    out = {"captured_at": datetime.now(UTC).isoformat(), "project": PROJECT}
    for kind in ("sql", "instances", "disks", "snapshots", "jobs"):
        if kind == "sql":
            args = ["sql", "instances", "list", "--format=json(name,createTime)"]
        elif kind == "jobs":
            args = [
                "run",
                "jobs",
                "list",
                f"--region={REGION}",
                "--format=json(metadata.name,metadata.uid,metadata.creationTimestamp)",
            ]
        else:
            args = ["compute", kind, "list", "--format=json(name,id,creationTimestamp)"]
        data = json.loads(
            command([GCLOUD, *args, f"--project={PROJECT}", "--quiet"]).stdout
        )
        out[kind] = [
            (
                {"name": x["metadata"]["name"], "identity": x["metadata"]["uid"]}
                if kind == "jobs"
                else {
                    "name": x["name"],
                    "identity": str(x.get("id") or x.get("createTime") or ""),
                }
            )
            for x in data
        ]
    return out


def discover(baseline, current, ledger, phase, run_id):
    if baseline["project"] != PROJECT or current["project"] != PROJECT:
        raise ValueError("stage-only observer")
    start = datetime.fromisoformat(baseline["captured_at"])
    groups = set()
    result = dict(ledger)
    for kind in SUFFIX | {"jobs": ""}:
        old = {x["name"] for x in baseline[kind]}
        for item in current[kind]:
            if item["name"] in old:
                continue
            if phase == "integration":
                if kind != "jobs" or item["name"] != f"jarvis-p43-{run_id}-1":
                    continue
            else:
                if kind == "jobs":
                    continue
                match = re.fullmatch(
                    r"recovery-drill-(\d{8}t\d{6}z-[0-9a-f]{8})-" + SUFFIX[kind],
                    item["name"],
                )
                if not match:
                    continue
                stamp = datetime.strptime(
                    match[1].split("-")[0], "%Y%m%dt%H%M%Sz"
                ).replace(tzinfo=UTC)
                if stamp.timestamp() < start.timestamp() - 1:
                    continue
                groups.add(match[1])
            if not item["identity"]:
                raise ValueError("resource has no immutable identity")
            key = kind + "/" + item["name"]
            if key in result and result[key]["identity"] != item["identity"]:
                raise ValueError("task resource identity changed")
            result[key] = dict(item, kind=kind)
    groups.update(
        re.fullmatch(r"recovery-drill-(\d{8}t\d{6}z-[0-9a-f]{8})-.*", x["name"])[1]
        for x in result.values()
        if x["kind"] != "jobs"
    )
    if len(groups) > 1:
        raise ValueError("multiple new drills; require manual ownership review")
    return result


def cleanup_commands(ledger, current, proven):
    result = []
    for kind in ("instances", "disks", "snapshots", "sql", "jobs"):
        now = {x["name"]: x["identity"] for x in current[kind]}
        for item in ledger.values():
            key = kind + "/" + item["name"]
            if key not in proven or item["kind"] != kind or item["name"] not in now:
                continue
            if now[item["name"]] != item["identity"]:
                raise ValueError(
                    "cleanup identity differs from the observed task resource"
                )
            name = item["name"]
            if kind == "jobs":
                args = ["run", "jobs", "delete", name, f"--region={REGION}"]
            elif kind == "sql":
                result.append(
                    [
                        GCLOUD,
                        "sql",
                        "instances",
                        "patch",
                        name,
                        "--no-deletion-protection",
                        f"--project={PROJECT}",
                        "--quiet",
                    ]
                )
                args = ["sql", "instances", "delete", name, "--async"]
            else:
                args = ["compute", kind, "delete", name, "--async"]
                if kind in ("instances", "disks"):
                    args += [f"--zone={ZONE}"]
                if kind == "instances":
                    args += ["--delete-disks=boot"]
            result.append([GCLOUD, *args, f"--project={PROJECT}", "--quiet"])
    return result


def requested_sql_targets(log_text):
    targets = set()
    for line in log_text.splitlines():
        if "$ gcloud sql instances clone " not in line:
            continue
        args = shlex.split(line.split("$ ", 1)[1])
        if args[:5] != [
            "gcloud",
            "sql",
            "instances",
            "clone",
            "research-stage-airflow",
        ]:
            raise ValueError("clone source differs from the approved staging database")
        if len(args) < 6 or not re.fullmatch(
            r"recovery-drill-\d{8}t\d{6}z-[0-9a-f]{8}-sql", args[5]
        ):
            raise ValueError("clone target differs from the single bounded drill")
        targets.add(args[5])
    if len(targets) > 1:
        raise ValueError("multiple clone targets; manual ownership review required")
    return targets


def pending_clone_operations(run_id, baseline, current, ledger):
    # Include the requested target even while it has not appeared in the instance
    # inventory. Exact-run logs retain the command before the clone request.
    run_proof("recovery", run_id)
    logs = command(
        ["gh", "run", "view", run_id, "--repo", "qtrpartners/jarvis", "--log"]
    )
    names = {item["name"] for item in baseline["sql"] + current["sql"]}
    names.update(item["name"] for item in ledger.values() if item["kind"] == "sql")
    names.update(requested_sql_targets(logs.stdout))
    pending = []
    for instance in sorted(names):
        value = json.loads(
            command(
                [
                    GCLOUD,
                    "sql",
                    "operations",
                    "list",
                    f"--instance={instance}",
                    f"--project={PROJECT}",
                    "--filter=operationType=CLONE AND status!=DONE",
                    "--format=json(name,status,operationType,targetId)",
                ]
            ).stdout
        )
        if not isinstance(value, list):
            raise TypeError("SQL operation readback is not a complete list")
        pending.extend(dict(item, queried_instance=instance) for item in value)
    return pending


def main():
    global CALL_LOG
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("baseline", "observe"))
    p.add_argument("--directory", type=Path, required=True)
    p.add_argument("--phase", choices=("integration", "recovery"))
    p.add_argument("--run-id")
    p.add_argument("--deadline")
    p.add_argument("--owner-approved-lease")
    args = p.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    CALL_LOG = args.directory / "control-calls.jsonl"
    basefile = args.directory / "baseline.json"
    if args.action == "baseline":
        if basefile.exists():
            p.error("baseline already exists; use a new phase directory")
        basefile.write_text(json.dumps(snapshot(), indent=2) + "\n")
        return
    if (
        not args.phase
        or not re.fullmatch(r"[0-9]+", args.run_id or "")
        or not args.deadline
    ):
        p.error("phase, exact GitHub run and UTC deadline are required")
    if args.owner_approved_lease and (
        not LEASE.fullmatch(args.owner_approved_lease)
        or ".." in args.owner_approved_lease
    ):
        p.error("invalid owner-approved frozen lease reference")
    deadline = datetime.fromisoformat(args.deadline.replace("Z", "+00:00"))
    run_proof(args.phase, args.run_id)
    baseline = json.loads(basefile.read_text())
    ledger = {}
    cleaning = False
    clean_since = None
    cleanup_deadline = deadline.timestamp() + 1800
    while True:
        current = snapshot()
        ledger = discover(baseline, current, ledger, args.phase, args.run_id)
        run = run_proof(args.phase, args.run_id)
        proven = (
            proven_resources(args.phase, args.run_id, ledger)
            if run["status"] == "completed"
            else set()
        )
        plans = cleanup_commands(ledger, current, proven)
        present = {
            kind + "/" + item["name"]
            for kind in SUFFIX | {"jobs": ""}
            for item in current[kind]
        }
        remaining = set(ledger) & present
        record = {
            "observed_at": current["captured_at"],
            "phase": args.phase,
            "run_id": args.run_id,
            "resources": ledger,
            "cleanup_commands": plans,
            "phase_deadline": args.deadline,
            "source_notebook_state_restoration": "separate operator readback required",
            "retained_snapshot_cost": "separate recycle-bin metadata readback required",
        }
        (args.directory / "latest.json").write_text(json.dumps(record, indent=2) + "\n")
        print(
            json.dumps(
                {
                    "at": current["captured_at"],
                    "observed_task_resources": len(ledger),
                    "remaining_cleanup_calls": len(plans),
                    "cleanup_mode": cleaning,
                }
            ),
            flush=True,
        )
        now = time.time()
        if (
            now >= deadline.timestamp() or run["status"] == "completed"
        ) and args.owner_approved_lease:
            if not cleaning:
                if run["status"] != "completed":
                    command(
                        [
                            "gh",
                            "run",
                            "cancel",
                            args.run_id,
                            "--repo",
                            "qtrpartners/jarvis",
                        ],
                        check=False,
                    )
                cleaning = True
            for plan in plans:
                command(plan, check=False)
            pending = (
                pending_clone_operations(args.run_id, baseline, current, ledger)
                if args.phase == "recovery"
                else []
            )
            if not remaining and not pending and run["status"] == "completed":
                clean_since = clean_since or time.monotonic()
                elapsed = time.monotonic() - clean_since
                if elapsed >= 180:
                    record["repeated_absence_observation_window_seconds"] = round(
                        elapsed, 3
                    )
                    record["readback_completed_at"] = datetime.now(UTC).isoformat()
                    record["observation_window_is_server_cleanup_duration"] = False
                    (args.directory / "active-resources-absent.json").write_text(
                        json.dumps(record, indent=2) + "\n"
                    )
                    return
            else:
                clean_since = None
            if now >= cleanup_deadline:
                raise RuntimeError(
                    "cleanup reserve exhausted; independent manual readback required"
                )
        elif now >= deadline.timestamp():
            return
        time.sleep(30)


if __name__ == "__main__":
    main()
