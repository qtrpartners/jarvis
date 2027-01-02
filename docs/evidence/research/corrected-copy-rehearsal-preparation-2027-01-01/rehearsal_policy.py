"""Pure fresh-lease admission and request guard; no network or credential access."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

PROJECT = "qtr-jarvis-prod"
ZONE = "us-central1-a"
REGION = "us-central1"
ROLES = ("control", "feed", "notebook")
SLOTS = ("helper", "watch", *ROLES)
COMPUTE = f"compute/v1/projects/{PROJECT}/zones/{ZONE}"
PERMISSIONS = {
    "VmStop": ["compute.instances.get", "compute.instances.stop"],
    "DiskRead": ["compute.disks.get"],
    "CopyRead": ["compute.instances.get", "compute.disks.get"],
    "OpsRead": [
        "compute.zoneOperations.get",
        "compute.zoneOperations.list",
        "run.operations.get",
    ],
    "RunCancel": [
        "run.jobs.get",
        "run.jobs.run",
        "run.executions.cancel",
        "run.executions.get",
        "run.executions.list",
    ],
}


def sha(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def epoch(value):
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Timezone required")
    return result


def validate(p):
    if not re.fullmatch(r"jarvis-forward-[0-9a-f]{8}", p["prefix"]):
        raise ValueError("Exact new prefix required")
    if p["source_head"] != "715ea4a78c2cfab0b4c5fe1713c609dd07f0896e" or p["image"] != (
        "us-central1-docker.pkg.dev/qtr-jarvis-prod/research/base@sha256:"
        "f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d"
    ):
        raise ValueError("Frozen candidate or image differs")
    if p["custom_permissions"] != PERMISSIONS:
        raise ValueError("Permission expansion")
    if (
        p["original_changes_allowed"] is not False
        or p["production_deployment_allowed"] is not False
        or p["production_secret_or_database_access_allowed"] is not False
    ):
        raise ValueError("Original/secret/database authority forbidden")
    if (
        p["phase_cap_USD"] != "5.00"
        or p["cumulative_cap_USD"] != "32.00"
        or p["retained_prior_USD"] != "26.7938798050"
    ):
        raise ValueError("Frozen budgets required")
    if Decimal(p["retained_prior_USD"]) + Decimal(p["phase_cap_USD"]) > Decimal(
        p["cumulative_cap_USD"]
    ):
        raise ValueError("Budget exhausted")
    if p["resource_bounds"] != {
        "vms": 5,
        "max_vCPU": 6,
        "GiB": 510,
        "vm_starts": 8,
        "gcp_phase_seconds": 7200,
        "role_stop_seconds": 5400,
        "repair_seconds": 3600,
        "cleanup_seconds": 1800,
        "native_authentications": 4,
        "job_submissions": 1,
        "registry_copies": 0,
        "workflow_dispatches": 0,
    }:
        raise ValueError("Resource ceiling drift")
    if (
        len(set(p["protected_original_vm_ids"])) != 3
        or len(set(p["protected_original_disk_ids"])) != 4
    ):
        raise ValueError("All originals required")
    sources = p["source_disks"]
    if set(sources) != {"control", "feed", "notebook", "notebook-data"} or {
        x["id"] for x in sources.values()
    } != set(p["protected_original_disk_ids"]):
        raise ValueError("Exact four original disks required")
    if {r: int(v["sizeGb"]) for r, v in sources.items()} != {
        "control": 30,
        "feed": 30,
        "notebook": 200,
        "notebook-data": 200,
    }:
        raise ValueError("Copy size drift")
    if any(x.get("diskEncryptionKey") for x in sources.values()):
        raise ValueError("Unreviewed encryption route")
    if epoch(p["start_before"]) + timedelta(seconds=7200) > epoch(p["cleanup_before"]):
        raise ValueError("Full cleanup window required")
    if not p["network"].startswith(
        f"https://www.googleapis.com/compute/v1/projects/{PROJECT}/global/networks/"
    ) or not p["subnetwork"].startswith(
        f"https://www.googleapis.com/compute/v1/projects/{PROJECT}/regions/{REGION}/subnetworks/"
    ):
        raise ValueError("Exact existing private network required")


def approval(p, a, now):
    validate(p)
    flags = [
        "existing_publication_only",
        "acknowledge_prior_unknown_acceptance",
        "one_GCP_copy_phase",
        "eight_VM_starts",
        "four_native_authentications",
        "one_key_registration",
        "temporary_scoped_IAM",
        "guest_packages_and_copy_boot",
        "copy_data_and_configuration_writes",
        "one_job_and_worker_SIGKILL",
        "manual_delegation",
        "shortened_out_of_window_notice",
        "repository_reader_cleanup_exception",
    ]
    if not (
        a.get("owner") == "joshuamyers22"
        and a.get("plan_sha256") == sha(p)
        and all(a.get(k) is True for k in flags)
        and a.get("phase_cap_USD") == "5.00"
        and a.get("cumulative_cap_USD") == "32.00"
        and a.get("original_changes_allowed") is False
        and a.get("production_deployment_allowed") is False
        and re.fullmatch(
            r"https://github\.com/qtrpartners/jarvis/blob/[0-9a-f]{40}/docs/[A-Za-z0-9_./-]+\.md",
            a.get("review", ""),
        )
    ):
        raise ValueError("Fresh named exact lease approval required")
    if not epoch(p["not_before"]) <= now < epoch(p["start_before"]):
        raise ValueError("Lease window closed")


def identity(p):
    n = p["prefix"]
    nonce = n.rsplit("-", 1)[1]
    return {
        "vms": {r: n + "-" + r for r in SLOTS},
        "disks": {r: n + "-" + r for r in (*ROLES, "notebook-data")},
        "sas": {
            r: n + "-" + r + "@" + PROJECT + ".iam.gserviceaccount.com"
            for r in ("host", "watch", "probe")
        },
        "roles": {r: f"projects/{PROJECT}/roles/JarvisCopy{nonce}{r}" for r in PERMISSIONS},
        "bucket": n + "-state",
        "job": f"projects/{PROJECT}/locations/{REGION}/jobs/{n}",
    }


def requests(p, started):
    validate(p)
    ids = identity(p)
    n = p["prefix"]
    stop = started + timedelta(seconds=5400)
    end = started + timedelta(seconds=7200)
    if end > epoch(p["cleanup_before"]):
        raise ValueError("No complete 120-minute phase remains")
    result = {}

    def put(name, host, path, data, query=None):
        result[name] = {"host": host, "path": path, "method": "POST", "data": data}
        if query:
            result[name]["query"] = query

    for slot, email in ids["sas"].items():
        put(
            "create-sa-" + slot,
            "iam.googleapis.com",
            f"v1/projects/{PROJECT}/serviceAccounts",
            {
                "accountId": email.split("@")[0],
                "serviceAccount": {"displayName": n + " " + slot},
            },
        )
    for slot, name in ids["roles"].items():
        put(
            "create-role-" + slot,
            "iam.googleapis.com",
            f"v1/projects/{PROJECT}/roles",
            {
                "roleId": name.rsplit("/", 1)[1],
                "role": {
                    "title": n + " " + slot,
                    "description": "Disposable original-copy rehearsal only",
                    "stage": "GA",
                    "includedPermissions": PERMISSIONS[slot],
                },
            },
        )
    put(
        "create-bucket",
        "storage.googleapis.com",
        "storage/v1/b",
        {
            "name": ids["bucket"],
            "location": REGION,
            "iamConfiguration": {
                "uniformBucketLevelAccess": {"enabled": True},
                "publicAccessPrevention": "enforced",
            },
            "softDeletePolicy": {"retentionDurationSeconds": "0"},
            "versioning": {"enabled": False},
        },
        {"project": PROJECT},
    )
    for slot, source in p["source_disks"].items():
        put(
            "clone-" + slot,
            "compute.googleapis.com",
            COMPUTE + "/disks",
            {
                "name": ids["disks"][slot],
                "sourceDisk": source["selfLink"],
                "sizeGb": source["sizeGb"],
                "type": source["type"],
                "labels": {"jarvis-forward": n.rsplit("-", 1)[1]},
            },
        )
    from scripts.maintenance_copy_network import rules

    for name, body in rules(n, p["network"]).items():
        put(
            "create-firewall-" + name,
            "compute.googleapis.com",
            f"compute/v1/projects/{PROJECT}/global/firewalls",
            body,
        )
    for slot, name in ids["vms"].items():
        role = slot in ROLES
        disks = (
            [
                {
                    "boot": True,
                    "autoDelete": True,
                    "source": f"https://www.googleapis.com/{COMPUTE}/disks/{ids['disks'][slot]}",
                }
            ]
            if role
            else [
                {
                    "boot": True,
                    "autoDelete": True,
                    "initializeParams": {
                        "diskName": name,
                        "diskSizeGb": 30 if slot == "helper" else 20,
                        "diskType": f"zones/{ZONE}/diskTypes/pd-standard",
                        "sourceImage": p["helper_image"]["selfLink"],
                    },
                }
            ]
        )
        if slot == "notebook":
            disks.append(
                {
                    "boot": False,
                    "autoDelete": True,
                    "mode": "READ_WRITE",
                    "deviceName": "jarvis-notebooks",
                    "source": f"https://www.googleapis.com/{COMPUTE}/disks/{ids['disks']['notebook-data']}",
                }
            )
        metadata = [
            {"key": "enable-oslogin", "value": "TRUE"},
            {"key": "enable-guest-attributes", "value": "TRUE"},
            {"key": "block-project-ssh-keys", "value": "TRUE"},
            {"key": "jarvis-authdiag-username", "value": p["username"]},
            {"key": "jarvis-authdiag-publickey", "value": p["public_key"]},
            {"key": "startup-script", "value": p["startup_scripts"][slot]},
        ]
        put(
            "create-vm-" + slot,
            "compute.googleapis.com",
            COMPUTE + "/instances",
            {
                "name": name,
                "machineType": f"zones/{ZONE}/machineTypes/n1-standard-"
                + ("2" if slot == "control" else "1"),
                "deletionProtection": False,
                "labels": {"jarvis-forward": n.rsplit("-", 1)[1]},
                "networkInterfaces": [
                    {
                        "network": p["network"],
                        "subnetwork": p["subnetwork"],
                        "stackType": "IPV4_ONLY",
                    }
                ],
                "tags": {"items": p["iap_tags"]["items"] + ([n + "-copy"] if role else [])},
                "disks": disks,
                "serviceAccounts": [
                    {
                        "email": ids["sas"]["watch" if slot == "watch" else "host"],
                        "scopes": ["https://www.googleapis.com/auth/cloud-platform"],
                    }
                ],
                "scheduling": {
                    "automaticRestart": False,
                    "instanceTerminationAction": "STOP" if role else "DELETE",
                    "terminationTime": (stop if role else end).isoformat(),
                },
                "metadata": {"items": metadata},
            },
        )
    put(
        "create-job",
        "run.googleapis.com",
        f"v2/projects/{PROJECT}/locations/{REGION}/jobs",
        {
            "labels": {"jarvis-forward": n.rsplit("-", 1)[1]},
            "template": {
                "taskCount": 1,
                "parallelism": 1,
                "template": {
                    "serviceAccount": ids["sas"]["probe"],
                    "maxRetries": 0,
                    "timeout": "120s",
                    "containers": [
                        {
                            "name": "probe",
                            "image": p["image"],
                            "command": ["python", "-u", "-c", p["job_script"]],
                            "resources": {"limits": {"cpu": "1", "memory": "512Mi"}},
                        }
                    ],
                },
            },
        },
        {"jobId": n},
    )
    return result


def authorize_creation(root, p, a, started, step, request, now):
    approval(p, a, started)
    if now > started + timedelta(seconds=1800):
        raise ValueError("Creation window closed")
    expected = requests(p, started)
    if step not in expected or request != expected[step]:
        raise ValueError("Exact frozen request required")
    intent = Path(root) / (step + "-intent.json")
    with intent.open("x") as stream:
        json.dump(
            {
                "plan_sha256": sha(p),
                "request_sha256": sha(request),
                "no_retry": True,
                "at": now.isoformat(),
            },
            stream,
        )
    return intent


def bindings(p):
    ids = identity(p)

    def sa(r):
        return "serviceAccount:" + ids["sas"][r]

    result = {
        "project": {(ids["roles"]["OpsRead"], sa("watch"))},
        "repository": {("roles/artifactregistry.reader", sa("host"))},
        "bucket": {
            ("roles/storage.objectCreator", sa("watch")),
            ("roles/storage.objectViewer", sa("watch")),
        },
        "job": {(ids["roles"]["RunCancel"], sa("watch"))},
        "vm/helper": {(ids["roles"]["CopyRead"], sa("host"))},
    }
    for role in ROLES:
        result["vm/" + role] = {(ids["roles"]["VmStop"], sa("watch"))}
        result["disk/" + role] = {
            (ids["roles"]["DiskRead"], sa("watch")),
            (ids["roles"]["CopyRead"], sa("host")),
        }
    result["disk/notebook-data"] = {(ids["roles"]["CopyRead"], sa("host"))}
    return result


def policy_change(p, old, resource, role, member, expires, *, remove=False):
    import copy

    validate(p)
    if (role, member) not in bindings(p).get(resource, set()):
        raise ValueError("Permission/resource/member outside exact lease")
    if not old.get("etag"):
        raise ValueError("Fresh provider etag required")
    if epoch(expires) > epoch(p["cleanup_before"]):
        raise ValueError("IAM expiry exceeds cleanup deadline")
    condition = (
        None
        if resource == "repository"
        else {
            "title": p["prefix"] + "-expiry",
            "expression": "request.time < timestamp('" + expires + "')",
        }
    )
    value = copy.deepcopy(old)
    if condition:
        value["version"] = 3
    elif any(b.get("condition") for b in old.get("bindings", [])):
        raise ValueError("Unexpected repository condition")
    match = next(
        (
            b
            for b in value.get("bindings", [])
            if b["role"] == role and b.get("condition") == condition
        ),
        None,
    )
    if remove:
        if match:
            match["members"] = [m for m in match["members"] if m != member]
            value["bindings"] = [b for b in value["bindings"] if b.get("members")]
    elif match is None:
        row = {"role": role, "members": [member]}
        if condition:
            row["condition"] = condition
        value.setdefault("bindings", []).append(row)
    elif member in match["members"]:
        raise FileExistsError("Already granted; reconcile, never replay")
    else:
        match["members"].append(member)
    return value


def owned(p, kind, value, ledger, *, deleting=False):
    ids = identity(p)
    names = {
        "vm": set(ids["vms"].values()),
        "disk": set(ids["disks"].values()) | {ids["vms"][r] for r in ("helper", "watch")},
        "sa": set(ids["sas"].values()),
        "role": set(ids["roles"].values()),
        "bucket": {ids["bucket"]},
        "job": {ids["job"]},
        "firewall": {p["prefix"] + "-allow-google", p["prefix"] + "-deny-egress"},
    }
    name = value.get("email") if kind == "sa" else value.get("name")
    identifier = str(
        value.get("id")
        or value.get("uniqueId")
        or value.get("uid")
        or (value.get("etag") if kind == "role" else value.get("projectNumber"))
        or ""
    )
    if (
        name not in names.get(kind, set())
        or not identifier
        or ledger.get(kind + "/" + name) != identifier
        or identifier in p["protected_original_vm_ids"] + p["protected_original_disk_ids"]
    ):
        raise ValueError("Positive task-owned identity required")
    if kind == "disk" and deleting and value.get("users"):
        raise ValueError("Attached copies cannot be deleted")
    if kind == "vm" and (
        value.get("deletionProtection", False)
        or any(
            n.get("accessConfigs") or n.get("ipv6AccessConfigs")
            for n in value.get("networkInterfaces", [])
        )
    ):
        raise ValueError("Only disposable private VMs may be controlled")
    return True


def verify_assets(root, p):
    root = Path(root)
    if not p.get("asset_sha256"):
        raise ValueError("Final complete asset freeze required")
    for name, wanted in p["asset_sha256"].items():
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Confined asset required")
        path = root / relative
        if (
            path.is_symlink()
            or not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest() != wanted
        ):
            raise ValueError("Frozen reviewed asset differs")
    source = Path(p["tooling_directory"])
    for name, wanted in {**p["source_members"], **p["tooling_sha256"]}.items():
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Confined tooling source required")
        path = source / relative
        if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != wanted:
            raise ValueError("Frozen runtime or corrected tooling differs")


def derive_scope(p, ledger, values, started, sockets):
    from scripts.maintenance_copy_application import COMMANDS

    validate(p)
    ids = identity(p)
    required = {
        "vms",
        "disks",
        "job",
        "watch",
        "firewalls",
        "ready",
        "stage",
        "data_uuid",
        "postgres_tar_sha256",
        "identities",
        "data_device_suffix",
    }
    if set(values) != required:
        raise ValueError("Complete closed live derivation required")
    validate_derived_inputs(p, values)
    for role in ROLES:
        vm = values["vms"][role]
        disk = values["disks"][role]
        owned(p, "vm", vm, ledger)
        owned(p, "disk", disk, ledger)
        stage = values["stage"][role]
        ready = values["ready"][role]
        if (
            vm["status"] != "TERMINATED"
            or str(disk.get("sourceDiskId")) != p["source_disks"][role]["id"]
            or ready["instance_id"] != vm["id"]
            or ready["role"] != role
            or not stage["configuration_preservation"]["all10masked"]
            or ready["contract_sha256"] != stage["offline_contract"]["contract_sha256"]
            or ready["offline_receipt_sha256"] != stage["offline_receipt_sha256"]
            or not ready["preservation"]["all10masked"]
        ):
            raise ValueError(
                "All-role inhibition and complete owner-bound copied preparation required"
            )
    data = values["disks"]["notebook-data"]
    owned(p, "disk", data, ledger)
    if str(data.get("sourceDiskId")) != p["source_disks"]["notebook-data"]["id"]:
        raise ValueError("Data source identity differs")
    if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", values["data_uuid"]):
        raise ValueError("Measured data UUID required")
    owned(p, "vm", values["watch"], ledger)
    owned(p, "job", values["job"], ledger)
    from scripts.maintenance_copy_network import rules

    firewall_specs = rules(p["prefix"], p["network"])
    firewall_ids = {}
    for name, spec in firewall_specs.items():
        actual = values["firewalls"][name]
        owned(p, "firewall", actual, ledger)
        if {k: actual.get(k, False) if k == "disabled" else actual.get(k) for k in spec} != spec:
            raise ValueError("Actual firewall differs")
        firewall_ids[name] = str(actual["id"])
    scope = {
        "kind": "qualification",
        "prefix": p["prefix"],
        "image": p["image"],
        "forbidden_digests": [
            "sha256:2d9ab91a4882a3d91fd3b9ccee5a93135524edb031d72d19df916a1210068ee3"
        ],
        "vms": values["vms"],
        "boot_disks": {r: values["disks"][r] for r in ROLES},
        "job": values["job"],
        "supervisor_id": values["watch"]["id"],
        "controller_id": "owner-attended-original-copy-rehearsal",
        "not_before": (started + timedelta(seconds=1800)).isoformat(),
        "expires": (started + timedelta(seconds=5400)).isoformat(),
        "cleanup_expires": (started + timedelta(seconds=7200)).isoformat(),
        "state_bucket": ids["bucket"],
        "host_agent_sha256": p["host_agent_sha256"],
        "qualification_fault": "worker-loss-after-submit",
        "operator_auth": p["operator_auth"],
        "hosts": {},
        "native_masters": {},
        "offline_inhibition": {},
        "original_copy_rehearsal": {
            "roles": {},
            "original_changes_authorized": False,
            "production_database_access_from_applications": False,
            "original_vm_ids": p["protected_original_vm_ids"],
            "original_disk_ids": p["protected_original_disk_ids"],
            "notebook_data_copy": {
                "name": data["name"],
                "id": str(data["id"]),
                "source_disk_id": p["source_disks"]["notebook-data"]["id"],
            },
            "network": p["network"],
            "firewalls": firewall_specs,
            "firewall_ids": firewall_ids,
        },
    }
    for role in ROLES:
        stage = values["stage"][role]
        vm = values["vms"][role]
        disk = values["disks"][role]
        scope["hosts"][role] = {
            "copy_contract_sha256": stage["offline_contract"]["contract_sha256"],
            "offline_receipt_sha256": stage["offline_receipt_sha256"],
            "module_sha256": p["host_module_sha256"],
            "retained_commands": COMMANDS[role],
            **({"postgres_tar_sha256": values["postgres_tar_sha256"]} if role == "control" else {}),
            **(
                {
                    "notebook_device": "/dev/disk/by-id/google-jarvis-notebooks"
                    + values["data_device_suffix"],
                    "notebook_fs_uuid": values["data_uuid"],
                }
                if role == "notebook"
                else {}
            ),
        }
        scope["native_masters"][role] = {
            "socket": sockets[role],
            "instance_id": vm["id"],
            "strict_host_key_pinning": True,
            "authenticated_once": False,
            "username": p["username"],
        }
        scope["offline_inhibition"][role] = {
            "instance_id": vm["id"],
            "boot_disk_id": disk["id"],
            "all10masked": True,
            "receipt_sha256": stage["offline_receipt_sha256"],
        }
        scope["original_copy_rehearsal"]["roles"][role] = {
            "source_disk_id": p["source_disks"][role]["id"],
            "copy_disk_id": disk["id"],
        }
    return scope


def validate_derived_inputs(p, values):
    from scripts.maintenance_copy_boot import SOURCE_MODULES
    from scripts.maintenance_copy_contract import digest, validate_identity

    if set(p["source_vm_ids_by_role"]) != set(ROLES) or set(
        p["source_vm_ids_by_role"].values()
    ) != set(p["protected_original_vm_ids"]):
        raise ValueError("Exact original VM role mapping required")
    expected = {
        "scripts/" + n + ".py": p["source_members"]["scripts/" + n + ".py"] for n in SOURCE_MODULES
    }
    for role in ROLES:
        record = values["identities"][role]
        validate_identity(record, role)
        if (
            record["source_vm_id"] != p["source_vm_ids_by_role"][role]
            or record["source_disk_id"] != p["source_disks"][role]["id"]
            or record["copy_disk_id"] != values["disks"][role]["id"]
            or record["copy_name"] != p["prefix"] + "-" + role
            or record["source_review_sha256"] != p["retained_inventory_sha256"][role]
            or values["stage"][role]["offline_contract"]["identity_sha256"] != digest(record)
            or values["stage"][role]["source_sha256"] != expected
            or values["stage"][role]["original_changes_authorized"] is not False
            or values["ready"][role]["original_changes_authorized"] is not False
        ):
            raise ValueError(
                "Measured copied identity/source is not a closed parent-approved derivation"
            )
    if (
        values["stage"]["control"]["postgres_tar_sha256"] != values["postgres_tar_sha256"]
        or not re.fullmatch(r"[0-9a-f]{64}", values["postgres_tar_sha256"])
        or values["data_device_suffix"] not in {"", "-part1"}
    ):
        raise ValueError("Exact prefetched fixture and measured data layout required")


def control_request(p, ledger, operation, slot, current, *, helper=None):
    """Compile only owned attach/detach/stop/cleanup; no start or original action."""
    validate(p)
    ids = identity(p)
    request = {"host": "compute.googleapis.com", "method": "POST", "path": ""}
    if operation in {"attach", "detach"}:
        if slot not in ids["disks"] or helper is None:
            raise ValueError("Only a reviewed new copy can be attached")
        owned(p, "vm", helper, ledger)
        owned(p, "disk", current, ledger)
        if helper["name"] != ids["vms"]["helper"] or current["name"] != ids["disks"][slot]:
            raise ValueError("Only the exact task helper/copy pair is eligible")
        if str(current.get("sourceDiskId")) != p["source_disks"][slot]["id"]:
            raise ValueError("Copy provenance changed")
        device = "copy-" + slot
        # The helper's boot disk is never selected by this alias.
        request["path"] = (
            COMPUTE
            + "/instances/"
            + helper["name"]
            + "/"
            + ("attachDisk" if operation == "attach" else "detachDisk")
        )
        attached = [v for v in helper.get("disks", []) if v.get("deviceName") == device]
        if operation == "attach":
            if current.get("users") or attached:
                raise ValueError("New unmounted/unattached copy required")
            request["data"] = {
                "source": f"https://www.googleapis.com/{COMPUTE}/disks/" + current["name"],
                "deviceName": device,
                "boot": False,
                "autoDelete": False,
                "mode": "READ_WRITE",
            }
        else:
            if len(attached) != 1 or not attached[0].get("source", "").endswith(
                "/disks/" + current["name"]
            ):
                raise ValueError("Exact helper attachment required")
            request["query"] = {"deviceName": device}
    elif operation == "isolate-helper":
        owned(p, "vm", current, ledger)
        if (
            slot != "helper"
            or current["name"] != ids["vms"]["helper"]
            or len(current["disks"]) != 1
            or current.get("tags", {}).get("items") != p["iap_tags"]["items"]
            or not current.get("tags", {}).get("fingerprint")
        ):
            raise ValueError("Only the sole-boot clean helper may receive the task isolation tag")
        request["path"] = COMPUTE + "/instances/" + current["name"] + "/setTags"
        request["data"] = {
            "fingerprint": current["tags"]["fingerprint"],
            "items": p["iap_tags"]["items"] + [p["prefix"] + "-copy"],
        }
    elif operation == "stop":
        owned(p, "vm", current, ledger)
        if slot not in ids["vms"] or current["name"] != ids["vms"][slot]:
            raise ValueError("Exact task VM required")
        request["path"] = COMPUTE + "/instances/" + current["name"] + "/stop"
    elif operation == "delete":
        kind, which = slot.split("/", 1)
        owned(p, kind, current, ledger, deleting=True)
        request["method"] = "DELETE"
        if kind == "vm" and which in ids["vms"] and current["name"] == ids["vms"][which]:
            request["path"] = COMPUTE + "/instances/" + current["name"]
        elif kind == "disk" and current["name"] in set(ids["disks"].values()) | {
            ids["vms"][r] for r in ("helper", "watch")
        }:
            request["path"] = COMPUTE + "/disks/" + current["name"]
        elif kind == "firewall":
            request["path"] = f"compute/v1/projects/{PROJECT}/global/firewalls/" + current["name"]
        elif kind == "sa":
            request.update(
                host="iam.googleapis.com",
                path="v1/projects/" + PROJECT + "/serviceAccounts/" + current["email"],
            )
        elif kind == "role":
            slot_name = next((s for s, v in ids["roles"].items() if v == current["name"]), None)
            if slot_name is None or sorted(current.get("includedPermissions", [])) != sorted(
                PERMISSIONS[slot_name]
            ):
                raise ValueError("Role permission definition drift")
            request.update(
                host="iam.googleapis.com",
                path="v1/" + current["name"],
                query={"etag": current["etag"]},
            )
        elif kind == "job":
            if not current.get("etag"):
                raise ValueError("Fresh job etag required")
            request.update(
                host="run.googleapis.com",
                path="v2/" + current["name"],
                query={"etag": current["etag"]},
            )
        elif kind == "bucket":
            request.update(host="storage.googleapis.com", path="storage/v1/b/" + current["name"])
        else:
            raise ValueError("Exact task cleanup type required")
    else:
        raise ValueError("No start, rollback, shell or original operation is delegated")
    return request
