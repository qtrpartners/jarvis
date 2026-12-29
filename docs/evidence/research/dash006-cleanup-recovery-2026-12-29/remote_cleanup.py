"""Read operational metadata and remove one task's residue; never read backups."""

import hashlib
import json
import os
import re
import resource
import shutil
import subprocess
import tempfile
from pathlib import Path

import psycopg

SQL_DUMP_GUARD = 50_000_000
MEASUREMENT_BOUND = 64_000_000
ERRORS = (
    OSError,
    ValueError,
    TypeError,
    KeyError,
    RuntimeError,
    AttributeError,
    AssertionError,
    subprocess.SubprocessError,
    psycopg.Error,
)

STAGES = {
    "identity",
    "image",
    "source",
    "network",
    "admission",
    "bundle",
    "container",
    "probe",
    "readiness",
    "cleanup",
    "attestation",
    "activation",
    "metrics",
    "database",
    "query",
    "timeout",
    "cancelled",
    "expired",
}


def measure_dump(command, guard=SQL_DUMP_GUARD, bound=MEASUREMENT_BOUND):
    def cap():
        resource.setrlimit(resource.RLIMIT_FSIZE, (bound, bound))

    with tempfile.TemporaryFile(dir="/tmp") as output:
        result = subprocess.run(
            command,
            stdout=output,
            stderr=subprocess.DEVNULL,
            timeout=30,
            check=False,
            preexec_fn=cap,
        )
        size = os.fstat(output.fileno()).st_size
    return {
        "measurement_only": True,
        "stdout_bytes": size,
        "returncode": result.returncode,
        "existing_guard_bytes": guard,
        "measurement_bound_bytes": bound,
        "existing_guard_would_pass": result.returncode == 0 and 0 < size <= guard,
        "new_archive_created": False,
        "backup_contents_read_or_exposed": False,
    }


def publication_metadata(started, completed):
    from provider_pilot import owner
    from provider_runtime import world

    w = world()
    with owner(w) as db:
        db.execute("SET TRANSACTION READ ONLY")
        db.execute("SET LOCAL statement_timeout='5s'")
        rows = db.execute(
            "SELECT state,failure_code,count(*) FROM dashboard_candidate WHERE hub=%s AND app_id=%s AND actor=%s AND created_at>=%s::timestamptz AND created_at<=%s::timestamptz GROUP BY state,failure_code",
            (
                w["config"]["hub"],
                "demo",
                w["users"]["alice"]["username"],
                started,
                completed,
            ),
        ).fetchall()
    if len(rows) > 32:
        raise ValueError("MetadataRecordLimit")
    output = []
    for state, stage, count in rows:
        if (
            state not in {"checking", "ready", "failed", "committed"}
            or type(count) is not int
            or count < 0
        ):
            raise ValueError("InvalidCandidateMetadata")
        output.append(
            {
                "state": state,
                "failure_stage": stage
                if stage in STAGES
                else ("none" if stage is None else "other"),
                "count": count,
            }
        )
    return {
        "scope": "synthetic demo owner candidate state/stage counts within the failed run only",
        "candidates": output,
        "identifiers_usernames_reviews_payloads_excluded": True,
        "read_only": True,
    }


def remove_owned(operation, directory_base=Path("/opt/jarvis-dash005")):
    if not re.fullmatch("[a-f0-9]{32}", operation):
        raise ValueError("InvalidOperation")
    root = directory_base / ("dash006-client-" + operation)
    if root.is_symlink() or root.parent.resolve() != directory_base.resolve():
        raise ValueError("UnsafeOwnedDirectory")
    if (root / "browser-base-ownership.json").exists():
        raise ValueError("UnexpectedBrowserBaseOwnership")
    tag = "dash006-client-" + operation[:16]

    def ids(*args):
        return subprocess.check_output(args, text=True).split()

    container_filter = [
        "docker",
        "ps",
        "-aq",
        "--filter",
        "label=com.jarvis.task=" + tag,
    ]
    network_filter = [
        "docker",
        "network",
        "ls",
        "-q",
        "--filter",
        "label=com.jarvis.task=" + tag,
    ]
    image_filter = [
        "docker",
        "image",
        "ls",
        "-q",
        "--filter",
        "label=com.jarvis.task=" + tag,
    ]
    for item in ids(*container_filter):
        subprocess.run(["docker", "rm", "-f", item], check=True, capture_output=True)
    for item in ids(*network_filter):
        subprocess.run(
            ["docker", "network", "rm", item], check=True, capture_output=True
        )
    for item in set(ids(*image_filter)):
        subprocess.run(["docker", "image", "rm", item], check=True, capture_output=True)
    if ids(*container_filter) or ids(*network_filter) or ids(*image_filter):
        raise RuntimeError("OwnedResourcesRemain")
    marker = directory_base / ("dash006-" + operation + "-macos-arm64-chrome.json")
    if marker.is_symlink():
        raise ValueError("UnsafeOwnedMarker")
    if marker.exists():
        if not marker.is_file():
            raise ValueError("UnsafeOwnedMarker")
        value = json.loads(marker.read_text())
        if (
            value.get("operation") != operation
            or value.get("case") != "macos-arm64-chrome"
        ):
            raise ValueError("OwnedMarkerMismatch")
        marker.unlink()
    if root.exists():
        shutil.rmtree(root)
    return {
        "owned_client_containers": 0,
        "owned_client_networks": 0,
        "owned_task_images": 0,
        "operation_directory_removed": not root.exists(),
        "owned_marker_removed": not marker.exists(),
        "databases_backups_and_other_operations_preserved": True,
    }


def recover(operation, expected_backup_sha, started, completed):
    result = {
        "target_operation": operation,
        "errors": [],
        "new_snapshot_created": False,
        "snapshot_guard_changed": False,
    }
    try:
        result["publication_metadata"] = publication_metadata(started, completed)
    except ERRORS as error:
        result["errors"].append("PublicationMetadata:" + type(error).__name__)
    try:
        backup = Path("/opt/jarvis-dash005/provider_backup.py")
        result["backup_source_matches"] = (
            not backup.is_symlink()
            and hashlib.sha256(backup.read_bytes()).hexdigest() == expected_backup_sha
        )
        if not result["backup_source_matches"]:
            raise ValueError("BackupSourceDrift")
        inspect = json.loads(
            subprocess.check_output(
                ["docker", "inspect", "jarvis-dashboard-db"], text=True
            )
        )
        if (
            len(inspect) != 1
            or inspect[0]["Config"]["Labels"].get("com.jarvis.task")
            != "rex008-dashboard"
        ):
            raise ValueError("WrongDatabaseContainer")
        result["dump_size_measurement"] = measure_dump(
            [
                "docker",
                "exec",
                "jarvis-dashboard-db",
                "timeout",
                "-k",
                "2s",
                "25s",
                "pg_dumpall",
                "-U",
                "postgres",
            ]
        )
        measured = result["dump_size_measurement"]
        if measured["returncode"] != 0 and measured["stdout_bytes"] <= SQL_DUMP_GUARD:
            result["errors"].append("DumpSizeMeasurement:CommandIncomplete")
    except ERRORS as error:
        result["errors"].append("DumpSizeMeasurement:" + type(error).__name__)
    # Snapshot/metadata problems cannot again skip task residue removal.
    try:
        result["owned_cleanup"] = remove_owned(operation)
    except ERRORS as error:
        result["errors"].append("OwnedCleanup:" + type(error).__name__)
    return result
