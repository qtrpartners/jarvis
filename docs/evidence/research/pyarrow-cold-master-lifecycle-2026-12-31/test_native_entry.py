import base64
import json
import shutil
import struct
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import pytest

import inspection_controls as c
import native_entry as n
from test_guest_scope import prepared
from test_inspection_controls import scope as scope  # noqa: PLC0414


def write(root, name, value):
    (root / name).write_text(json.dumps(value))


@pytest.fixture
def entry(scope):
    root, plan, current, helper, _clones = prepared(scope)
    helper["disks"] = helper["disks"][:1]
    boot = {
        "name": helper["name"],
        "id": "98",
        "sourceImageId": plan["helper_image"]["id"],
        "sizeGb": "20",
    }
    write(
        root,
        "resource-ledger.json",
        {
            "instances/" + helper["name"]: helper["id"],
            "disks/" + boot["name"]: boot["id"],
        },
    )
    (root / "client_key").write_text("synthetic private fixture")
    (root / "client_key").chmod(0o600)
    (root / "client_key.pub").chmod(0o600)
    algorithm = b"ssh-ed25519"
    blob = base64.b64encode(
        struct.pack("!I", len(algorithm)) + algorithm + b"fixture"
    ).decode()
    state = {
        "observer_sha256": plan["code_sha256"]["auth_observer.py"],
        "helper_only": True,
        "production_copies_attached": False,
        "auth_policy_changed": False,
        "authorized_keys_helper_ready": True,
        "expected_task_key_visible": True,
        "sshd_settings": {"loglevel": "DEBUG3"},
        "server_clock_epoch": datetime.now(UTC).timestamp(),
    }
    metadata = {
        "helper_id": helper["id"],
        "observed_at": datetime.now(UTC).isoformat(),
        "resource": "projects/"
        + c.PROJECT
        + "/zones/"
        + c.ZONE
        + "/instances/"
        + helper["name"],
        "response": {
            "queryValue": {
                "items": [
                    {"namespace": "hostkeys", "key": "ssh-ed25519", "value": blob},
                    {
                        "namespace": "jarvis-authdiag",
                        "key": "latest",
                        "value": json.dumps(state),
                    },
                ]
            }
        },
    }
    control_dir = Path(
        tempfile.mkdtemp(prefix="jarvis-native-test-", dir="/private/tmp")
    )
    control_dir.chmod(0o700)
    socket = control_dir / "m"
    try:
        yield root, plan, current, helper, boot, metadata, socket
    finally:
        shutil.rmtree(control_dir)


def pin(entry):
    root, plan, _current, helper, boot, metadata, _socket = entry
    proof = n.pin(root, plan, helper, boot, metadata)
    write(
        root,
        "known-hosts-native-validation.json",
        {"returncode": 0, "known_hosts_sha256": proof["known_hosts_sha256"]},
    )
    return proof


def test_one_native_master_has_explicit_identity_strict_host_and_no_SDK_SSH(entry):
    root, plan, current, helper, boot, _metadata, socket = entry
    pin(entry)
    args = n.authorize_master(root, plan, helper, boot, current, socket)
    assert args[:2] == ["/usr/bin/ssh", "-vvv"]
    for flag in [
        "-oIdentityAgent=none",
        "-oIdentitiesOnly=yes",
        "-oStrictHostKeyChecking=yes",
        "-oPasswordAuthentication=no",
        "-oControlMaster=yes",
        "-N",
        "-f",
    ]:
        assert flag in args
    assert any("compute start-iap-tunnel " in arg for arg in args)
    assert not any("compute ssh" in arg or "ssh-key-expire" in arg for arg in args)
    with pytest.raises(FileExistsError):
        n.authorize_master(root, plan, helper, boot, current, socket)


@pytest.mark.parametrize(
    "problem",
    [
        "wrong_helper",
        "stale_metadata",
        "no_key",
        "stale_server",
        "wrong_observer",
        "no_debug",
        "no_hostkeys",
        "attached_clone",
        "public_ip",
        "wrong_boot",
    ],
)
def test_missing_or_wrong_readiness_cannot_pin_or_authenticate(entry, problem):
    root, plan, _current, helper, boot, metadata, _socket = entry
    state = json.loads(metadata["response"]["queryValue"]["items"][1]["value"])
    if problem == "wrong_helper":
        metadata["helper_id"] = "other"
    elif problem == "stale_metadata":
        metadata["observed_at"] = "2020-01-01T00:00:00+00:00"
    elif problem == "no_key":
        state["expected_task_key_visible"] = False
    elif problem == "stale_server":
        state["server_clock_epoch"] -= 120
    elif problem == "wrong_observer":
        state["observer_sha256"] = "wrong"
    elif problem == "no_debug":
        state["sshd_settings"]["loglevel"] = "INFO"
    elif problem == "attached_clone":
        helper["disks"].append({"source": "clone"})
    elif problem == "public_ip":
        helper["networkInterfaces"][0]["accessConfigs"] = [{}]
    elif problem == "wrong_boot":
        boot["id"] = "11"
    metadata["response"]["queryValue"]["items"][1]["value"] = json.dumps(state)
    if problem == "no_hostkeys":
        metadata["response"]["queryValue"]["items"].pop(0)
    with pytest.raises(ValueError):
        n.pin(root, plan, helper, boot, metadata)
    assert not (root / "initial-master-intent.json").exists()


@pytest.mark.parametrize(
    "problem",
    [
        "stale_pinning",
        "stale_server_after_pin",
        "expired_key",
        "native_validation_failed",
        "known_hosts_changed",
        "old_helper_window",
        "loose_private_key",
    ],
)
def test_changed_or_expired_entry_proofs_never_consume_authentication(entry, problem):
    root, plan, current, helper, boot, _metadata, socket = entry
    proof = pin(entry)
    if problem in {"stale_pinning", "stale_server_after_pin"}:
        if problem == "stale_pinning":
            proof["at"] = "2020-01-01T00:00:00+00:00"
        else:
            proof["server_clock_epoch"] -= 120
        write(root, "host-key-pinning-proof.json", proof)
    elif problem == "expired_key":
        write(
            root,
            "key-registration-verified.json",
            {
                "public_sha256": plan["code_sha256"]["client_key.pub"],
                "expires_at_epoch": 0,
            },
        )
    elif problem == "native_validation_failed":
        write(
            root,
            "known-hosts-native-validation.json",
            {"returncode": 1, "known_hosts_sha256": proof["known_hosts_sha256"]},
        )
    elif problem == "known_hosts_changed":
        (root / "known_hosts").write_text("changed")
    elif problem == "old_helper_window":
        write(
            root,
            "create-helper-command-result.json",
            {"started": "2020-01-01T00:00:00+00:00"},
        )
    else:
        (root / "client_key").chmod(0o644)
    with pytest.raises(ValueError):
        n.authorize_master(root, plan, helper, boot, current, socket)
    assert not (root / "initial-master-intent.json").exists()


def test_native_root_observations_gate_copy_creation(scope):
    root, plan, approval, current, _clones = scope
    c.authorize_begin(root, plan, approval, current)
    with pytest.raises(FileNotFoundError):
        c.authorize_step(root, plan, "clone-feed", current)
    assert not (root / "clone-feed-intent.json").exists()


@pytest.mark.parametrize(
    "field,value",
    [
        ("helper_logging_startup_authorized", False),
        ("one_task_key_registration_authorized", False),
        ("cumulative_maintenance_cap_usd", "7.50"),
    ],
)
def test_new_scope_or_ceiling_cannot_be_inherited_from_previous_approval(
    scope, field, value
):
    root, plan, approval, current, _clones = scope
    (root / "key-registration-intent.json").unlink()
    approval[field] = value
    with pytest.raises(ValueError):
        c.authorize_key_registration(root, plan, approval, current)
    assert not (root / "key-registration-intent.json").exists()


def test_key_registration_is_one_use_and_one_hour_before_phase(scope):
    root, plan, approval, current, _clones = scope
    (root / "key-registration-intent.json").unlink()
    args = c.authorize_key_registration(root, plan, approval, current)
    assert "--ttl=1h" in args
    with pytest.raises(FileExistsError):
        c.authorize_key_registration(root, plan, approval, current)


def test_guest_timeout_plus_stop_margin_must_fit(scope):
    from datetime import timedelta

    root, plan, current, helper, clones = prepared(scope)
    write(
        root,
        "create-helper-command-result.json",
        {"started": (datetime.now(UTC) - timedelta(seconds=1250)).isoformat()},
    )
    with pytest.raises(ValueError, match="Guest window"):
        c.authorize_guest_action(
            root, plan, "inventory", "control", current, helper, clones, timeout=180
        )
    assert not (root / "guest-inventory-control-intent.json").exists()


@pytest.mark.parametrize(
    "problem",
    [
        None,
        "wrong_uid",
        "no_root",
        "extra_identity",
        "wrong_helper_intent",
        "failed_open",
    ],
)
def test_only_observed_root_and_exact_native_identity_can_unlock_copies(entry, problem):
    root, plan, _current, helper, boot, _metadata, _socket = entry
    plan["oslogin_uid"] = "177"
    for name in ["helper-clean-boot-verified.json", "authenticated-master-proof.json"]:
        (root / name).unlink()
    write(
        root,
        "initial-master-intent.json",
        {"helper_id": helper["id"], "plan_sha256": c.canonical_sha(plan)},
    )
    for label in ["open-master", "native-user-probe", "native-root-probe"]:
        write(
            root, label + "-command-result.json", {"returncode": 0, "timed_out": False}
        )
    (root / "native-user-probe-stdout-private.txt").write_text("177\n")
    observed = {
        "uid": 0,
        "root_filesystem_from_helper_boot": True,
        "clone_disks_attached_at_boot": 0,
        "container_daemons_inactive": True,
        "required_stock_tools_present": True,
    }
    if problem == "wrong_uid":
        (root / "native-user-probe-stdout-private.txt").write_text("0\n")
    elif problem == "no_root":
        observed["uid"] = 177
    elif problem == "extra_identity":
        observed["id"] = "1"
    elif problem == "wrong_helper_intent":
        write(
            root,
            "initial-master-intent.json",
            {"helper_id": "other", "plan_sha256": c.canonical_sha(plan)},
        )
    elif problem == "failed_open":
        write(root, "open-master-command-result.json", {"returncode": 255})
    write(root, "native-root-probe-stdout-private.txt", observed)
    if problem is not None:
        with pytest.raises(ValueError):
            n.record_root_proof(root, plan, helper, boot)
        assert not (root / "authenticated-master-proof.json").exists()
    else:
        result = n.record_root_proof(root, plan, helper, boot)
        assert result["root_access_verified"] and result["helper_id"] == "99"


def test_background_master_capture_uses_files_and_cannot_execute_twice(
    entry, monkeypatch
):
    root, plan, current, helper, boot, _metadata, socket = entry
    pin(entry)
    args = n.authorize_master(root, plan, helper, boot, current, socket)
    calls = []

    class Process:
        def __init__(self, argv, **kwargs):
            calls.append(argv)
            assert kwargs["start_new_session"] is True
            assert kwargs["stdout"].fileno() > 2 and kwargs["stderr"].fileno() > 2

        def wait(self, timeout):
            assert timeout == 45
            return 0

    monkeypatch.setattr(n.subprocess, "Popen", Process)
    assert n.open_master(root, args)["returncode"] == 0
    with pytest.raises(FileExistsError):
        n.open_master(root, args)
    assert len(calls) == 1


@pytest.mark.parametrize(
    "problem",
    [
        "source_head",
        "checks_pending",
        "checks_missing",
        "failed_check",
        "price",
        "quota",
        "batch_uid",
        "active_execution",
    ],
)
def test_bad_admission_blocks_even_key_registration(scope, problem):
    root, plan, approval, current, _clones = scope
    (root / "key-registration-intent.json").unlink()
    if problem == "source_head":
        current["source_head"] = "other"
    elif problem == "checks_pending":
        current["exact_head_checks_passing"] = 49
    elif problem == "checks_missing":
        current["exact_head_checks_total"] = 49
    elif problem == "failed_check":
        current["exact_head_failures"] = 1
    elif problem == "price":
        current["hourly_N1_quote_USD"] = "0.11"
    elif problem == "quota":
        current["quota_headroom"]["DISKS_TOTAL_GB"] = 279
    elif problem == "batch_uid":
        current["batch_job"]["uid"] = "other"
    else:
        current["batch_executions"] = {"executions": [{"runningCount": 1}]}
    with pytest.raises(ValueError):
        c.authorize_key_registration(root, plan, approval, current)
    assert not (root / "key-registration-intent.json").exists()


def test_initial_timeout_kills_only_owned_launch_group_and_forbids_retry(entry, monkeypatch):
    root, plan, current, helper, boot, _metadata, socket = entry
    pin(entry)
    args = n.authorize_master(root, plan, helper, boot, current, socket)
    killed = []

    class Process:
        pid = 998877

        def __init__(self, argv, **kwargs):
            assert kwargs["start_new_session"] is True
            self.waits = 0

        def wait(self, timeout):
            self.waits += 1
            if self.waits == 1:
                assert timeout == 45
                raise n.subprocess.TimeoutExpired(args, timeout)
            assert timeout == 10
            return -9

    monkeypatch.setattr(n.subprocess, "Popen", Process)
    monkeypatch.setattr(n.os, "killpg", lambda pid, sig: killed.append((pid, sig)))
    with pytest.raises(RuntimeError):
        n.open_master(root, args)
    assert killed == [(998877, n.signal.SIGKILL)]
    receipt = json.loads((root / "open-master-command-result.json").read_text())
    assert receipt["timed_out"] and receipt["native_authentication_attempts"] == 1
    with pytest.raises(FileExistsError):
        n.open_master(root, args)
