"""Plan one explicit-key native IAP master after measured guest readiness."""

import hashlib
import json
import os
import shlex
import signal
import stat
import subprocess
from datetime import UTC, datetime

import inspection_controls as c
from bounded_master import opening_flags
from gce_guest_attributes import host_keys


def private_file(path):
    info = path.lstat()
    if (
        path.is_symlink()
        or not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.geteuid()
        or stat.S_IMODE(info.st_mode) != 0o600
    ):
        raise ValueError("Owned mode0600 regular task file required")


def clean_helper(plan, helper, boot, ledger):
    if not (
        helper["name"] == c.new_name(plan, "helper")
        and str(helper["id"]) not in {str(v["id"]) for v in plan["source_vms"].values()}
        and helper["status"] == "RUNNING"
        and ledger.get("instances/" + helper["name"]) == str(helper["id"])
        and helper["machineType"].endswith("/n1-standard-1")
        and not helper.get("serviceAccounts")
        and len(helper["networkInterfaces"]) == 1
        and helper["networkInterfaces"][0]["network"] == plan["network"]
        and helper["networkInterfaces"][0]["subnetwork"] == plan["subnetwork"]
        and not any(
            n.get("accessConfigs") or n.get("ipv6AccessConfigs")
            for n in helper["networkInterfaces"]
        )
        and len(helper["disks"]) == 1
        and helper["disks"][0]["boot"]
        and helper["disks"][0]["autoDelete"]
        and helper["disks"][0]["source"].endswith("/" + boot["name"])
        and boot["name"] == c.new_name(plan, "helper")
        and ledger.get("disks/" + boot["name"]) == str(boot["id"])
        and str(boot["id"])
        not in {str(v["id"]) for v in plan["source_boot_disks"].values()}
        and int(boot["sizeGb"]) == 20
        and boot["sourceImageId"] == plan["helper_image"]["id"]
        and helper["scheduling"]["instanceTerminationAction"] == "DELETE"
        and int(helper["scheduling"]["maxRunDuration"]["seconds"]) == 1500
        and helper["scheduling"]["automaticRestart"] is False
    ):
        raise ValueError(
            "Exact clean private helper/sole pinned boot required before authentication"
        )


def pin(root, plan, helper, boot, metadata):
    c.verify_code(root, plan)
    ledger = json.loads((root / "resource-ledger.json").read_text())
    clean_helper(plan, helper, boot, ledger)
    stamp = datetime.fromisoformat(metadata["observed_at"])
    if not (
        metadata["helper_id"] == helper["id"]
        and metadata["resource"]
        == "projects/" + c.PROJECT + "/zones/" + c.ZONE + "/instances/" + helper["name"]
        and 0 <= (datetime.now(UTC) - stamp).total_seconds() < 45
    ):
        raise ValueError(
            "Fresh authenticated guest attributes for exact helper required"
        )
    value = metadata["response"]
    states = [
        json.loads(i["value"])
        for i in value.get("queryValue", {}).get("items", [])
        if i.get("namespace") == "jarvis-authdiag" and i.get("key") == "latest"
    ]
    if len(states) != 1:
        raise ValueError("One measured readiness envelope required")
    state = states[0]
    if not (
        state.get("observer_sha256") == plan["code_sha256"]["auth_observer.py"]
        and state.get("helper_only") is True
        and state.get("production_copies_attached") is False
        and state.get("auth_policy_changed") is False
        and state.get("authorized_keys_helper_ready") is True
        and state.get("expected_task_key_visible") is True
        and state.get("sshd_settings", {}).get("loglevel") == "DEBUG3"
        and 0 <= datetime.now(UTC).timestamp() - state.get("server_clock_epoch", 0) < 45
    ):
        raise ValueError(
            "Exact key visibility, observer freshness and DEBUG3 must be observed"
        )
    keys = host_keys(value)
    if len(keys) < 1:
        raise ValueError("Authenticated helper host keys required; no keyscan fallback")
    text = "".join("compute." + helper["id"] + " " + key + "\n" for key in keys)
    path = root / "known_hosts"
    with path.open("x") as output:
        output.write(text)
    path.chmod(0o600)
    proof = {
        "at": datetime.now(UTC).isoformat(),
        "helper_id": helper["id"],
        "known_hosts_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "observer_sha256": state["observer_sha256"],
        "server_clock_epoch": state["server_clock_epoch"],
        "metadata_observed_at": metadata["observed_at"],
        "key_visible": True,
        "strict_checking": True,
        "metadata_receipt_sha256": c.canonical_sha(metadata),
    }
    with (root / "host-key-pinning-proof.json").open("x") as output:
        json.dump(proof, output)
    return proof


def authorize_master(root, plan, helper, boot, current, socket):
    c.verify_code(root, plan)
    c.validate_fresh_snapshot(current)
    c.validate_sources(plan, current)
    intent = json.loads((root / "execution-intent.json").read_text())
    if intent["plan_sha256"] != c.canonical_sha(plan):
        raise ValueError("Approved one-use phase required")
    ledger = json.loads((root / "resource-ledger.json").read_text())
    clean_helper(plan, helper, boot, ledger)
    begun = json.loads((root / "create-helper-command-result.json").read_text())
    if (
        not 0
        <= (
            datetime.now(UTC) - datetime.fromisoformat(begun["started"])
        ).total_seconds()
        < 300
    ):
        raise ValueError("Five-minute initial-entry readiness window exhausted")
    registration = json.loads((root / "key-registration-verified.json").read_text())
    if not (
        registration["public_sha256"] == plan["code_sha256"]["client_key.pub"]
        and 1800
        < registration["expires_at_epoch"] - datetime.now(UTC).timestamp()
        <= 3700
    ):
        raise ValueError("Pre-registered bounded task key required")
    for name in ["client_key", "client_key.pub", "known_hosts"]:
        private_file(root / name)
    pinning = json.loads((root / "host-key-pinning-proof.json").read_text())
    native = json.loads((root / "known-hosts-native-validation.json").read_text())
    if not (
        pinning["helper_id"] == helper["id"]
        and pinning.get("key_visible") is True
        and pinning.get("strict_checking") is True
        and pinning["observer_sha256"] == plan["code_sha256"]["auth_observer.py"]
        and pinning["known_hosts_sha256"]
        == hashlib.sha256((root / "known_hosts").read_bytes()).hexdigest()
        and 0
        <= (datetime.now(UTC) - datetime.fromisoformat(pinning["at"])).total_seconds()
        < 45
        and 0 <= datetime.now(UTC).timestamp() - pinning["server_clock_epoch"] < 45
        and 0
        <= (
            datetime.now(UTC) - datetime.fromisoformat(pinning["metadata_observed_at"])
        ).total_seconds()
        < 45
        and native.get("returncode") == 0
        and native.get("known_hosts_sha256") == pinning["known_hosts_sha256"]
    ):
        raise ValueError("Fresh exact pinning proof required")
    proxy = shlex.join(
        [
            c.GCLOUD,
            "compute",
            "start-iap-tunnel",
            helper["name"],
            "22",
            "--listen-on-stdin",
            "--project=" + c.PROJECT,
            "--zone=" + c.ZONE,
            "--verbosity=warning",
        ]
    )
    argv = [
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
        "-oUserKnownHostsFile=" + str(root / "known_hosts"),
        "-oStrictHostKeyChecking=yes",
        "-oHostKeyAlias=compute." + helper["id"],
        "-oProxyCommand=" + proxy,
        *opening_flags(socket, 1500),
        "-l",
        plan["username"],
        "compute." + helper["id"],
    ]
    with (root / "initial-master-intent.json").open("x") as output:
        json.dump(
            {
                "at": datetime.now(UTC).isoformat(),
                "helper_id": helper["id"],
                "native_authentication_attempts_consumed": 1,
                "plan_sha256": c.canonical_sha(plan),
                "argv_sha256": c.canonical_sha(argv),
                "retry_allowed": False,
            },
            output,
        )
    return argv


def open_master(root, argv):
    """Use file descriptors, not PIPE communicate, for the background master."""
    intent = json.loads((root / "initial-master-intent.json").read_text())
    if intent["argv_sha256"] != c.canonical_sha(argv):
        raise ValueError("Exact authorized native invocation required")
    with (root / "initial-master-execution-intent.json").open("x") as output:
        json.dump(
            {"at": datetime.now(UTC).isoformat(), "repeat_forbidden": True}, output
        )
    started = datetime.now(UTC)
    timed_out = False
    with (
        (root / "open-master-stdout-private.txt").open("x") as out,
        (root / "open-master-stderr-private.txt").open("x") as err,
    ):
        process = subprocess.Popen(
            argv, stdin=subprocess.DEVNULL, stdout=out, stderr=err, start_new_session=True
        )
        try:
            code = process.wait(timeout=45)
        except subprocess.TimeoutExpired:
            timed_out = True
            os.killpg(process.pid, signal.SIGKILL)
            code = process.wait(timeout=10)
    receipt = {
        "started": started.isoformat(),
        "finished": datetime.now(UTC).isoformat(),
        "returncode": code,
        "timed_out": timed_out,
        "native_authentication_attempts": 1,
        "control_call_duration_is_server_runtime": False,
    }
    (root / "open-master-command-result.json").write_text(json.dumps(receipt))
    if code or timed_out:
        raise RuntimeError(
            "Initial master failed; no reconnect or key refresh permitted"
        )
    return receipt


def record_root_proof(root, plan, helper, boot):
    """Bind successful native mux observations; never invent a root readiness flag."""
    c.verify_code(root, plan)
    ledger = json.loads((root / "resource-ledger.json").read_text())
    clean_helper(plan, helper, boot, ledger)
    intent = json.loads((root / "initial-master-intent.json").read_text())
    if intent.get("helper_id") != helper["id"] or intent.get(
        "plan_sha256"
    ) != c.canonical_sha(plan):
        raise ValueError("Root proof must belong to the exact approved native entry")
    for label in ["open-master", "native-user-probe", "native-root-probe"]:
        receipt = json.loads((root / (label + "-command-result.json")).read_text())
        if receipt["returncode"] != 0 or receipt.get("timed_out"):
            raise ValueError(
                "Successful exact native master/user/root observations required"
            )
    uid = (root / "native-user-probe-stdout-private.txt").read_text().strip()
    if uid != str(plan["oslogin_uid"]) or uid == "0":
        raise ValueError("Native user identity differs from declared OS Login profile")
    observed = json.loads((root / "native-root-probe-stdout-private.txt").read_text())
    if set(observed) != {
        "uid",
        "root_filesystem_from_helper_boot",
        "clone_disks_attached_at_boot",
        "container_daemons_inactive",
        "required_stock_tools_present",
    }:
        raise ValueError("Unexpected root-probe fields")
    if not (
        observed.get("uid") == 0
        and observed.get("root_filesystem_from_helper_boot") is True
        and observed.get("clone_disks_attached_at_boot") == 0
        and observed.get("container_daemons_inactive") is True
        and observed.get("required_stock_tools_present") is True
    ):
        raise ValueError("Clean-helper root observations are incomplete")
    proof = {
        "name": helper["name"],
        "id": helper["id"],
        "image_id": plan["helper_image"]["id"],
        "boot_disk_id": boot["id"],
        **observed,
    }
    with (root / "helper-clean-boot-verified.json").open("x") as output:
        json.dump(proof, output)
    master = {
        "helper_id": helper["id"],
        "destination": "compute." + helper["id"],
        "authenticated_once": True,
        "native_clients_only_after_open": True,
        "fallback_authentication_disabled": True,
        "entry_method": "explicit-key-native-IAP",
        "root_access_verified": True,
        "entry_client_sha256": plan["code_sha256"]["native_entry.py"],
        "root_probe_sha256": plan["code_sha256"]["root_probe.py"],
        "client_sha256": plan["code_sha256"]["bounded_master.py"],
    }
    with (root / "authenticated-master-proof.json").open("x") as output:
        json.dump(master, output)
    return master
