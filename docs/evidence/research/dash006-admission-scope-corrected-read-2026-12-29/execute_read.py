"""One explicitly approved read-only ledger start; no admission or workload retry."""

import hashlib
import json
import math
import os
import shlex
import time
from datetime import datetime
from pathlib import Path

import frozen_base as base

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "manifest.json"


def receipt(sha):
    return {
        "owner_explicit_corrected_admission_scope_read_start": True,
        "maximum_starts": 1,
        "maximum_provider_seconds": 250,
        "previous_consumed_starts": 14,
        "maximum_plan_total_starts": 15,
        "aggregate_seconds_ceiling": 9000,
        "incremental_cap_usd": 2.35,
        "read_only_admission_and_session_aggregates": True,
        "no_admission_publication_browser_or_backup_actions": True,
        "automatic_browser_or_publication_retry": False,
        "manifest_sha256": sha,
    }


def require_owner(sha):
    path = ROOT / "owner-start.json"
    if not path.is_file() or path.is_symlink():
        raise RuntimeError("OwnerCorrectedScopeReadStartRequired")
    value = json.loads(path.read_text())
    expected = receipt(sha)
    if value != expected or any(
        type(value[k]) is not type(v) for k, v in expected.items()
    ):
        raise RuntimeError("OwnerCorrectedScopeReadStartRequired")


class LedgerRead(base.Run):
    def __init__(self):
        super().__init__("admission-scope-corrected-read")
        self.manifest = json.loads(MANIFEST.read_text())
        self.duration = 1800
        self.state.update(
            scope="read-only admission ledger aggregates; no mutation or retry",
            previous_conservative_seconds=8475,
            maximum_vm_seconds=250,
            maximum_aggregate_node_seconds=9000,
            aggregate_incremental_cap_usd=2.35,
            maximum_starts_this_run=1,
            manifest_sha256=hashlib.sha256(MANIFEST.read_bytes()).hexdigest(),
            diagnosed_operation=self.manifest["target_operation"],
            new_snapshot_created=False,
            snapshot_guard_changed=False,
            full_DASH006_complete=False,
            qualified_phase=False,
        )
        self.save()

    def guard(self, vm):
        value = json.loads(json.dumps(vm))
        assert int(value["scheduling"]["maxRunDuration"]["seconds"]) == self.duration
        value["scheduling"]["maxRunDuration"]["seconds"] = "1800"
        super().guard(value)

    def schedule(self, seconds):
        assert seconds in {250, 1800}
        self.run(
            [
                base.GC,
                "compute",
                "instances",
                "set-scheduling",
                base.VM,
                *base.FLAGS,
                "--max-run-duration=" + str(seconds) + "s",
                "--instance-termination-action=STOP",
                "--no-restart-on-failure",
            ],
            90,
        )
        self.duration = seconds
        self.guard(self.vm())

    def preflight(self):
        require_owner(self.state["manifest_sha256"])
        m = self.manifest
        assert m["target_operation"] == "5d80e91105d345ee8e12b0923d9cd290"
        reserved = (
            m["previous_seconds"] + m["provider_seconds"] + m["stop_readback_seconds"]
        )
        assert (
            m["previous_seconds"] == 8475
            and m["provider_seconds"] == 250
            and m["stop_readback_seconds"] == 120
        )
        assert reserved == 8845 and reserved <= m["aggregate_ceiling_seconds"] == 9000
        for name, binding in m["files"].items():
            data = (ROOT / name).read_bytes()
            assert binding == {
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        prior_path = ROOT.parent / m["prior_execution_path"]
        assert not prior_path.is_symlink()
        assert (
            hashlib.sha256(prior_path.read_bytes()).hexdigest()
            == m["prior_execution_sha256"]
        )
        prior = json.loads(prior_path.read_text())
        assert (
            prior["operation_id"] == m["prior_operation"]
            and prior["aggregate_conservative_seconds"] == 8475
        )
        assert prior["safe_stop_verified"] is True and prior["cleanup_errors"] == []
        assert prior["original_scheduling_restored"] is True
        assert (
            self.run(["git", "-C", m["source_worktree"], "rev-parse", "HEAD"]).strip()
            == m["candidate"]
        )
        checks = json.loads(
            self.run(
                [
                    "gh",
                    "pr",
                    "checks",
                    "160",
                    "--repo",
                    "qtrpartners/jarvis",
                    "--json",
                    "name,state,link",
                ]
            )
        )
        assert len(checks) == 50 and all(x["state"] == "SUCCESS" for x in checks)
        head = json.loads(
            self.run(
                [
                    "gh",
                    "pr",
                    "view",
                    "160",
                    "--repo",
                    "qtrpartners/jarvis",
                    "--json",
                    "headRefOid",
                ]
            )
        )
        assert head["headRefOid"] == m["candidate"]
        base.write(
            self.output / "candidate-ci-clearance.json",
            {"head": head["headRefOid"], "checks": checks},
        )
        vm = self.vm()
        self.guard(vm)
        assert vm["status"] == "TERMINATED"
        assert (
            vm["lastStartTimestamp"] == m["expected_last_start_timestamp"]
            and vm["lastStopTimestamp"] == m["expected_last_stop_timestamp"]
        )
        self.state["original_scheduling"] = vm["scheduling"]
        claim = ROOT / "one-start-corrected-scope.json"
        with claim.open("x") as stream:
            json.dump(
                {
                    "operation": self.operation,
                    "target": m["target_operation"],
                    "manifest": self.state["manifest_sha256"],
                    "previous_seconds": 8475,
                    "provider_seconds": 250,
                    "stop_reservation_seconds": 120,
                    "reserved_at": base.now(),
                },
                stream,
                indent=2,
            )
        claim.chmod(0o600)
        self.state["scheduling_change_attempted"] = True
        self.save()
        self.schedule(250)

    def execute(self):
        self.preflight()
        self.state["started_at"] = base.now()
        self.started = time.monotonic()
        self.state["vm_start_attempted"] = True
        self.save()
        self.run([base.GC, "compute", "instances", "start", base.VM, *base.FLAGS], 120)
        self.guard(self.vm())
        end = time.monotonic() + 80
        while True:
            try:
                self.ssh("true", 15)
                break
            except base.ERRORS:
                if time.monotonic() >= end:
                    raise TimeoutError("OwnedSSHNotReady")
                time.sleep(2)
        self.ssh(
            "sudo -n systemctl stop jarvis-dash005-backup.timer jarvis-dash005-hub", 30
        )
        if time.monotonic() - self.started > 100:
            raise RuntimeError("InsufficientLedgerReadWindow")
        code = (ROOT / "read_ledger.py").read_text() + "\nmain()\n"
        result = json.loads(
            self.ssh(base.PREFIX + base.PYTHON + " -c " + shlex.quote(code), 45)
        )
        assert (
            result["read_only"] is True
            and result["charges_quotas_and_policies_unchanged"] is True
        )
        base.write(self.output / "admission-ledger-evidence.json", result)
        self.state["ledger_read_complete"] = True
        self.save()

    def finish(self):
        failures = []
        if self.state.get("vm_start_attempted"):
            try:
                self.run(
                    [
                        base.GC,
                        "compute",
                        "instances",
                        "stop",
                        base.VM,
                        *base.FLAGS,
                        "--quiet",
                    ],
                    90,
                )
            except base.ERRORS as error:
                failures.append("VMStop:" + type(error).__name__)
        if self.state.get("scheduling_change_attempted"):
            try:
                vm = self.vm()
                self.duration = int(vm["scheduling"]["maxRunDuration"]["seconds"])
                assert self.duration in {250, 1800}
                self.guard(vm)
                assert vm["status"] == "TERMINATED"
                self.state["vm_terminated_at"] = base.now()
                if self.duration != 1800:
                    self.schedule(1800)
                vm = self.vm()
                self.guard(vm)
                assert (
                    vm["status"] == "TERMINATED"
                    and vm["scheduling"] == self.state["original_scheduling"]
                )
                base.write(
                    self.output / "restored-stopped-vm.json",
                    {
                        k: vm[k]
                        for k in [
                            "id",
                            "name",
                            "status",
                            "scheduling",
                            "lastStartTimestamp",
                            "lastStopTimestamp",
                        ]
                    },
                )
                self.state["original_scheduling_restored"] = True
            except base.ERRORS as error:
                failures.append("StopReadbackRestore:" + type(error).__name__)
        self.state["cleanup_errors"] = failures
        self.state["safe_stop_verified"] = (
            not failures and self.state.get("original_scheduling_restored") is True
        )

        if self.state.get("vm_terminated_at"):
            seconds = math.ceil(
                (
                    datetime.fromisoformat(self.state["vm_terminated_at"])
                    - datetime.fromisoformat(self.state["started_at"])
                ).total_seconds()
            )
            self.state.update(
                conservative_lease_seconds=seconds,
                aggregate_conservative_seconds=8475 + seconds,
            )
        self.state["completed_at"] = base.now()
        self.save()


def main():
    os.umask(0o077)
    require_owner(hashlib.sha256(MANIFEST.read_bytes()).hexdigest())
    run = LedgerRead()
    try:
        run.execute()
    except base.ERRORS as error:
        run.state["error_type"] = type(error).__name__
        run.state["error_code"] = (
            str(error)
            if __import__("re").fullmatch("[A-Za-z0-9]+", str(error))
            else "SeePrivateLog"
        )
    finally:
        run.finish()
    print(json.dumps(run.state))
    return (
        0
        if run.state.get("ledger_read_complete") and run.state["safe_stop_verified"]
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
