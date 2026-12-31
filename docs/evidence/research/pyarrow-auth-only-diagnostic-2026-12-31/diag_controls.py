"""Plan-only guards for one authentication diagnostic; never runs a cloud command."""

import hashlib
import json
import os
import re
import shlex
import stat
from datetime import UTC, datetime
from decimal import Decimal

GCLOUD = "/Users/josh/.local/share/jarvis-bootstrap/tools/google-cloud-sdk/bin/gcloud"
PROJECT = "qtr-jarvis-prod"
ZONE = "us-central1-a"


def sha(v):
    return hashlib.sha256(v).hexdigest()


def canonical(v):
    return sha(json.dumps(v, sort_keys=True, separators=(",", ":")).encode())


def name(p):
    if not re.fullmatch(r"jarvis-authdiag-20261231-[0-9a-f]{8}", p["prefix"]):
        raise ValueError("Exact diagnostic prefix required")
    return p["prefix"] + "-helper"


def verify_code(root, p):
    if set(p["code_sha256"]) != {
        "diag_controls.py",
        "auth_observer.py",
        "client_key.pub",
    }:
        raise ValueError("All three frozen assets required")
    for f, s in p["code_sha256"].items():
        if sha((root / f).read_bytes()) != s:
            raise ValueError("Frozen diagnostic asset changed")
    key = root / "client_key"
    info = key.lstat()
    if (
        key.is_symlink()
        or not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.geteuid()
        or stat.S_IMODE(info.st_mode) != 0o600
    ):
        raise ValueError("Owned private key required")


def approval(root, p, a):
    verify_code(root, p)
    if not (
        a.get("owner") == "joshuamyers22"
        and a.get("auth_diagnostic_authorized") is True
        and a.get("one_key_registration_authorized") is True
        and a.get("new_helper_logging_startup_authorized") is True
        and a.get("shortened_notice_authorized") is True
        and a.get("manual_operator_delegation_authorized") is True
        and a.get("original_change_authorized") is False
        and a.get("production_copies_authorized") is False
        and a.get("merge_or_production_deploy_authorized") is False
        and a.get("plan_sha256") == canonical(p)
        and a.get("phase_cap_usd") == "0.05"
        and a.get("cumulative_cap_usd") == "7.00"
        and a.get("starts_allowed") == 1
        and a.get("starts_used") == 0
        and a.get("start_before") == p["start_before"]
        and a.get("start_not_before") == p["start_not_before"]
        and re.fullmatch(
            r"https://github\.com/qtrpartners/jarvis/blob/[0-9a-f]{40}/docs/[A-Za-z0-9_./-]+\.md",
            a.get("review", ""),
        )
    ):
        raise ValueError("Exact fresh one-diagnostic approval required")


def register(root, p, a):
    approval(root, p, a)
    if datetime.now(UTC) >= datetime.fromisoformat(p["start_before"]):
        raise ValueError("Diagnostic expired")
    with (root / "key-registration-intent.json").open("x") as out:
        json.dump(
            {
                "at": datetime.now(UTC).isoformat(),
                "one_registration_only": True,
                "plan_sha256": canonical(p),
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


def begin(root, p, a, current):
    approval(root, p, a)
    now = datetime.now(UTC)
    if (
        not datetime.fromisoformat(p["start_not_before"])
        <= now
        < datetime.fromisoformat(p["start_before"])
    ):
        raise ValueError("Outside frozen creation window")
    stamp = datetime.fromisoformat(current["at"])
    if (
        not 0 <= (now - stamp).total_seconds() < 60
        or not current.get("originals_stopped_and_unchanged")
        or not current.get("new_names_absent")
        or current.get("active_batch_executions") != 0
    ):
        raise ValueError("Fresh stopped/batch/absence preflight required")
    if Decimal(current.get("hourly_N1_USD", "Infinity")) > Decimal(".10"):
        raise ValueError("Live quote exceeds allowance")
    registered = json.loads((root / "key-registration-verified.json").read_text())
    if (
        registered.get("public_sha256") != p["code_sha256"]["client_key.pub"]
        or not 900 < registered["expires_at_epoch"] - now.timestamp() < 3700
    ):
        raise ValueError("One bounded visible registration required before acquisition")
    with (root / "execution-intent.json").open("x") as out:
        json.dump(
            {
                "at": now.isoformat(),
                "starts_consumed": 1,
                "plan_sha256": canonical(p),
                "automatic_retry": False,
            },
            out,
        )
    return [
        GCLOUD,
        "compute",
        "instances",
        "create",
        name(p),
        "--project=" + PROJECT,
        "--zone=" + ZONE,
        "--machine-type=n1-standard-1",
        "--image=" + p["helper_image"]["selfLink"],
        "--boot-disk-size=20GB",
        "--boot-disk-type=pd-standard",
        "--network-interface=network="
        + p["network"]
        + ",subnet="
        + p["subnetwork"]
        + ",no-address",
        "--no-service-account",
        "--no-scopes",
        "--no-restart-on-failure",
        "--max-run-duration=300s",
        "--instance-termination-action=DELETE",
        "--tags=research",
        "--labels=jarvis-authdiag=" + p["prefix"],
        "--metadata=enable-oslogin=TRUE,block-project-ssh-keys=TRUE,enable-guest-attributes=TRUE,serial-port-enable=FALSE,jarvis-authdiag-username="
        + p["username"],
        "--metadata-from-file=startup-script="
        + str(root / "auth_observer.py")
        + ",jarvis-authdiag-publickey="
        + str(root / "client_key.pub"),
        "--format=json",
        "--quiet",
    ]


def validate_helper(p, vm, boot, ledger):
    if not (
        vm["name"] == name(p)
        and ledger.get("instances/" + vm["name"]) == str(vm["id"])
        and vm["id"] not in {v["id"] for v in p["source_vms"].values()}
        and vm["status"] == "RUNNING"
        and vm["machineType"].endswith("/n1-standard-1")
        and not vm.get("serviceAccounts")
        and len(vm["disks"]) == 1
        and vm["disks"][0]["boot"]
        and vm["disks"][0]["autoDelete"]
        and vm["disks"][0]["source"].endswith("/" + name(p))
        and int(boot["sizeGb"]) == 20
        and boot["name"] == name(p)
        and boot["sourceImageId"] == p["helper_image"]["id"]
        and ledger.get("disks/" + boot["name"]) == str(boot["id"])
        and not any(
            n.get("accessConfigs") or n.get("ipv6AccessConfigs")
            for n in vm["networkInterfaces"]
        )
        and vm["networkInterfaces"][0]["network"] == p["network"]
        and vm["networkInterfaces"][0]["subnetwork"] == p["subnetwork"]
        and int(vm["scheduling"]["maxRunDuration"]["seconds"]) == 300
        and vm["scheduling"]["instanceTerminationAction"] == "DELETE"
        and vm["scheduling"]["automaticRestart"] is False
    ):
        raise ValueError("Exact private helper/sole clean boot/lifetime required")


def probe(root, p, a, vm, boot, ledger, state):
    approval(root, p, a)
    intent = json.loads((root / "execution-intent.json").read_text())
    if intent.get("plan_sha256") != canonical(p) or intent.get("starts_consumed") != 1:
        raise ValueError("Consumed approved helper start required")
    validate_helper(p, vm, boot, ledger)
    created = json.loads((root / "create-helper-command-result.json").read_text())
    if (
        datetime.now(UTC) - datetime.fromisoformat(created["started"])
    ).total_seconds() >= 240:
        raise ValueError(
            "Reserve at least60seconds for final diagnostics and helper termination"
        )
    if not (
        state.get("observer_sha256") == p["code_sha256"]["auth_observer.py"]
        and state.get("helper_only") is True
        and state.get("production_copies_attached") is False
        and state.get("auth_policy_changed") is False
        and state.get("authorized_keys_helper_ready") is True
        and state.get("expected_task_key_visible") is True
        and state.get("sshd_settings", {}).get("loglevel") == "DEBUG3"
        and 0 <= datetime.now(UTC).timestamp() - state.get("server_clock_epoch", 0) < 45
    ):
        raise ValueError(
            "Server key visibility and auth logging must be observed before the single probe"
        )
    with (root / "ssh-probe-intent.json").open("x") as out:
        json.dump(
            {
                "at": datetime.now(UTC).isoformat(),
                "helper_id": vm["id"],
                "one_attempt_only": True,
            },
            out,
        )
    proxy = shlex.join(
        [
            GCLOUD,
            "compute",
            "start-iap-tunnel",
            name(p),
            "22",
            "--listen-on-stdin",
            "--project=" + PROJECT,
            "--zone=" + ZONE,
            "--verbosity=warning",
        ]
    )
    return [
        "/usr/bin/ssh",
        "-vvv",
        "-F",
        "/dev/null",
        "-T",
        "-i",
        str(root / "client_key"),
        "-oIdentitiesOnly=yes",
        "-oIdentityAgent=none",
        "-oBatchMode=yes",
        "-oPasswordAuthentication=no",
        "-oKbdInteractiveAuthentication=no",
        "-oForwardAgent=no",
        "-oConnectionAttempts=1",
        "-oConnectTimeout=15",
        "-oControlMaster=no",
        "-oUserKnownHostsFile=" + str(root / "known_hosts"),
        "-oStrictHostKeyChecking=yes",
        "-oHostKeyAlias=compute." + vm["id"],
        "-oProxyCommand=" + proxy,
        "-l",
        p["username"],
        "compute." + vm["id"],
        "/usr/bin/id -u",
    ]


def cleanup(p, kind, value, ledger):
    if (
        kind not in {"instances", "disks"}
        or value["name"] != name(p)
        or ledger.get(kind + "/" + value["name"]) != str(value["id"])
    ):
        raise ValueError("Exact new helper identity only")
    originals = {v["id"] for v in p["source_vms"].values()} | {
        v["id"] for v in p["source_boot_disks"].values()
    }
    if value["id"] in originals:
        raise ValueError("Original resources forbidden")
    if kind == "instances" and (
        len(value.get("disks", [])) != 1
        or not value["disks"][0]["source"].endswith("/" + name(p))
        or not value["disks"][0]["autoDelete"]
    ):
        raise ValueError("Unknown attachment blocks deletion")
    if kind == "disks" and value.get("users"):
        raise ValueError("Attached disk cannot be deleted")
    return [
        GCLOUD,
        "compute",
        kind,
        "delete",
        name(p),
        "--project=" + PROJECT,
        "--zone=" + ZONE,
        "--quiet",
    ]
