"""Manual lease I/O; every mutation argv comes from the approved frozen guard."""

import base64
import json
import os
import shlex
import signal
import subprocess
import tempfile
import time
import traceback
from datetime import UTC, datetime
from pathlib import Path

import inspection_controls as c
import native_entry as entry
import preflight
import runtime_reads as r
from bounded_master import Master
from native_capture import native

os.umask(0o077)
ROOT, PLAN = r.ROOT, r.PLAN
NAME = c.new_name(PLAN, "helper")


def now():
    return datetime.now(UTC)


def command(label, argv, timeout=180, required=True):
    started = now()
    with (
        (ROOT / (label + "-stdout-private.txt")).open("x") as out,
        (ROOT / (label + "-stderr-private.txt")).open("x") as err,
    ):
        proc = subprocess.Popen(argv, stdout=out, stderr=err, start_new_session=True)
        expired = False
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            expired = True
            os.killpg(proc.pid, signal.SIGKILL)
            code = proc.wait(timeout=10)
    receipt = {
        "started": started.isoformat(),
        "finished": now().isoformat(),
        "returncode": code,
        "timed_out": expired,
        "repeat_forbidden": True,
        "duration_is_server_runtime": False,
    }
    r.save(label + "-command-result.json", receipt)
    if required and (code or expired):
        raise RuntimeError(label + " failed; no mutation retry")
    return (ROOT / (label + "-stdout-private.txt")).read_text()


def profile(label):
    return json.loads(
        command(
            label,
            [
                c.GCLOUD,
                "compute",
                "os-login",
                "describe-profile",
                "--project=" + c.PROJECT,
                "--format=json",
            ],
            timeout=40,
        )
    )


def matching_keys(value):
    pair = (ROOT / "client_key.pub").read_text().split()[:2]
    return [
        key
        for key in value.get("sshPublicKeys", {}).values()
        if key.get("key", "").split()[:2] == pair
    ]


def remember(kind, value):
    path = ROOT / "resource-ledger.json"
    ledger = json.loads(path.read_text()) if path.exists() else {}
    key = kind + "/" + value["name"]
    if key in ledger and ledger[key] != str(value["id"]):
        raise ValueError("Task identity changed")
    assert str(value["id"]) not in {
        str(v["id"])
        for v in [*PLAN["source_vms"].values(), *PLAN["source_boot_disks"].values()]
    }
    ledger[key] = str(value["id"])
    r.save("resource-ledger.json", ledger)
    return ledger


def master():
    info = json.loads((ROOT / "control-socket-private.json").read_text())
    return Master(info["socket"], info["destination"], PLAN["username"])


def native_call(label, remote, stdin=None, timeout=180):
    try:
        return native(master(), label, remote, input_text=stdin, timeout=timeout)
    except subprocess.TimeoutExpired as error:
        for suffix, value in [("stdout", error.output), ("stderr", error.stderr)]:
            if value is not None:
                path = ROOT / (label + "-partial-" + suffix + "-private.txt")
                path.write_text(
                    value.decode(errors="replace")
                    if isinstance(value, bytes)
                    else value
                )
                path.chmod(0o600)
        raise


def guest(action, role, timeout=180):
    current = r.refresh()
    helper = r.instance(NAME)
    clones = {role0: r.disk(c.new_name(PLAN, role0)) for role0 in c.ROLES}
    binding = c.authorize_guest_action(
        ROOT, PLAN, action, role, current, helper, clones, timeout=timeout
    )
    request = {
        "payload_base64": base64.b64encode(
            (ROOT / "guest_payload.zip").read_bytes()
        ).decode(),
        "payload_sha256": PLAN["code_sha256"]["guest_payload.zip"],
        "action": action,
        "role": role,
        "reviewed_inventory_sha256": binding,
    }
    text = native_call(
        action + "-" + role,
        "sudo -n /usr/bin/python3 -c "
        + shlex.quote((ROOT / "guest_bootstrap.py").read_text()),
        json.dumps(request),
        timeout,
    )
    value = json.loads(text)
    r.save(action + "-" + role + "-private.json", value)
    return value


def initialize_and_inventory():
    approval = json.loads((ROOT / "owner-approval.json").read_text())
    c.verify_approval(ROOT, PLAN, approval)
    before = profile("profile-before-registration")
    assert not matching_keys(before)
    assert any(
        a.get("primary")
        and a["username"] == PLAN["username"]
        and str(a["uid"]) == str(PLAN["oslogin_uid"])
        for a in before.get("posixAccounts", [])
    )
    derived = subprocess.check_output(
        ["/usr/bin/ssh-keygen", "-y", "-f", str(ROOT / "client_key")], text=True
    )
    assert derived.split()[:2] == (ROOT / "client_key.pub").read_text().split()[:2]
    current = preflight.collect()
    c.validate_admission(PLAN, current)
    r.save("execution-admission-private.json", current)
    command(
        "register-task-key",
        c.authorize_key_registration(ROOT, PLAN, approval, current),
        timeout=50,
    )
    after = profile("profile-after-registration")
    keys = matching_keys(after)
    assert len(keys) == 1
    r.save(
        "key-registration-verified.json",
        {
            "at": now().isoformat(),
            "public_sha256": PLAN["code_sha256"]["client_key.pub"],
            "fingerprint": keys[0]["fingerprint"],
            "expires_at_epoch": int(keys[0]["expirationTimeUsec"]) / 1e6,
        },
    )
    # Reuse only admission fields observed less than60seconds ago; refresh all
    # mutable source state after key setup without another bulk catalog scan.
    assert (
        0
        <= (now() - datetime.fromisoformat(current["observed_at"])).total_seconds()
        < 60
    )
    fresh = r.refresh()
    for key in [
        "hourly_N1_quote_USD",
        "quota_headroom",
        "source_head",
        "exact_head_checks_passing",
        "exact_head_checks_total",
        "exact_head_failures",
    ]:
        fresh[key] = current[key]
    c.authorize_begin(ROOT, PLAN, approval, fresh)
    r.save(
        "effective-cleanup-deadline.json",
        {
            "phase_begin": now().isoformat(),
            "max_seconds": 4500,
            "absolute": PLAN["cleanup_deadline"],
        },
    )
    command(
        "create-helper",
        c.authorize_step(ROOT, PLAN, "create-helper", r.refresh()),
        timeout=180,
    )
    helper, boot = r.instance(NAME), r.disk(NAME)
    remember("instances", helper)
    ledger = remember("disks", boot)
    entry.clean_helper(PLAN, helper, boot, ledger)
    r.save("helper-initial-metadata.json", helper)
    r.save("helper-boot-disk-metadata.json", boot)
    started = datetime.fromisoformat(
        json.loads((ROOT / "create-helper-command-result.json").read_text())["started"]
    )
    last = 0.0
    for attempt in range(20):
        if (now() - started).total_seconds() >= 270:
            raise RuntimeError("Initial readiness window exhausted; no authentication")
        time.sleep(max(0, 15 - (time.monotonic() - last)))
        last = time.monotonic()
        metadata = r.guest_snapshot()
        r.save("readiness-" + str(attempt) + "-private.json", metadata)
        items = (metadata.get("response") or {}).get("queryValue", {}).get("items", [])
        states = [
            json.loads(i["value"])
            for i in items
            if i.get("namespace") == "jarvis-authdiag" and i.get("key") == "latest"
        ]
        state = states[0] if len(states) == 1 else {}
        ready = (
            state.get("expected_task_key_visible")
            and state.get("authorized_keys_helper_ready")
            and state.get("sshd_settings", {}).get("loglevel") == "DEBUG3"
            and any(i.get("namespace") == "hostkeys" for i in items)
        )
        print(
            json.dumps(
                {
                    "readiness_observation": attempt + 1,
                    "server_envelope_present": bool(state),
                    "key_visible": bool(state.get("expected_task_key_visible")),
                    "DEBUG3": state.get("sshd_settings", {}).get("loglevel")
                    == "DEBUG3",
                    "ready": bool(ready),
                }
            ),
            flush=True,
        )
        if not ready:
            continue
        pinning = entry.pin(ROOT, PLAN, helper, boot, metadata)
        command(
            "validate-authenticated-host-keys",
            ["/usr/bin/ssh-keygen", "-lf", str(ROOT / "known_hosts")],
            timeout=5,
        )
        r.save(
            "known-hosts-native-validation.json",
            {"returncode": 0, "known_hosts_sha256": pinning["known_hosts_sha256"]},
        )
        directory = Path(
            tempfile.mkdtemp(prefix="jarvis-coldnative-", dir="/private/tmp")
        )
        directory.chmod(0o700)
        r.save(
            "control-socket-private.json",
            {
                "directory": str(directory),
                "socket": str(directory / "m"),
                "destination": "compute." + helper["id"],
            },
        )
        args = entry.authorize_master(
            ROOT, PLAN, helper, boot, r.refresh(), directory / "m"
        )
        entry.open_master(ROOT, args)
        break
    else:
        raise RuntimeError("Readiness observations exhausted")
    native_call("native-user-probe", "/usr/bin/id -u", timeout=30)
    native_call(
        "native-root-probe",
        "sudo -n /usr/bin/python3 -c "
        + shlex.quote((ROOT / "root_probe.py").read_text()),
        json.dumps({"expected_boot_device": helper["disks"][0]["deviceName"]}),
        60,
    )
    entry.record_root_proof(ROOT, PLAN, r.instance(NAME), r.disk(NAME))
    print(
        "One native master and stock-helper root/boot proof pass; copy creation is now eligible.",
        flush=True,
    )
    for role in c.ROLES:
        native_call("mux-before-clone-" + role, "/usr/bin/true", timeout=15)
        command(
            "clone-" + role,
            c.authorize_step(ROOT, PLAN, "clone-" + role, r.refresh()),
            timeout=180,
        )
        clone = r.disk(c.new_name(PLAN, role))
        c.validate_clone(PLAN, role, clone)
        assert not clone.get("users")
        remember("disks", clone)
        r.save("clone-" + role + "-metadata.json", clone)
    for role in c.ROLES:
        command(
            "attach-" + role,
            c.authorize_step(ROOT, PLAN, "attach-" + role, r.refresh()),
            timeout=120,
        )
    clones = {role: r.disk(c.new_name(PLAN, role)) for role in c.ROLES}
    c.validate_helper(PLAN, r.instance(NAME), clones)
    for role in c.ROLES:
        result = guest("inventory", role)
        print(
            json.dumps(
                {
                    "role": role,
                    "inventory_collected": True,
                    "review_binding_sha256": result["review_binding_sha256"],
                    "copy_writes": result["clone_writes_performed"],
                }
            ),
            flush=True,
        )
    r.save(
        "inventory-ready-for-review.json",
        {
            "at": now().isoformat(),
            "all_three_collected": True,
            "copy_writes_performed": False,
            "automatic_review_or_rehearsal": False,
        },
    )


def operations():
    result = r.get(
        "projects/" + c.PROJECT + "/zones/" + c.ZONE + "/operations",
        "items(name,targetId,targetLink,status,error,operationType,insertTime,startTime,endTime),nextPageToken",
        extra={
            "filter": "targetLink eq .*" + PLAN["prefix"] + ".*",
            "maxResults": 1000,
        },
    )
    r.save("exact-task-operations-private.json", result)
    assert not result.get("nextPageToken")
    return result.get("items", [])


def cleanup():
    errors = []
    if (ROOT / "control-socket-private.json").exists():
        info = json.loads((ROOT / "control-socket-private.json").read_text())
        if Path(info["socket"]).exists():
            try:
                result = master().close()
                r.save(
                    "master-close-result.json",
                    {
                        "at": now().isoformat(),
                        "returncode": result.returncode,
                        "stdout": result.stdout,
                        "stderr": result.stderr,
                    },
                )
            except BaseException:  # noqa: BLE001 - preserve diagnostics and owned cleanup on interruption
                errors.append("master-close")
                r.save(
                    "master-close-failure-private.json",
                    {"traceback": traceback.format_exc()},
                )
    if (ROOT / "execution-intent.json").exists():
        try:
            helper = r.instance(NAME, optional=True)
            if helper is not None:
                if not (ROOT / "resource-ledger.json").exists():
                    assert (
                        helper.get("labels", {}).get("jarvis-inspection")
                        == PLAN["prefix"]
                    )
                    remember("instances", helper)
                    boot = r.disk(NAME)
                    assert (
                        boot["sourceImageId"] == PLAN["helper_image"]["id"]
                        and int(boot["sizeGb"]) == 20
                    )
                    remember("disks", boot)
                ledger = json.loads((ROOT / "resource-ledger.json").read_text())
                command(
                    "cleanup-helper",
                    c.cleanup_command(PLAN, "instances", helper, ledger),
                    timeout=120,
                    required=False,
                )
            assert r.instance(NAME, optional=True) is None
            for role in ["helper", *c.ROLES]:
                name = c.new_name(PLAN, role)
                value = r.disk(name, optional=True)
                if value is not None:
                    ledger = json.loads((ROOT / "resource-ledger.json").read_text())
                    command(
                        "cleanup-" + role + "-disk",
                        c.cleanup_command(PLAN, "disks", value, ledger),
                        timeout=90,
                        required=False,
                    )
                assert r.disk(name, optional=True) is None
            ops = operations()
            ledger = json.loads((ROOT / "resource-ledger.json").read_text())
            assert all(
                op["status"] == "DONE"
                and not op.get("error")
                and str(op["targetId"]) in set(ledger.values())
                for op in ops
            )
            r.save(
                "resource-cleanup-result.json",
                {
                    "at": now().isoformat(),
                    "all_task_resources_absent": True,
                    "exact_server_operations_DONE": len(ops),
                },
            )
        except BaseException:  # noqa: BLE001 - preserve diagnostics and owned cleanup on interruption
            errors.append("resource-cleanup")
            r.save(
                "resource-cleanup-failure-private.json",
                {"traceback": traceback.format_exc()},
            )
    if (ROOT / "key-registration-intent.json").exists():
        try:
            before = profile("key-cleanup-profile-before")
            keys = matching_keys(before)
            assert len(keys) <= 1
            if keys:
                command(
                    "remove-only-task-key",
                    [
                        c.GCLOUD,
                        "compute",
                        "os-login",
                        "ssh-keys",
                        "remove",
                        "--key=" + keys[0]["fingerprint"],
                        "--project=" + c.PROJECT,
                        "--quiet",
                    ],
                    timeout=50,
                    required=False,
                )
            after = profile("key-cleanup-profile-after")
            assert not matching_keys(after)
            assert {
                k: v
                for k, v in before.get("sshPublicKeys", {}).items()
                if v not in keys
            } == after.get("sshPublicKeys", {})
            r.save(
                "task-key-removal-verified.json",
                {
                    "at": now().isoformat(),
                    "exact_task_key_absent": True,
                    "unrelated_keys_unchanged": True,
                },
            )
        except BaseException:  # noqa: BLE001 - preserve diagnostics and owned cleanup on interruption
            errors.append("key-cleanup")
            r.save(
                "key-cleanup-failure-private.json",
                {"traceback": traceback.format_exc()},
            )
    r.save(
        "cleanup-control-result.json",
        {
            "at": now().isoformat(),
            "errors": errors,
            "independent_absence_pending": True,
        },
    )
    print(
        json.dumps(
            {"cleanup_control_errors": errors, "independent_absence_pending": True}
        ),
        flush=True,
    )
    return errors


if __name__ == "__main__":
    try:
        initialize_and_inventory()
    except BaseException:  # noqa: BLE001 - preserve diagnostics and owned cleanup on interruption
        r.save(
            "initial-stage-failure-private.json",
            {"at": now().isoformat(), "traceback": traceback.format_exc()},
        )
        print(
            "Required initial/inventory stage failed; no retry. Cleaning up owned task resources and key.",
            flush=True,
        )
        cleanup()
        raise SystemExit(1)
