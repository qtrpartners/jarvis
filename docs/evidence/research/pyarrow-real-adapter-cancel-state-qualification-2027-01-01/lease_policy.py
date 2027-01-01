"""Pure guards for one isolated real-provider qualification; no cloud executor."""

from __future__ import annotations

import copy
import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal

PROJECT = "qtr-jarvis-prod"
ZONE = "us-central1-a"
REGION = "us-central1"
ROLES = ("control", "feed", "notebook")
SLOTS = (*ROLES, "watch")
PERMISSIONS = {
    "VmStop": ("compute.instances.get", "compute.instances.stop"),
    "DiskRead": ("compute.disks.get",),
    "OpsRead": (
        "compute.zoneOperations.get",
        "compute.zoneOperations.list",
        "run.operations.get",
    ),
    "RunCancel": (
        "run.jobs.get",
        "run.jobs.run",
        "run.executions.cancel",
        "run.executions.get",
        "run.executions.list",
    ),
}


def sha(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def validate_plan(p):
    if not re.fullmatch(r"jarvis-forward-[0-9a-f]{8}", p["prefix"]):
        raise ValueError("Exact fresh prefix required")
    if p["source_head"] != "b8f264ec0cc80ebcc4b18b50e6ffdc9024e83aa5":
        raise ValueError("Frozen source differs")
    if p["phase_cap_USD"] != "1.50" or p["cumulative_cap_USD"] != "21.00":
        raise ValueError("Reviewed caps required")
    if (
        p.get("repository_iam_expiry_exception")
        != "staged-host-and-managed-reader-revoked-on-cleanup"
    ):
        raise ValueError("Exact repository-only expiry exception required")
    if p.get("repository_project") != "qtr-jarvis-stage":
        raise ValueError("Exact staging repository required")
    if not re.fullmatch(
        r"service-[1-9][0-9]{5,19}@serverless-robot-prod\.iam\.gserviceaccount\.com",
        p.get("managed_run_agent", ""),
    ):
        raise ValueError("Positively derived existing managed service agent required")
    if type(p.get("managed_run_agent_reader_preexisting")) is not bool:
        raise ValueError("Existing managed reader baseline must be explicit")
    if p.get("image") != (
        "us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base@"
        "sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d"
    ):
        raise ValueError("Exact existing qualified staged manifest required")
    if p["cpu_count"] != 4 or p["boot_GiB"] != {
        "control": 30,
        "feed": 30,
        "notebook": 30,
        "watch": 20,
    }:
        raise ValueError("Resource size drift")
    if p["custom_permissions"] != {k: list(v) for k, v in PERMISSIONS.items()}:
        raise ValueError("Permission expansion")
    if Decimal(p["retained_total_USD"]) > Decimal("21.00"):
        raise ValueError("Budget exhausted")
    if Decimal(p["new_phase_reservation_USD"]) > Decimal("1.50"):
        raise ValueError("Phase reservation exhausted")
    if Decimal(p["retained_prior_USD"]) != Decimal("19.3326468650") or Decimal(
        p["retained_total_USD"]
    ) != Decimal(p["retained_prior_USD"]) + Decimal(p["new_phase_reservation_USD"]):
        raise ValueError("No prior worst-case reservation may be reclaimed")
    if (
        p["original_changes_allowed"] is not False
        or p["production_deployment_allowed"] is not False
    ):
        raise ValueError("No original authority")


def validate_approval(p, a, now=None):
    validate_plan(p)
    now = now or datetime.now(UTC)
    if not (
        a.get("owner") == "joshuamyers22"
        and a.get("plan_sha256") == sha(p)
        and all(
            a.get(k) is True
            for k in [
                "one_phase",
                "temporary_scoped_IAM",
                "guest_package_installation",
                "one_key_registration",
                "seven_VM_starts",
                "three_native_authentications",
                "one_job_submission",
                "worker_SIGKILL",
                "manual_delegation",
                "shortened_notice",
                "repository_unconditional_binding_authorized",
                "staging_managed_agent_reader_authorized",
            ]
        )
        and a.get("phase_cap_USD") == "1.50"
        and a.get("cumulative_cap_USD") == "21.00"
        and a.get("original_changes_allowed") is False
        and a.get("production_deployment_allowed") is False
        and re.fullmatch(
            r"https://github\.com/qtrpartners/jarvis/blob/[0-9a-f]{40}/docs/[A-Za-z0-9_./-]+\.md",
            a.get("review", ""),
        )
    ):
        raise ValueError("Fresh exact owner resource/IAM/cost approval required")
    if (
        not datetime.fromisoformat(p["not_before"].replace("Z", "+00:00"))
        <= now
        < datetime.fromisoformat(p["start_before"].replace("Z", "+00:00"))
    ):
        raise ValueError("Lease start window expired")


def identities(p):
    prefix = p["prefix"]
    nonce = prefix.rsplit("-", 1)[1]
    return {
        "vms": {r: prefix + "-" + r for r in SLOTS},
        "sas": {
            r: prefix + "-" + r + "@" + PROJECT + ".iam.gserviceaccount.com"
            for r in ["host", "watch", "probe"]
        },
        "roles": {
            k: "projects/" + PROJECT + "/roles/JarvisForward" + nonce + k
            for k in PERMISSIONS
        },
        "bucket": prefix + "-state",
        "job": "projects/" + PROJECT + "/locations/" + REGION + "/jobs/" + prefix,
    }


def validate_admission(p, current):
    validate_plan(p)
    registry = current.get("registry_preflight", {})
    if not (
        registry.get("manifest_exists") is True
        and registry.get("immutable_reference_sha256")
        == hashlib.sha256(p["image"].encode()).hexdigest()
        and registry.get("managed_agent_sha256")
        == hashlib.sha256(p["managed_run_agent"].encode()).hexdigest()
        and registry.get("managed_agent_role_confirmed") is True
        and registry.get("managed_reader_preexisting")
        == p["managed_run_agent_reader_preexisting"]
        and registry.get("operator_exact_repository_permissions") is True
        and registry.get("publication_or_promotion_performed") is False
    ):
        raise ValueError(
            "Exact existing manifest and scoped registry prerequisites required"
        )
    registry_age = (
        datetime.now(UTC) - datetime.fromisoformat(registry["observed_at"])
    ).total_seconds()
    if not 0 <= registry_age <= 60:
        raise ValueError("Fresh registry prerequisite required")
    proof = current.get("schema_preflight", {})
    expected = copy.deepcopy(
        create_requests(
            p, datetime.fromisoformat(p["not_before"].replace("Z", "+00:00"))
        )["create-job"]
    )
    expected["data"]["labels"]["jarvis-forward"] = "<closed-task-label>"
    expected["query"]["jobId"] = "<closed-task-prefix>"
    expected["data"]["template"]["template"]["serviceAccount"] = (
        "<closed-task-probe-account>"
    )
    if not (
        proof.get("mode") == "retained-prototype-schema"
        and proof.get("accepted_HTTP") == 200
        and proof.get("job_absent") is True
        and proof.get("applies_to_source_head", proof.get("source_head"))
        == p["source_head"]
        and proof.get("normalized_request_sha256") == sha(expected)
        and proof.get("future_identity_qualified") is False
        and proof.get("runtime_or_IAM_qualified") is False
    ):
        raise ValueError("Bound non-persisting prototype schema admission required")
    age = (
        datetime.now(UTC) - datetime.fromisoformat(current["observed_at"])
    ).total_seconds()
    if not 0 <= age <= 60:
        raise ValueError("Fresh admission required")
    original_age = (
        datetime.now(UTC) - datetime.fromisoformat(current["original_observed_at"])
    ).total_seconds()
    if not 0 <= original_age <= 60:
        raise ValueError("Fresh original containment observation required")
    if not (
        current.get("all_names_absent") is True
        and current.get("originals_unchanged_stopped") is True
        and current.get("batch_idle") is True
    ):
        raise ValueError("Scope/admission drift")
    if (
        current.get("source_head") != p["source_head"]
        or current.get("checks_passing") != 50
        or current.get("checks_total") != 50
    ):
        raise ValueError("All50 exact-head checks required")
    if any(
        current["headroom"].get(k, 0) < v
        for k, v in {"CPUS": 4, "DISKS_TOTAL_GB": 110, "INSTANCES": 4}.items()
    ):
        raise ValueError("Full quota required")
    if not Decimal(0) <= Decimal(current["hourly_quote_USD"]) <= Decimal(".10"):
        raise ValueError("Quote exceeds allowance")


def role_definitions(p):
    ids = identities(p)
    return {
        k: {
            "name": ids["roles"][k],
            "title": p["prefix"] + " " + k,
            "description": "Temporary isolated forward qualification only",
            "stage": "GA",
            "includedPermissions": list(v),
        }
        for k, v in PERMISSIONS.items()
    }


def begin(root, p, a, current):
    validate_approval(p, a)
    validate_admission(p, current)
    for n, digest in p["asset_sha256"].items():
        if hashlib.sha256((root / n).read_bytes()).hexdigest() != digest:
            raise ValueError("Frozen asset drift")
    with (root / "phase-intent.json").open("x") as f:
        json.dump(
            {
                "at": datetime.now(UTC).isoformat(),
                "plan_sha256": sha(p),
                "phase_consumed": True,
                "no_retry": True,
            },
            f,
        )


def allowed_binding(p, resource, role, member):
    ids = identities(p)
    watch = "serviceAccount:" + ids["sas"]["watch"]
    host = "serviceAccount:" + ids["sas"]["host"]
    table = {
        "project": [(ids["roles"]["OpsRead"], watch)],
        "repository": [("roles/artifactregistry.reader", host)]
        + (
            []
            if p["managed_run_agent_reader_preexisting"]
            else [
                (
                    "roles/artifactregistry.reader",
                    "serviceAccount:" + p["managed_run_agent"],
                )
            ]
        ),
        "bucket": [
            (r, watch)
            for r in ["roles/storage.objectCreator", "roles/storage.objectViewer"]
        ],
        "job": [(ids["roles"]["RunCancel"], watch)],
    }
    for r in ROLES:
        table["vm-" + r] = [(ids["roles"]["VmStop"], watch)]
        table["disk-" + r] = [(ids["roles"]["DiskRead"], watch)]
    if (role, member) not in table.get(resource, []):
        raise ValueError(
            "Only exact new principal/resource permission bindings allowed"
        )


def policy_change(p, old, resource, role, member, expiry, *, remove=False):
    allowed_binding(p, resource, role, member)
    if expiry != p["cleanup_before"]:
        raise ValueError("Only frozen absolute IAM expiry permitted")
    if not old.get("etag"):
        raise ValueError("Fresh policy etag required; never replace blind")
    cond = (
        None
        if resource == "repository"
        else {
            "title": p["prefix"] + "-expiry",
            "expression": "request.time < timestamp('" + expiry + "')",
        }
    )
    value = copy.deepcopy(old)
    # Artifact Registry rejected a conditional repository policy in the preceding
    # live phase. Only this exact new host member gets an unconditional reader
    # binding on that same repository; owner approval must name this exception.
    if cond is not None:
        value["version"] = 3
    elif any(b.get("condition") for b in old.get("bindings", [])):
        raise ValueError("Unexpected repository condition; do not rewrite it")
    binding = next(
        (
            x
            for x in value.get("bindings", [])
            if x["role"] == role and x.get("condition") == cond
        ),
        None,
    )
    if remove:
        if binding is not None:
            binding["members"] = [x for x in binding["members"] if x != member]
            value["bindings"] = [x for x in value["bindings"] if x.get("members")]
    elif binding is None:
        new_binding = {"role": role, "members": [member]}
        if cond is not None:
            new_binding["condition"] = cond
        value.setdefault("bindings", []).append(new_binding)
    elif member in binding["members"]:
        raise FileExistsError(
            "Binding already present; reconcile instead of applying again"
        )
    else:
        binding["members"].append(member)
    return value


def iam_endpoints(p, resource):
    """Render only exact new resources or the two reviewed existing containers."""
    ids = identities(p)
    if resource == "project":
        host = "cloudresourcemanager.googleapis.com"
        path = "v1/projects/" + PROJECT
    elif resource == "repository":
        host = "artifactregistry.googleapis.com"
        path = (
            "v1/projects/qtr-jarvis-stage/locations/"
            + REGION
            + "/repositories/research"
        )
    elif resource == "bucket":
        return {
            "host": "storage.googleapis.com",
            "read": "storage/v1/b/" + ids["bucket"] + "/iam",
            "write": "storage/v1/b/" + ids["bucket"] + "/iam",
            "read_method": "GET",
            "write_method": "PUT",
            "wrapper": False,
        }
    elif resource == "job":
        host, path = "run.googleapis.com", "v2/" + ids["job"]
    elif resource in [k + "-" + r for r in ROLES for k in ["vm", "disk"]]:
        kind, role = resource.split("-", 1)
        path = (
            "compute/v1/projects/"
            + PROJECT
            + "/zones/"
            + ZONE
            + "/"
            + ("instances" if kind == "vm" else "disks")
            + "/"
            + ids["vms"][role]
        )
        return {
            "host": "compute.googleapis.com",
            "read": path + "/getIamPolicy",
            "write": path + "/setIamPolicy",
            "read_method": "GET",
            "write_method": "POST",
            "wrapper": True,
        }
    else:
        raise ValueError("No IAM endpoint for an original or other resource")
    return {
        "host": host,
        "read": path + ":getIamPolicy",
        "write": path + ":setIamPolicy",
        "read_method": "POST" if resource == "project" else "GET",
        "write_method": "POST",
        "wrapper": True,
    }


def iam_change_request(root, p, a, old, resource, role, member, *, remove=False):
    intent = json.loads((root / "phase-intent.json").read_text())
    started = datetime.fromisoformat(intent["at"])
    validate_approval(p, a, started)
    if intent["plan_sha256"] != sha(p):
        raise ValueError("Parent phase changed")
    if not remove and (datetime.now(UTC) - started).total_seconds() > 1200:
        raise ValueError("No new IAM grants after creation window")
    if (
        remove
        and resource == "repository"
        and member == "serviceAccount:" + p["managed_run_agent"]
    ):
        stem = "add-" + resource + "-" + sha([role, member])[:16]
        before = json.loads((root / (stem + "-before-private.json")).read_text())
        after = json.loads((root / (stem + "-after-private.json")).read_text())
        if any(
            member in b.get("members", []) and b["role"] == role
            for b in before.get("bindings", [])
        ):
            raise ValueError("Preexisting managed reader cannot be removed")
        if not any(
            member in b.get("members", []) and b["role"] == role
            for b in after.get("bindings", [])
        ):
            raise ValueError(
                "Positive task-owned managed-reader grant receipt required"
            )
    value = policy_change(
        p, old, resource, role, member, p["cleanup_before"], remove=remove
    )
    endpoint = iam_endpoints(p, resource)
    label = (
        ("remove-" if remove else "add-") + resource + "-" + sha([role, member])[:16]
    )
    request = {
        "host": endpoint["host"],
        "path": endpoint["write"],
        "method": endpoint["write_method"],
        "data": {"policy": value} if endpoint["wrapper"] else value,
    }
    with (root / (label + "-intent.json")).open("x") as f:
        json.dump(
            {
                "parent_plan_sha256": sha(p),
                "request_sha256": sha(request),
                "old_etag": old["etag"],
                "remove": remove,
                "no_retry": True,
            },
            f,
        )
    return request


def validate_owned(p, kind, value, ledger, *, deleting=False):
    ids = identities(p)
    allowed = {
        "vm": set(ids["vms"].values()),
        "disk": set(ids["vms"].values()),
        "sa": set(ids["sas"].values()),
        "role": set(ids["roles"].values()),
        "job": {ids["job"]},
        "bucket": {ids["bucket"]},
    }
    name = value.get("name") if kind != "sa" else value.get("email")
    identity = str(
        value.get("id")
        or value.get("uid")
        or value.get("uniqueId")
        or value.get("projectNumber")
        or ""
    )
    if kind == "role":
        # IAM custom roles have no numeric UID. Bind their unique reviewed name,
        # exact definition and retained creation etag; deletion also sends etag.
        expected = next(
            (v for v in role_definitions(p).values() if v["name"] == name), None
        )
        if expected is None or any(
            sorted(value.get(k, [])) != sorted(v)
            if k == "includedPermissions"
            else value.get(k) != v
            for k, v in expected.items()
        ):
            raise ValueError("New custom-role definition drift")
        identity = value.get("etag", "")
    if (
        name not in allowed.get(kind, set())
        or not identity
        or ledger.get(kind + "/" + name) != identity
    ):
        raise ValueError("Exact newly owned identity required")
    if identity in set(p["protected_numeric_ids"]):
        raise ValueError("Original identity cannot be a task resource")
    if kind == "disk" and deleting and value.get("users"):
        raise ValueError("Attached disk cannot be deleted")
    if kind == "vm" and (
        value.get("deletionProtection") is not False
        or any(
            n.get("accessConfigs") or n.get("ipv6AccessConfigs")
            for n in value.get("networkInterfaces", [])
        )
        or len(value.get("disks", [])) != 1
        or value["disks"][0].get("boot") is not True
        or not value["disks"][0].get("source", "").endswith("/disks/" + name)
    ):
        raise ValueError("Only the new private single-boot VM may be changed")
    if kind == "vm":
        slot = next(r for r, n in ids["vms"].items() if n == name)
        expected_sa = ids["sas"]["watch" if slot == "watch" else "host"]
        if (
            not value.get("machineType", "").endswith("/machineTypes/n1-standard-1")
            or len(value["networkInterfaces"]) != 1
            or value["networkInterfaces"][0].get("network") != p["network"]
            or value["networkInterfaces"][0].get("subnetwork") != p["subnetwork"]
            or value.get("serviceAccounts")
            != [
                {
                    "email": expected_sa,
                    "scopes": ["https://www.googleapis.com/auth/cloud-platform"],
                }
            ]
            or sorted(value.get("tags", {}).get("items", []))
            != sorted(p["iap_tags"]["items"])
        ):
            raise ValueError("New VM machine/network/service-account binding drift")
    if kind == "disk":
        role = next(r for r, n in ids["vms"].items() if n == name)
        if (
            int(value.get("sizeGb", 0)) != p["boot_GiB"][role]
            or not value.get("type", "").endswith("/diskTypes/pd-standard")
            or value.get("sourceDisk")
            or value.get("sourceDiskId")
            or value.get("sourceImageId") != p["helper_image"]["id"]
        ):
            raise ValueError("Only new clean bounded boot disks may be changed")
    return True


def create_requests(p, started):
    validate_plan(p)
    ids = identities(p)
    end = started + timedelta(seconds=3600)
    cleanup = started + timedelta(seconds=5400)
    if cleanup > datetime.fromisoformat(p["cleanup_before"].replace("Z", "+00:00")):
        raise ValueError("Full90-minute phase/cleanup window required")
    result = {}
    for r, email in ids["sas"].items():
        result["create-sa-" + r] = {
            "host": "iam.googleapis.com",
            "path": "v1/projects/" + PROJECT + "/serviceAccounts",
            "method": "POST",
            "data": {
                "accountId": email.split("@")[0],
                "serviceAccount": {"displayName": p["prefix"] + " " + r},
            },
        }
    for r, definition in role_definitions(p).items():
        result["create-role-" + r] = {
            "host": "iam.googleapis.com",
            "path": "v1/projects/" + PROJECT + "/roles",
            "method": "POST",
            "data": {
                "roleId": definition["name"].rsplit("/", 1)[1],
                "role": {k: v for k, v in definition.items() if k != "name"},
            },
        }
    result["create-bucket"] = {
        "host": "storage.googleapis.com",
        "path": "storage/v1/b",
        "method": "POST",
        "query": {"project": PROJECT},
        "data": {
            "name": ids["bucket"],
            "location": REGION,
            "iamConfiguration": {
                "uniformBucketLevelAccess": {"enabled": True},
                "publicAccessPrevention": "enforced",
            },
            "softDeletePolicy": {"retentionDurationSeconds": "0"},
            "versioning": {"enabled": False},
        },
    }
    for r, name in ids["vms"].items():
        result["create-vm-" + r] = {
            "host": "compute.googleapis.com",
            "path": "compute/v1/projects/" + PROJECT + "/zones/" + ZONE + "/instances",
            "method": "POST",
            "data": {
                "name": name,
                "machineType": "zones/" + ZONE + "/machineTypes/n1-standard-1",
                "deletionProtection": False,
                "labels": {"jarvis-forward": p["prefix"].rsplit("-", 1)[1]},
                "networkInterfaces": [
                    {"network": p["network"], "subnetwork": p["subnetwork"]}
                ],
                "tags": p["iap_tags"],
                "disks": [
                    {
                        "boot": True,
                        "autoDelete": True,
                        "initializeParams": {
                            "diskName": name,
                            "diskSizeGb": p["boot_GiB"][r],
                            "diskType": "zones/" + ZONE + "/diskTypes/pd-standard",
                            "sourceImage": p["helper_image"]["selfLink"],
                        },
                    }
                ],
                "serviceAccounts": [
                    {
                        "email": ids["sas"]["watch" if r == "watch" else "host"],
                        "scopes": ["https://www.googleapis.com/auth/cloud-platform"],
                    }
                ],
                "scheduling": {
                    "automaticRestart": False,
                    "instanceTerminationAction": "DELETE" if r == "watch" else "STOP",
                    "terminationTime": (cleanup if r == "watch" else end).isoformat(),
                },
                "metadata": {
                    "items": [
                        {"key": "enable-oslogin", "value": "TRUE"},
                        {"key": "enable-guest-attributes", "value": "TRUE"},
                        {"key": "block-project-ssh-keys", "value": "TRUE"},
                        {"key": "jarvis-authdiag-username", "value": p["username"]},
                        {"key": "jarvis-authdiag-publickey", "value": p["public_key"]},
                        {"key": "startup-script", "value": p["startup_scripts"][r]},
                    ]
                },
            },
        }
    script = p["job_script"]
    result["create-job"] = {
        "host": "run.googleapis.com",
        "path": "v2/projects/" + PROJECT + "/locations/" + REGION + "/jobs",
        "method": "POST",
        "query": {"jobId": p["prefix"]},
        "data": {
            # CreateJob assigns Job.name from parent+jobId; request body must omit it.
            "labels": {"jarvis-forward": p["prefix"].rsplit("-", 1)[1]},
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
                            "command": ["python", "-u", "-c", script],
                            "resources": {"limits": {"cpu": "1", "memory": "512Mi"}},
                        }
                    ],
                },
            },
        },
    }
    return result


def validate_exact_schema(p, proof, request):
    if not (
        proof.get("accepted") is True
        and proof.get("validateOnly") is True
        and proof.get("job_absent") is True
        and proof.get("resource_creation_requested") is False
        and proof.get("source_head") == p["source_head"]
        and proof.get("request_sha256") == sha(request)
        and (
            proof.get("operation_ephemeral") is True
            or proof.get("operation_terminal") is True
        )
    ):
        raise ValueError(
            "Exact non-persisting server schema admission required after account creation"
        )
    age = (
        datetime.now(UTC) - datetime.fromisoformat(proof["observed_at"])
    ).total_seconds()
    if not 0 <= age <= 120:
        raise ValueError("Fresh exact server schema admission required")


def authorize_creation(root, p, a, step, current):
    intent = json.loads((root / "phase-intent.json").read_text())
    started = datetime.fromisoformat(intent["at"])
    validate_approval(p, a, started)
    if (
        intent["plan_sha256"] != sha(p)
        or (datetime.now(UTC) - started).total_seconds() > 1200
    ):
        raise ValueError("Creation lease expired or changed")
    if (
        step.startswith("create-vm-")
        and (datetime.now(UTC) - started).total_seconds() + 120 > 1200
    ):
        raise TimeoutError(
            "Full120-second VM-create reply window required before dispatch"
        )
    if (
        current.get("originals_unchanged_stopped") is not True
        or current.get("batch_idle") is not True
    ):
        raise ValueError("Original containment drift")
    if (
        datetime.now(UTC) - datetime.fromisoformat(current["observed_at"])
    ).total_seconds() > 60:
        raise ValueError("Fresh source read required")
    for n, digest in p["asset_sha256"].items():
        if hashlib.sha256((root / n).read_bytes()).hexdigest() != digest:
            raise ValueError("Frozen asset drift")
    requests = create_requests(p, started)
    if step not in requests:
        raise ValueError("Only frozen isolated creates allowed")
    if step == "create-job":
        validate_exact_schema(
            p,
            json.loads((root / "schema-preflight-result.json").read_text()),
            requests[step],
        )
    with (root / (step + "-intent.json")).open("x") as f:
        json.dump(
            {
                "plan_sha256": sha(p),
                "step": step,
                "request_sha256": sha(requests[step]),
                "repeat_allowed": False,
            },
            f,
        )
    return requests[step]


def derive_scope(p, ledger, values, started):
    """Closed derivation after provisioned identities are positively read back."""
    ids = identities(p)
    for r in SLOTS:
        validate_owned(p, "vm", values["vms"][r], ledger)
    for r in ROLES:
        validate_owned(p, "disk", values["disks"][r], ledger)
    validate_owned(p, "job", values["job"], ledger)
    core_end = started + timedelta(seconds=3600)
    cleanup = started + timedelta(seconds=5400)
    scope = {
        "kind": "qualification",
        "prefix": p["prefix"],
        "image": p["image"],
        "forbidden_digests": p["forbidden_digests"],
        "vms": {r: values["vms"][r] for r in ROLES},
        "boot_disks": {r: values["disks"][r] for r in ROLES},
        "job": values["job"],
        "supervisor_id": values["vms"]["watch"]["id"],
        "controller_id": p["controller_id"],
        "not_before": started.isoformat(),
        "expires": core_end.isoformat(),
        "cleanup_expires": cleanup.isoformat(),
        "state_bucket": ids["bucket"],
        "host_agent_sha256": p["host_agent_sha256"],
        "qualification_fault": "worker-loss-after-submit",
        "operator_auth": p["operator_auth"],
        "native_masters": {
            r: {
                "socket": p["socket_paths"][r],
                "instance_id": values["vms"][r]["id"],
                "authenticated_once": False,
            }
            for r in ROLES
        },
        "offline_inhibition": {},
        "hosts": {},
    }
    for r in ROLES:
        proof = values["bootstrap"][r]
        if not (
            proof["instance_id"] == values["vms"][r]["id"]
            and proof["role"] == r
            and proof["all10masked"] is True
            and proof["source_sha256"] == p["guest_bootstrap_sha256"]
            and proof.get("image") == p["image"]
            and proof.get("runtime_containers_started") == 0
            and re.fullmatch(r"[0-9a-f]{32}", proof.get("inhibition_token", ""))
        ):
            raise ValueError("Actual bootstrap proof missing or foreign")
        scope["offline_inhibition"][r] = {
            "instance_id": values["vms"][r]["id"],
            "boot_disk_id": values["disks"][r]["id"],
            "all10masked": True,
            "receipt_sha256": sha(proof),
        }
        scope["hosts"][r] = {
            "inhibition_token": proof["inhibition_token"],
            "inhibition_journal_sha256": proof["inhibition_journal_sha256"],
        }
    return scope
