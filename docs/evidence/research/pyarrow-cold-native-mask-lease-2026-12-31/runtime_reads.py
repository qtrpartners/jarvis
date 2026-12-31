"""Metadata/private-output utilities for the approved manual inspection sequence."""

import json
import subprocess
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import inspection_controls as controls

ROOT = Path(__file__).resolve().parent
PLAN = json.loads((ROOT / "inspection-plan-private.json").read_text())


def save(name, value):
    p = ROOT / name
    p.write_text(json.dumps(value, indent=2) + "\n")
    p.chmod(0o600)


def get(path, fields, *, optional=False, host="compute.googleapis.com", extra=None):

    token = subprocess.check_output(
        [controls.GCLOUD, "auth", "print-access-token"], text=True, timeout=30
    ).strip()
    request = Request(
        "https://"
        + host
        + ("/compute/v1/" if host == "compute.googleapis.com" else "/")
        + path
        + "?"
        + urllib.parse.urlencode(
            {**({"fields": fields} if fields else {}), **(extra or {})}
        ),
        headers={"Authorization": "Bearer " + token},
    )
    try:
        with urlopen(request, timeout=45) as response:
            return json.load(response)
    except HTTPError as error:
        if optional and error.code == 404:
            return None
        # Preserve the bounded provider reason without request headers/tokens.
        save(
            "api-read-failure-"
            + datetime.now(UTC).strftime("%H%M%S%f")
            + "-private.json",
            {
                "status": error.code,
                "host": host,
                "path": path,
                "body": error.read(65536).decode(errors="replace"),
                "retry_after": error.headers.get("Retry-After"),
                "automatic_retry": False,
            },
        )
        raise


def instance(name, *, optional=False):
    return get(
        f"projects/qtr-jarvis-prod/zones/us-central1-a/instances/{name}",
        "name,id,status,deletionProtection,machineType,disks,networkInterfaces,tags,metadata/fingerprint,metadata/items/key,scheduling,serviceAccounts,labels",
        optional=optional,
    )


def disk(name, *, optional=False):
    return get(
        f"projects/qtr-jarvis-prod/zones/us-central1-a/disks/{name}",
        "name,id,status,sizeGb,type,users,sourceDisk,sourceDiskId,sourceImage,sourceImageId,licenses,zone,diskEncryptionKey/kmsKeyName,diskEncryptionKey/sha256,labels,creationTimestamp",
        optional=optional,
    )


def refresh():
    with ThreadPoolExecutor(max_workers=4) as pool:
        vms = dict(
            zip(
                controls.ROLES,
                pool.map(lambda r: instance("research-prod-" + r), controls.ROLES),
            )
        )
        disks = dict(
            zip(
                controls.ROLES,
                pool.map(
                    lambda r: disk(PLAN["source_boot_disks"][r]["name"]), controls.ROLES
                ),
            )
        )
        absent_disks = list(
            pool.map(
                lambda r: disk(controls.new_name(PLAN, r), optional=True),
                controls.ROLES,
            )
        )
    absent_helper = instance(controls.new_name(PLAN, "helper"), optional=True) is None
    absent_helper_boot = disk(controls.new_name(PLAN, "helper"), optional=True) is None
    project = get("projects/qtr-jarvis-prod", "commonInstanceMetadata/items/key")
    keys = [
        x["key"] for x in project.get("commonInstanceMetadata", {}).get("items", [])
    ]
    image = get(
        "projects/debian-cloud/global/images/" + PLAN["helper_image"]["name"],
        "name,id,selfLink,diskSizeGb,status,deprecated,architecture",
    )
    batch_path = "v2/projects/qtr-jarvis-prod/locations/us-central1/jobs/research-job"
    batch_job = get(
        batch_path, "uid,template/template/containers/image", host="run.googleapis.com"
    )
    batch_executions = get(
        batch_path + "/executions",
        "executions/completionTime,executions/runningCount,nextPageToken",
        host="run.googleapis.com",
    )
    current = {
        "observed_at": datetime.now(UTC).isoformat(),
        "batch_job": batch_job,
        "batch_executions": batch_executions,
        "production_vms": vms,
        "boot_disks": disks,
        "project_boot_script_keys": [
            k
            for k in keys
            if any(
                s in k.lower()
                for s in ("startup", "shutdown", "user-data", "container-declaration")
            )
        ],
        "proposed_clean_helper_image": image,
        "new_resource_names_absent": absent_helper
        and absent_helper_boot
        and all(v is None for v in absent_disks),
    }
    controls.validate_sources(PLAN, current)
    for role in controls.ROLES:
        if (
            vms[role]["metadata"]["fingerprint"]
            != PLAN["source_vms"][role]["metadata"]["fingerprint"]
        ):
            raise ValueError("Original VM metadata changed after owner review")
    save("runtime-source-preflight.json", current)
    return current


def guest_snapshot():
    """One readiness read; caller spaces reads at least15seconds apart."""
    name = controls.new_name(PLAN, "helper")
    helper = instance(name)
    ledger = json.loads((ROOT / "resource-ledger.json").read_text())
    if helper["status"] != "RUNNING" or ledger.get("instances/" + name) != str(
        helper["id"]
    ):
        raise ValueError("Exact task helper must be running before readiness read")
    resource = (
        "projects/"
        + controls.PROJECT
        + "/zones/"
        + controls.ZONE
        + "/instances/"
        + name
    )
    value = get(
        resource + "/getGuestAttributes", None, extra={"queryPath": ""}, optional=True
    )
    result = {
        "observed_at": datetime.now(UTC).isoformat(),
        "helper_id": helper["id"],
        "resource": resource,
        "response": value,
    }
    save("guest-attributes-latest-private.json", result)
    return result


def private_command(name, args, *, timeout=180, input_text=None):
    started = datetime.now(UTC)
    try:
        result = subprocess.run(
            args,
            input=input_text,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        save(
            name + "-outcome-uncertain.json",
            {
                "at": datetime.now(UTC).isoformat(),
                "started": started.isoformat(),
                "timeout": error.timeout,
                "repeat_forbidden": True,
            },
        )
        raise
    for suffix, value in [("stdout", result.stdout), ("stderr", result.stderr)]:
        p = ROOT / (name + "-" + suffix + "-private.txt")
        p.write_text(value)
        p.chmod(0o600)
    save(
        name + "-command-result.json",
        {
            "started": started.isoformat(),
            "finished": datetime.now(UTC).isoformat(),
            "returncode": result.returncode,
            "repeat_forbidden": True,
            "duration_is_server_runtime": False,
        },
    )
    if result.returncode:
        raise RuntimeError(
            "Control call failed; inspect retained private diagnostics and do not repeat creation"
        )
    return result.stdout
