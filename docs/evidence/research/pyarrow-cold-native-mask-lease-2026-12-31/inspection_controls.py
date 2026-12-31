"""Plan/authorize a manual inert-clone inventory/rehearsal; never executes a cloud command."""

import hashlib
import json
import re
from datetime import UTC, datetime
from decimal import Decimal

PROJECT = "qtr-jarvis-prod"
ZONE = "us-central1-a"
ROLES = ("control", "feed", "notebook")
GCLOUD = "/Users/josh/.local/share/jarvis-bootstrap/tools/google-cloud-sdk/bin/gcloud"
ASSETS = frozenset(
    {
        "inspection_controls.py",
        "guest_payload.zip",
        "guest_bootstrap.py",
        "runtime_reads.py",
        "cleanup_observer.py",
        "bounded_master.py",
        "native_capture.py",
        "gce_guest_attributes.py",
        "native_entry.py",
        "auth_observer.py",
        "root_probe.py",
        "client_key.pub",
        "preflight.py",
        "manual_ops.py",
    }
)


def canonical_sha(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def validate_sources(plan, current):
    for role in ROLES:
        expected_vm = plan["source_vms"][role]
        vm = current["production_vms"][role]
        disk = current["boot_disks"][role]
        expected_disk = plan["source_boot_disks"][role]
        if not (
            vm["id"] == expected_vm["id"]
            and vm["name"] == f"research-prod-{role}"
            and vm["status"] == "TERMINATED"
            and vm["deletionProtection"] is True
            and not any(n.get("accessConfigs") for n in vm["networkInterfaces"])
            and disk["id"] == expected_disk["id"]
            and disk["name"] == expected_disk["name"]
            and str(disk["sizeGb"]) == str(expected_disk["sizeGb"])
            and disk["type"] == expected_disk["type"]
            and disk["status"] == "READY"
            and len(disk.get("users", [])) == 1
            and disk["users"][0].endswith("/" + vm["name"])
            and not disk.get("diskEncryptionKey")
        ):
            raise ValueError("Original production identity/state/disk scope drift")
        boots = [d for d in vm["disks"] if d.get("boot")]
        if len(boots) != 1 or not boots[0]["source"].endswith(
            f"/projects/{PROJECT}/zones/{ZONE}/disks/" + disk["name"]
        ):
            raise ValueError("Original boot attachment drift")
    if current.get("project_boot_script_keys"):
        raise ValueError("Project boot-script metadata needs separate review")
    for role in ROLES:
        for field in ["disks", "networkInterfaces", "tags"]:
            if current["production_vms"][role].get(field) != plan["source_vms"][
                role
            ].get(field):
                raise ValueError("Original attachments/network/tags changed")
        if current["production_vms"][role].get("metadata", {}).get(
            "fingerprint"
        ) != plan["source_vms"][role].get("metadata", {}).get("fingerprint"):
            raise ValueError("Original metadata changed")
    job = current["batch_job"]
    executions = current["batch_executions"]
    if not (
        job["uid"] == plan["expected_idle_batch_uid"]
        and [v["image"] for v in job["template"]["template"]["containers"]]
        == [plan["expected_idle_batch_image"]]
        and not executions.get("nextPageToken")
        and all(
            e.get("completionTime") and e.get("runningCount", 0) == 0
            for e in executions.get("executions", [])
        )
    ):
        raise ValueError("Same idle batch with zero active executions required")
    image = current["proposed_clean_helper_image"]
    if (
        image.get("status") != "READY"
        or image.get("architecture") != "X86_64"
        or image.get("deprecated", {}).get("state")
        in {"DEPRECATED", "OBSOLETE", "DELETED"}
    ):
        raise ValueError("Clean helper image is not ready/current x86")
    if (
        image["id"] != plan["helper_image"]["id"]
        or image["selfLink"] != plan["helper_image"]["selfLink"]
    ):
        raise ValueError("Clean helper image identity drift")


def new_name(plan, role):
    if not re.fullmatch(r"jarvis-coldnative-20261231-[0-9a-f]{8}", plan["prefix"]):
        raise ValueError("Reviewed unique inspection prefix required")
    if role not in (*ROLES, "helper"):
        raise ValueError("Unknown inspection resource")
    name = plan["prefix"] + "-" + role
    if len(name) > 63:
        raise ValueError("Inspection resource name too long")
    return name


def creation_commands(plan):
    commands = {}
    for role in ROLES:
        disk = plan["source_boot_disks"][role]
        if (
            disk["type"].split("/")[-1] != "pd-standard"
            or int(disk["sizeGb"]) != {"control": 30, "feed": 30, "notebook": 200}[role]
        ):
            raise ValueError("Reviewed boot clone type/size changed")
        commands["clone-" + role] = [
            GCLOUD,
            "compute",
            "disks",
            "create",
            new_name(plan, role),
            "--source-disk=" + disk["name"],
            "--source-disk-zone=" + ZONE,
            "--zone=" + ZONE,
            "--project=" + PROJECT,
            "--size=" + str(disk["sizeGb"]) + "GB",
            "--type=pd-standard",
            "--labels=jarvis-inspection=" + plan["prefix"],
            "--format=json",
            "--quiet",
        ]
    commands["create-helper"] = [
        GCLOUD,
        "compute",
        "instances",
        "create",
        new_name(plan, "helper"),
        "--project=" + PROJECT,
        "--zone=" + ZONE,
        "--machine-type=n1-standard-1",
        "--image=" + plan["helper_image"]["selfLink"],
        "--boot-disk-size=20GB",
        "--boot-disk-type=pd-standard",
        "--network-interface=network="
        + plan["network"]
        + ",subnet="
        + plan["subnetwork"]
        + ",no-address",
        "--no-service-account",
        "--no-scopes",
        "--no-restart-on-failure",
        "--max-run-duration=1500s",
        "--instance-termination-action=DELETE",
        "--metadata=enable-oslogin=TRUE,block-project-ssh-keys=TRUE,enable-guest-attributes=TRUE,serial-port-enable=FALSE,jarvis-authdiag-username="
        + plan["username"],
        "--metadata-from-file=startup-script="
        + plan["private_root"]
        + "/auth_observer.py,jarvis-authdiag-publickey="
        + plan["private_root"]
        + "/client_key.pub",
        "--tags=research",
        "--labels=jarvis-inspection=" + plan["prefix"],
        "--format=json",
        "--quiet",
    ]
    return commands


def attachment_commands(plan):
    return {
        "attach-" + role: [
            GCLOUD,
            "compute",
            "instances",
            "attach-disk",
            new_name(plan, "helper"),
            "--disk=" + new_name(plan, role),
            "--device-name=cold-" + role,
            "--mode=rw",
            "--project=" + PROJECT,
            "--zone=" + ZONE,
            "--quiet",
        ]
        for role in ROLES
    }


def validate_clean_boot_proof(plan, proof):
    if not (
        proof.get("name") == new_name(plan, "helper")
        and proof.get("id") not in {x["id"] for x in plan["source_vms"].values()}
        and re.fullmatch(r"[0-9]+", str(proof.get("id", "")))
        and proof.get("image_id") == plan["helper_image"]["id"]
        and proof.get("root_filesystem_from_helper_boot") is True
        and proof.get("clone_disks_attached_at_boot") == 0
        and proof.get("boot_disk_id")
        not in {x["id"] for x in plan["source_boot_disks"].values()}
        and re.fullmatch(r"[0-9]+", str(proof.get("boot_disk_id", "")))
    ):
        raise ValueError(
            "Stock-only initial boot proof is required before any clone attachment"
        )


def validate_clone(plan, role, value):
    source = plan["source_boot_disks"][role]
    if not (
        value["name"] == new_name(plan, role)
        and value.get("sourceDiskId") == source["id"]
        and value.get("sourceDisk", "").endswith(
            f"/projects/{PROJECT}/zones/{ZONE}/disks/" + source["name"]
        )
        and value["id"] not in {x["id"] for x in plan["source_boot_disks"].values()}
        and value["status"] == "READY"
        and str(value["sizeGb"]) == str(source["sizeGb"])
        and value["type"] == source["type"]
        and value.get("labels", {}).get("jarvis-inspection") == plan["prefix"]
    ):
        raise ValueError("Clone is not the exact reviewed independent source copy")


def validate_helper(plan, value, clones):
    if not (
        value["name"] == new_name(plan, "helper")
        and value["id"] not in {x["id"] for x in plan["source_vms"].values()}
        and value["machineType"].endswith("/n1-standard-1")
        and not value.get("serviceAccounts")
        and len(value["networkInterfaces"]) == 1
        and value["networkInterfaces"][0]["network"] == plan["network"]
        and value["networkInterfaces"][0]["subnetwork"] == plan["subnetwork"]
        and not any(
            n.get("accessConfigs") or n.get("ipv6AccessConfigs")
            for n in value["networkInterfaces"]
        )
        and value["scheduling"]["instanceTerminationAction"] == "DELETE"
        and int(value["scheduling"]["maxRunDuration"]["seconds"]) == 1500
        and value["scheduling"].get("automaticRestart") is False
    ):
        raise ValueError("Helper identity/network/lifetime differs from review")
    disks = value["disks"]
    if len(disks) != 4 or len([x for x in disks if x.get("boot")]) != 1:
        raise ValueError("Helper must have only its boot disk and three clones")
    boot = next(x for x in disks if x.get("boot"))
    if not (
        int(boot.get("diskSizeGb", 0)) == 20
        and boot.get("autoDelete") is True
        and boot["source"].endswith("/" + new_name(plan, "helper"))
    ):
        raise ValueError("Only a disposable20GiB clean helper boot disk is allowed")
    for role in ROLES:
        validate_clone(plan, role, clones[role])
        found = [x for x in disks if x.get("deviceName") == "cold-" + role]
        if not (
            len(found) == 1
            and found[0]["source"].endswith("/" + clones[role]["name"])
            and found[0]["mode"] == "READ_WRITE"
            and found[0].get("autoDelete") is False
            and not found[0].get("boot")
        ):
            raise ValueError(
                "Only reviewed writable inert clones with explicit manual deletion are allowed"
            )


def verify_approval(root, plan, approval):
    if not (
        approval.get("owner") == "joshuamyers22"
        and approval.get("inspection_only_authorized") is True
        and approval.get("manual_inspection_delegation_authorized") is True
        and approval.get("shortened_notice_authorized") is True
        and approval.get("inert_clone_rw_rehearsal_authorized") is True
        and approval.get("original_production_boot_or_disk_write_authorized") is False
        and approval.get("deployment_authorized") is False
        and approval.get("plan_sha256") == canonical_sha(plan)
        and re.fullmatch(
            r"https://github\.com/qtrpartners/jarvis/blob/[0-9a-f]{40}/docs/[A-Za-z0-9_./-]+\.md",
            approval.get("review", ""),
        )
        and approval.get("helper_logging_startup_authorized") is True
        and approval.get("one_task_key_registration_authorized") is True
        and Decimal(approval.get("inspection_cap_usd", "Infinity")) == Decimal("0.50")
        and Decimal(approval.get("cumulative_maintenance_cap_usd", "Infinity"))
        == Decimal("8.50")
        and approval.get("starts_allowed") == 1
        and approval.get("starts_used") == 0
        and approval.get("start_before") == plan["start_before"]
        and approval.get("start_not_before") == plan["start_not_before"]
        and datetime.now(UTC)
        >= datetime.fromisoformat(plan["start_not_before"].replace("Z", "+00:00"))
        and datetime.now(UTC)
        < datetime.fromisoformat(approval["start_before"].replace("Z", "+00:00"))
    ):
        raise ValueError("Exact fresh owner inspection/budget approval required")
    verify_code(root, plan)


def validate_admission(plan, current):
    validate_fresh_snapshot(current)
    validate_sources(plan, current)
    if current.get("new_resource_names_absent") is not True:
        raise ValueError("All five proposed objects must be freshly verified absent")
    if not (
        current.get("source_head") == plan["source_commit"]
        and current.get("exact_head_checks_passing") == 50
        and current.get("exact_head_checks_total") == 50
        and current.get("exact_head_failures") == 0
    ):
        raise ValueError("All50 CI checks on the exact frozen source head required")
    price = Decimal(current.get("hourly_N1_quote_USD", "Infinity"))
    if not price.is_finite() or not Decimal(0) <= price <= Decimal(".10"):
        raise ValueError("Fresh quote exceeds reserved compute allowance")
    for metric, needed in [("CPUS", 1), ("DISKS_TOTAL_GB", 280), ("INSTANCES", 1)]:
        if current.get("quota_headroom", {}).get(metric, -1) < needed:
            raise ValueError("Full phase regional quota headroom required")


def authorize_key_registration(root, plan, approval, current):
    verify_approval(root, plan, approval)
    validate_admission(plan, current)
    if (root / "execution-intent.json").exists():
        raise ValueError("Key must be registered before the resource phase")
    with (root / "key-registration-intent.json").open("x") as out:
        json.dump(
            {
                "at": datetime.now(UTC).isoformat(),
                "plan_sha256": canonical_sha(plan),
                "one_registration_only": True,
            },
            out,
        )
    return [
        GCLOUD,
        "compute",
        "os-login",
        "ssh-keys",
        "add",
        "--key-file=" + str(root / "client_key.pub"),
        "--ttl=1h",
        "--project=" + PROJECT,
        "--quiet",
    ]


def verify_registration(root, plan):
    intent = json.loads((root / "key-registration-intent.json").read_text())
    registered = json.loads((root / "key-registration-verified.json").read_text())
    if not (
        intent["plan_sha256"] == canonical_sha(plan)
        and registered["public_sha256"] == plan["code_sha256"]["client_key.pub"]
        and 1800
        < registered["expires_at_epoch"] - datetime.now(UTC).timestamp()
        <= 3700
    ):
        raise ValueError("One pre-registered bounded task key required")


def authorize_begin(root, plan, approval, current):
    verify_approval(root, plan, approval)
    validate_admission(plan, current)
    verify_registration(root, plan)
    # Only authorization/intent is written. The operator runs the frozen manual
    # commands once after recording each step; this module has no cloud executor.
    with (root / "execution-intent.json").open("x") as output:
        json.dump(
            {
                "requested_at": datetime.now(UTC).isoformat(),
                "plan_sha256": canonical_sha(plan),
                "start_before": plan["start_before"],
                "starts_consumed": 1,
                "automatic_retry": False,
            },
            output,
            indent=2,
        )
    return creation_commands(plan) | attachment_commands(plan)


def authorize_step(root, plan, step, current):
    intent = json.loads((root / "execution-intent.json").read_text())
    if intent["plan_sha256"] != canonical_sha(plan):
        raise ValueError("Plan changed after owner approval")
    verify_code(root, plan)
    if datetime.now(UTC) >= datetime.fromisoformat(
        plan["creation_deadline"].replace("Z", "+00:00")
    ):
        raise ValueError("Creation deadline expired")
    validate_fresh_snapshot(current)
    validate_sources(plan, current)
    commands = creation_commands(plan) | attachment_commands(plan)
    if step not in commands:
        raise ValueError(
            "Only reviewed creation and clone-attachment steps are allowed"
        )
    begun = datetime.fromisoformat(intent["requested_at"].replace("Z", "+00:00"))
    if (
        step in creation_commands(plan)
        and (datetime.now(UTC) - begun).total_seconds() >= 900
    ):
        raise ValueError("15-minute new-resource creation limit exhausted")
    if step == "create-helper":
        verify_registration(root, plan)
    if step.startswith(("clone-", "attach-")):
        proof = json.loads((root / "helper-clean-boot-verified.json").read_text())
        validate_clean_boot_proof(plan, proof)
        validate_master_proof(root, plan, proof["id"])
    if step.startswith("attach-"):
        role = step.removeprefix("attach-")
        clone = json.loads((root / ("clone-" + role + "-metadata.json")).read_text())
        validate_clone(plan, role, clone)
        if clone.get("users"):
            raise ValueError("Only an unattached verified clone can be attached")
    with (root / (step + "-intent.json")).open("x") as output:
        json.dump(
            {
                "at": datetime.now(UTC).isoformat(),
                "step": step,
                "command": commands[step],
                "repeat_forbidden": True,
            },
            output,
            indent=2,
        )
    return commands[step]


def cleanup_command(plan, kind, value, ledger):
    if kind not in ("instances", "disks"):
        raise ValueError("Inspection cleanup is compute-only")
    expected_names = {new_name(plan, r) for r in (*ROLES, "helper")}
    if value["name"] not in expected_names or ledger.get(
        kind + "/" + value["name"]
    ) != str(value["id"]):
        raise ValueError("Exact task identity proof required; no source cleanup")
    originals = {str(x["id"]) for x in plan["source_vms"].values()} | {
        str(x["id"]) for x in plan["source_boot_disks"].values()
    }
    if str(value["id"]) in originals:
        raise ValueError("Original production identities cannot be deleted")
    if kind == "instances":
        if value["name"] != new_name(plan, "helper") or "disks" not in value:
            raise ValueError("Only the inspected helper VM can be deleted")
        for disk in value["disks"]:
            if not any(
                disk["source"].endswith(
                    f"/projects/{PROJECT}/zones/{ZONE}/disks/" + name
                )
                for name in expected_names
            ):
                raise ValueError(
                    "Unknown or original attachment blocks helper deletion"
                )
    if kind == "disks" and value.get("users"):
        raise ValueError("Do not delete an attached disk")
    return [
        GCLOUD,
        "compute",
        kind,
        "delete",
        value["name"],
        "--project=" + PROJECT,
        "--zone=" + ZONE,
        "--quiet",
    ]


def verify_code(root, plan):
    expected = plan.get("code_sha256", {})
    if set(expected) != ASSETS:
        raise ValueError("All frozen guard/payload/bootstrap hashes are required")
    for name, checksum in expected.items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != checksum:
            raise ValueError("Local inspected code changed after review")


def validate_fresh_snapshot(current):
    stamp = datetime.fromisoformat(current["observed_at"].replace("Z", "+00:00"))
    age = (datetime.now(UTC) - stamp).total_seconds()
    if age < 0 or age > 60:
        raise ValueError("Fresh source metadata readback required within60seconds")


def authorize_guest_action(
    root, plan, action, role, current, helper, clones, *, timeout=180
):
    if action not in {"inventory", "rehearse", "fault-model"} or role not in ROLES:
        raise ValueError("Only the frozen guest actions and roles are allowed")
    verify_code(root, plan)
    validate_fresh_snapshot(current)
    validate_sources(plan, current)
    validate_helper(plan, helper, clones)
    if helper.get("status") != "RUNNING":
        raise ValueError("Guest actions require the exact helper RUNNING")
    ledger = json.loads((root / "resource-ledger.json").read_text())
    if ledger.get("instances/" + helper["name"]) != str(helper["id"]):
        raise ValueError("Exact newly created helper identity required")
    for clone in clones.values():
        if ledger.get("disks/" + clone["name"]) != str(clone["id"]):
            raise ValueError("Exact newly created clone identity required")
    proof = json.loads((root / "helper-clean-boot-verified.json").read_text())
    validate_clean_boot_proof(plan, proof)
    if proof["id"] != helper["id"]:
        raise ValueError("Clean boot proof is for a different helper")
    validate_master_proof(root, plan, helper["id"])
    receipt = json.loads((root / "create-helper-command-result.json").read_text())
    started = datetime.fromisoformat(receipt["started"].replace("Z", "+00:00"))
    if not isinstance(timeout, int) or not 1 <= timeout <= 180:
        raise ValueError("Bounded guest timeout required")
    elapsed = (datetime.now(UTC) - started).total_seconds()
    if elapsed < 0 or elapsed + timeout > 1380:
        raise ValueError("Guest window exhausted; preserve stop/readback reserve")
    # Before writing any copy, reserve every remaining full180-second action
    # plus120seconds for stop/readback. Earlier required failures stop the
    # operator; intent presence never substitutes for a successful result.
    if action == "rehearse":
        remaining = len(ROLES) - ROLES.index(role) + 1  # includes model
        if elapsed + remaining * 180 + 120 > 1500:
            raise ValueError("Full remaining rehearsal windows and stop reserve required")
    binding = None
    if action == "rehearse":
        for checked_role in ROLES:
            value = json.loads(
                (root / ("inventory-" + checked_role + "-private.json")).read_text()
            )
            review = json.loads(
                (root / ("reviewed-" + checked_role + "-inventory.json")).read_text()
            )
            expected = canonical_sha(
                {"inventory": value["inventory"], "preimages": value["preimages"]}
            )
            # Guest's JSON uses standard sort_keys separators, retain that exact
            # checksum too; neither missing classification nor hash is inferred.
            wire = hashlib.sha256(
                json.dumps(
                    {"inventory": value["inventory"], "preimages": value["preimages"]},
                    sort_keys=True,
                ).encode()
            ).hexdigest()
            if not (
                value["review_binding_sha256"] == wire
                and review.get("review_binding_sha256") == wire
                and review.get("canonical_inventory_sha256") == expected
                and review.get("all_previously_omitted_units_accounted") is True
                and review.get("persistent_mount_mappings_reviewed") is True
                and review.get("known_mask_set_sufficient_for_copy_rehearsal") is True
                and review.get("original_writes_or_boots_authorized") is False
            ):
                raise ValueError(
                    "All three exact inventory/classification reviews required"
                )
            if checked_role == role:
                binding = wire
    with (root / ("guest-" + action + "-" + role + "-intent.json")).open("x") as output:
        json.dump(
            {
                "at": datetime.now(UTC).isoformat(),
                "action": action,
                "role": role,
                "reviewed_inventory_sha256": binding,
                "repeat_forbidden": True,
            },
            output,
        )
    return binding


def validate_master_proof(root, plan, helper_id):
    master = json.loads((root / "authenticated-master-proof.json").read_text())
    if not (
        master.get("helper_id") == helper_id
        and master.get("destination") == "compute." + helper_id
        and master.get("authenticated_once") is True
        and master.get("native_clients_only_after_open") is True
        and master.get("fallback_authentication_disabled") is True
        and master.get("entry_method") == "explicit-key-native-IAP"
        and master.get("root_access_verified") is True
        and master.get("entry_client_sha256") == plan["code_sha256"]["native_entry.py"]
        and master.get("root_probe_sha256") == plan["code_sha256"]["root_probe.py"]
        and master.get("client_sha256") == plan["code_sha256"]["bounded_master.py"]
    ):
        raise ValueError("Exact one-authentication native master proof required")
