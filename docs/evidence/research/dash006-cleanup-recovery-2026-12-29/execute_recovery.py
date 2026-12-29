"""One explicitly approved cleanup/metadata start; no browser or publication retry."""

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
        "owner_explicit_cleanup_metadata_start": True,
        "maximum_starts": 1,
        "maximum_provider_seconds": 400,
        "previous_consumed_starts": 12,
        "maximum_plan_total_starts": 13,
        "aggregate_seconds_ceiling": 9000,
        "incremental_cap_usd": 2.35,
        "read_only_publication_failure_metadata": True,
        "server_side_dump_size_metadata_only": True,
        "remove_only_failed_task_residue_without_new_snapshot": True,
        "automatic_browser_or_publication_retry": False,
        "manifest_sha256": sha,
    }


def require_owner(sha):
    path = ROOT / "owner-start.json"
    if not path.is_file() or path.is_symlink():
        raise RuntimeError("OwnerCleanupStartRequired")
    value = json.loads(path.read_text())
    expected = receipt(sha)
    if value != expected or any(
        type(value[k]) is not type(v) for k, v in expected.items()
    ):
        raise RuntimeError("OwnerCleanupStartRequired")


class Recovery(base.Run):
    def __init__(self):
        super().__init__("cleanup-metadata")
        self.manifest = json.loads(MANIFEST.read_text())
        self.duration = 1800
        self.state.update(
            scope="one failed-task cleanup and read-only metadata only",
            previous_conservative_seconds=8284,
            maximum_vm_seconds=400,
            maximum_aggregate_node_seconds=9000,
            aggregate_incremental_cap_usd=2.35,
            maximum_starts_this_run=1,
            manifest_sha256=hashlib.sha256(MANIFEST.read_bytes()).hexdigest(),
            cleanup_target_operation=self.manifest["target_operation"],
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
        assert seconds in {400, 1800}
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
        assert m["target_operation"] == "e7581b60383445f2a980d2d0af9338e3"
        reserved = (
            m["previous_seconds"] + m["provider_seconds"] + m["stop_readback_seconds"]
        )
        assert (
            m["previous_seconds"] == 8284
            and m["provider_seconds"] == 400
            and m["stop_readback_seconds"] == 120
        )
        assert reserved == 8804 and reserved <= m["aggregate_ceiling_seconds"] == 9000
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
            prior["operation_id"] == m["target_operation"]
            and prior["aggregate_conservative_seconds"] == 8284
        )
        assert prior["cleanup_verified"] is False and prior["cleanup_errors"] == [
            "OwnedCleanup:RuntimeError"
        ]
        assert (
            prior["candidate_override_removed"] is True
            and prior["original_scheduling_restored"] is True
        )
        assert prior["capture_collected_before_operation_cleanup"] is True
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
        claim = ROOT / "one-start-cleanup.json"
        with claim.open("x") as stream:
            json.dump(
                {
                    "operation": self.operation,
                    "target": m["target_operation"],
                    "manifest": self.state["manifest_sha256"],
                    "previous_seconds": 8284,
                    "provider_seconds": 400,
                    "stop_reservation_seconds": 120,
                    "reserved_at": base.now(),
                },
                stream,
                indent=2,
            )
        claim.chmod(0o600)
        self.state["scheduling_change_attempted"] = True
        self.save()
        self.schedule(400)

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
        if time.monotonic() - self.started > 180:
            raise RuntimeError("InsufficientCleanupWindow")
        m = self.manifest
        code = (
            (ROOT / "remote_cleanup.py").read_text()
            + "\nfrom provider_runtime import metadata\nassert metadata('project/project-id')=='qtr-jarvis-stage' and metadata('instance/id')=='6192284370663884062'\nprint(json.dumps(recover(TARGET,SHA,STARTED,COMPLETED)))\n"
        )
        code = code.replace("recover(TARGET,SHA,STARTED,COMPLETED)", repr_call(m))
        result = json.loads(
            self.ssh(base.PREFIX + base.PYTHON + " -c " + shlex.quote(code), 100)
        )
        base.write(self.output / "recovery-metadata.json", result)
        self.state["owned_operation_removed"] = (
            result.get("owned_cleanup", {}).get("operation_directory_removed") is True
        )
        self.state["recovery_metadata_errors"] = result["errors"]
        self.save()
        base.write(self.output / "final-owned-cleanup.json", self.clean_app())
        self.state["viewer_cleanup_verified"] = True
        if not self.state["owned_operation_removed"]:
            raise RuntimeError("FailedTaskResidueUnresolved")
        self.state["recovery_complete"] = not result["errors"]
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
                assert self.duration in {400, 1800}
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
        self.state["resource_cleanup_verified"] = (
            not failures
            and self.state.get("owned_operation_removed") is True
            and self.state.get("viewer_cleanup_verified") is True
            and self.state.get("original_scheduling_restored") is True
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
                aggregate_conservative_seconds=8284 + seconds,
            )
        self.state["completed_at"] = base.now()
        self.save()


def repr_call(manifest):
    return (
        "recover("
        + ",".join(
            repr(manifest[k])
            for k in [
                "target_operation",
                "backup_source_sha256",
                "failed_started_at",
                "failed_completed_at",
            ]
        )
        + ")"
    )


def main():
    os.umask(0o077)
    require_owner(hashlib.sha256(MANIFEST.read_bytes()).hexdigest())
    run = Recovery()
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
        if run.state.get("recovery_complete") and run.state["resource_cleanup_verified"]
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
