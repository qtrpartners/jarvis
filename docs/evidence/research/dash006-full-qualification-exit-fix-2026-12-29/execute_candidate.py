"""One bounded candidate verification lease; no merge or owner acceptance implied."""

import argparse
import ast
import copy
import hashlib
import json
import math
import os
import shlex
import subprocess
import time
from pathlib import Path

import coordinator_base as base
from resource_lease import (
    PREVIOUS_SECONDS,
    PREVIOUS_STARTS,
    PROPOSED_CAP_USD,
    PROPOSED_CEILING_SECONDS,
    PROVIDER_SECONDS,
    STOP_RESERVATION_SECONDS,
    TEST_STOP_SECONDS,
    model_total,
    require_receipt,
)

ROOT = Path(__file__).resolve().parent
REPO = Path("/Users/josh/Projects/jarvis-dash006-private-gcp")
BASE_FILES = [
    "provider_control.py",
    "browser_probe.py",
    "observed_hub.py",
    "observed_serve.py",
    "browser_bootstrap.py",
    "linux_case.py",
    "connect_proxy.py",
    "component_service.py",
]
EXTRA_FILES = [
    "controller_dashboard_hub.py",
    "controller_workspace_hub.py",
    "controller_workspace_models.py",
    "controller_workspace_store.py",
    "controller_dashboard_store.py",
    "candidate_hub.py",
    "candidate_serve.py",
    "exception_observer.py",
    "observer_protocol.py",
    "qualification_server.py",
    "candidate-manifest.json",
    "capture_contract.py",
    "admission_gate.py",
    "snapshot_policy.py",
    "provider_snapshot_stream.py",
    "provider_backup_candidate.py",
]


def require_plan(manifest_sha):
    require_receipt(ROOT, manifest_sha)


def verify_controller_subject(manifest):
    expected = {
        "jobs/common/dashboard/hub.py": "controller_dashboard_hub.py",
        "jobs/common/dashboard/store.py": "controller_dashboard_store.py",
        "jobs/common/workspaces/hub.py": "controller_workspace_hub.py",
        "jobs/common/workspaces/models.py": "controller_workspace_models.py",
        "jobs/common/workspaces/store.py": "controller_workspace_store.py",
    }
    assert manifest["controller_source_files"] == expected
    modules = {}
    for source, payload in expected.items():
        assert payload in manifest["payload_files"]
        modules[source.removesuffix(".py").replace("/", ".")] = {
            "path": "overlay/" + source.removeprefix("jobs/common/"),
            "sha256": manifest["files"][payload]["sha256"],
        }
    assert manifest["controller_modules"] == modules


def verify_qualified_linux_payload(manifest):
    path = ROOT.parent / "admission-installer-correction/candidate-manifest.json"
    assert path.is_file() and not path.is_symlink()
    data = path.read_bytes()
    assert (
        hashlib.sha256(data).hexdigest() == manifest["qualified_linux_manifest_sha256"]
    )
    previous = json.loads(data)
    assert (
        previous["candidate_revision"]
        == manifest["historical_linux_candidate_revision"]
    )
    additions = {
        "observer_protocol.py",
        "qualification_server.py",
        "controller_dashboard_store.py",
        "capture_contract.py",
        "admission_gate.py",
        "snapshot_policy.py",
        "provider_snapshot_stream.py",
        "provider_backup_candidate.py",
    }
    assert additions <= set(manifest["payload_files"])
    assert set(previous["payload_files"]) == set(manifest["payload_files"]) - additions
    assert (
        previous["files"]["browser_probe.py"]
        == manifest["files"]["qualified_browser_probe.py"]
    )
    for name in previous["payload_files"]:
        if name not in {
            "browser_probe.py",
            "controller_dashboard_hub.py",
            "controller_workspace_hub.py",
            "candidate_hub.py",
            "exception_observer.py",
        }:
            assert previous["files"][name] == manifest["files"][name]
    verify_browser_integration()


def verify_browser_integration():
    old = ast.parse((ROOT / "qualified_browser_probe.py").read_text())
    new = ast.parse((ROOT / "browser_probe.py").read_text())
    for node in new.body:
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "revoke_and_wait":
            branch = node.body.pop(1)
            expected = ast.parse("""if getattr(args, "observer_script", None):
    from qualification_observer import revoke_and_wait as observed_revoke
    return await observed_revoke(args, config, page, action, actor, report)
""").body[0]
            assert ast.dump(branch) == ast.dump(expected)
        if isinstance(node, ast.FunctionDef) and node.name == "main":
            addition = ast.parse('parser.add_argument("--observer-script")').body[0]
            matches = [
                entry for entry in node.body if ast.dump(entry) == ast.dump(addition)
            ]
            assert len(matches) == 1
            node.body.remove(matches[0])
    assert ast.dump(old) == ast.dump(new), "UnrelatedQualificationCodeChanged"


def completed_linux(manifest_sha, source_root=None):
    source_root = ROOT if source_root is None else source_root
    ledger = json.loads((source_root / "linux-completion.json").read_text())
    if (
        set(ledger) != {"execution_path", "sha256", "manifest_sha256"}
        or ledger["manifest_sha256"] != manifest_sha
    ):
        raise RuntimeError("LinuxCompletionMismatch")
    relative = Path(ledger["execution_path"])
    if (
        len(relative.parts) != 3
        or relative.parts[0] != "runs"
        or not __import__("re").fullmatch(
            r"candidate-qualification-linux-[0-9a-f]{32}", relative.parts[1]
        )
        or relative.parts[2] != "execution.json"
    ):
        raise RuntimeError("ForeignLinuxCompletion")
    path = source_root / relative
    if (
        path.is_symlink()
        or path.parent.is_symlink()
        or not path.resolve().is_relative_to(source_root.resolve())
        or not path.is_file()
        or hashlib.sha256(path.read_bytes()).hexdigest() != ledger["sha256"]
    ):
        raise RuntimeError("LinuxCompletionMismatch")
    value = json.loads(path.read_text())
    if not (
        value["qualified_phase"]
        and value["qualified_clients"] == ["firefox", "chrome"]
        and value["cleanup_verified"]
        and value["candidate_override_removed"]
        and value["original_scheduling_restored"]
        and value["candidate_manifest_sha256"] == manifest_sha
    ):
        raise RuntimeError("LinuxNotQualified")
    return value


def build_installation_script(remote, operation, manifest_sha):
    return (
        """import hashlib,json,pathlib
root=pathlib.Path(REMOTE)
assert root.parent==pathlib.Path('/opt/jarvis-dash005') and root.name=='dash006-client-'+OP and not root.is_symlink()
assert hashlib.sha256((root/'candidate-manifest.json').read_bytes()).hexdigest()==MANIFEST_SHA
manifest=json.loads((root/'candidate-manifest.json').read_text())
for name in manifest['payload_files']:
 binding=manifest['files'][name]
 p=root/name
 assert p.is_file() and not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest()==binding['sha256']
overlay=root/'overlay'
assert not overlay.is_symlink()
overlay.mkdir(mode=0o700,exist_ok=True)
for source,target in [('controller_dashboard_hub.py','overlay/dashboard/hub.py'),('controller_workspace_hub.py','overlay/workspaces/hub.py'),('controller_workspace_models.py','overlay/workspaces/models.py'),('controller_workspace_store.py','overlay/workspaces/store.py'),('controller_dashboard_store.py','overlay/dashboard/store.py')]:
 p=root/target
 assert p.parent.parent==overlay and not p.parent.is_symlink()
 p.parent.mkdir(mode=0o700,exist_ok=True)
 assert not p.exists() and not p.is_symlink()
 (root/source).rename(p)
print(json.dumps({'candidate_sources_installed':5,'baseline_source_edited':False}))
""".replace("REMOTE", repr(remote))
        .replace("OP", repr(operation))
        .replace("MANIFEST_SHA", repr(manifest_sha))
    )


class CandidateRun(base.Run):
    def __init__(self, client_phase="macos"):
        if client_phase != "macos":
            raise ValueError("InvalidClientPhase")
        self.client_phase = client_phase
        super().__init__("candidate-qualification-" + client_phase)
        self.duration = 1800
        self.manifest = json.loads((ROOT / "candidate-manifest.json").read_text())
        self.state.update(
            maximum_vm_seconds=PROVIDER_SECONDS,
            maximum_starts_this_run=1,
            previous_conservative_seconds=PREVIOUS_SECONDS,
            controller_revision=self.manifest["candidate_revision"],
            qualified_phase=False,
            full_DASH006_complete=False,
            scope="Exact five-module native macOS Firefox then Chrome on a new UTC day; bounded snapshot readiness and full windows; no merge or full owner acceptance",
            diagnostic_only=False,
            maximum_aggregate_node_seconds=PROPOSED_CEILING_SECONDS,
            aggregate_incremental_cap_usd=PROPOSED_CAP_USD,
        )
        self.state["candidate_manifest_sha256"] = hashlib.sha256(
            (ROOT / "candidate-manifest.json").read_bytes()
        ).hexdigest()
        self.state.pop("maximum_starts_this_diagnosis", None)
        self.save()

    def guard(self, vm):
        duration = int(vm["scheduling"]["maxRunDuration"]["seconds"])
        assert duration == self.duration
        normalized = copy.deepcopy(vm)
        normalized["scheduling"]["maxRunDuration"]["seconds"] = "1800"
        super().guard(normalized)

    def remaining(self):
        return int(TEST_STOP_SECONDS - (time.monotonic() - self.started))

    def set_schedule(self, seconds):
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
        require_plan(
            hashlib.sha256((ROOT / "candidate-manifest.json").read_bytes()).hexdigest()
        )
        assert self.client_phase == "macos"
        assert self.manifest["phase_order"] == ["macos"]
        assert self.manifest["client_order"] == ["firefox", "chrome"]
        assert self.manifest["diagnostic_only"] is False
        assert self.manifest["exception_observer"] is True
        assert self.manifest["diagnostic_canary"] is True
        assert self.manifest["maximum_run_seconds"] == PROVIDER_SECONDS
        assert self.manifest["prior_conservative_seconds"] == PREVIOUS_SECONDS
        assert self.manifest["test_stop_seconds"] == TEST_STOP_SECONDS
        for name, binding in self.manifest["files"].items():
            data = (ROOT / name).read_bytes()
            assert {
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            } == binding
        verify_controller_subject(self.manifest)
        verify_qualified_linux_payload(self.manifest)
        assert (
            PREVIOUS_SECONDS + PROVIDER_SECONDS + STOP_RESERVATION_SECONDS
            <= PROPOSED_CEILING_SECONDS
            and self.manifest["incremental_cap_usd"] == PROPOSED_CAP_USD
            and self.manifest["proposed_node_seconds_ceiling"]
            == PROPOSED_CEILING_SECONDS
            and float(model_total(PROPOSED_CEILING_SECONDS)) <= PROPOSED_CAP_USD
        )
        assert (
            self.run(["git", "-C", str(REPO), "rev-parse", "HEAD"]).strip()
            == self.manifest["candidate_revision"]
        )
        for repo_name, local_name in self.manifest["controller_source_files"].items():
            assert (ROOT / local_name).read_bytes() == subprocess.check_output(
                [
                    "git",
                    "-C",
                    str(REPO),
                    "show",
                    self.manifest["candidate_revision"] + ":" + repo_name,
                ]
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
        assert len(checks) == 50 and all(row["state"] == "SUCCESS" for row in checks)
        pr = json.loads(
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
        assert pr["headRefOid"] == self.manifest["candidate_revision"]
        base.write(
            self.output / "candidate-ci-clearance.json",
            {"head": pr["headRefOid"], "checks": checks, "owner_acceptance": False},
        )
        previous = PREVIOUS_SECONDS
        if self.client_phase == "macos":
            linux = completed_linux(
                self.manifest["qualified_linux_manifest_sha256"],
                ROOT.parent / "admission-installer-correction",
            )
            assert (
                linux["controller_revision"]
                == self.manifest["historical_linux_candidate_revision"]
            )
            assert linux["aggregate_conservative_seconds"] == 5019
            assert (
                self.manifest["qualified_linux_manifest_sha256"]
                == "86caffa016b4dbed83ea4b24d7074cb6946b7593b371b2d778a8567be25d3501"
            )
            self.state["historical_linux_candidate_revision"] = linux[
                "controller_revision"
            ]
            self.state["historical_linux_is_current_candidate_qualification"] = False
            from mac_clients import local_preflight

            base.write(
                self.output / "native-client-preflight.json", local_preflight(self)
            )
        assert (
            type(previous) is int
            and previous == PREVIOUS_SECONDS
            and previous + PROVIDER_SECONDS + STOP_RESERVATION_SECONDS
            <= PROPOSED_CEILING_SECONDS
        )
        assert os.environ.get("NODE_TLS_REJECT_UNAUTHORIZED") != "0"
        self.state["previous_conservative_seconds"] = previous
        vm = self.vm()
        self.guard(vm)
        assert vm["status"] == "TERMINATED"
        assert (
            vm.get("lastStartTimestamp")
            == self.manifest["expected_last_start_timestamp"]
        )
        assert (
            vm.get("lastStopTimestamp") == self.manifest["expected_last_stop_timestamp"]
        )
        self.state["original_scheduling"] = vm["scheduling"]
        prior_path = ROOT.parent / self.manifest["previous_execution_path"]
        assert prior_path.is_file() and not prior_path.is_symlink()
        assert (
            hashlib.sha256(prior_path.read_bytes()).hexdigest()
            == self.manifest["previous_execution_sha256"]
        )
        prior = json.loads(prior_path.read_text())
        assert prior["safe_stop_verified"] is True and prior["cleanup_errors"] == []
        assert prior["original_scheduling_restored"] is True
        assert prior["aggregate_conservative_seconds"] == PREVIOUS_SECONDS
        assert prior["operation_id"] == self.manifest["previous_operation"]
        claim = ROOT / ("one-start-" + self.client_phase + ".json")
        assert not claim.exists(), "CandidateStartAlreadyReserved"
        with claim.open("x") as stream:
            json.dump(
                {
                    "operation": self.operation,
                    "candidate": pr["headRefOid"],
                    "maximum_vm_seconds": PROVIDER_SECONDS,
                    "stop_readback_reservation_seconds": STOP_RESERVATION_SECONDS,
                    "previous_seconds": previous,
                    "original_ceiling_seconds": 3600,
                    "previous_approved_ceiling_seconds": 9000,
                    "previous_consumed_starts": PREVIOUS_STARTS,
                    "maximum_plan_total_starts": PREVIOUS_STARTS + 1,
                    "manifest_sha256": self.state["candidate_manifest_sha256"],
                    "owner_approved_ceiling_seconds": PROPOSED_CEILING_SECONDS,
                    "incremental_cap_usd": PROPOSED_CAP_USD,
                    "reserved_at": base.now(),
                    "owner_acceptance": False,
                },
                stream,
                indent=2,
            )
        claim.chmod(0o600)
        self.state["scheduling_change_attempted"] = True
        self.save()
        self.set_schedule(PROVIDER_SECONDS)
        self.state["provider_stop_reduced_to_seconds"] = PROVIDER_SECONDS
        self.state["preflight_completed_at"] = base.now()
        self.state["started_at"] = base.now()
        self.save()

    def start(self):
        super().start()
        disk = self.ssh(
            base.PREFIX
            + base.PYTHON
            + " -c "
            + shlex.quote(
                "import shutil,json;free=shutil.disk_usage('/opt/jarvis-dash005').free;assert free>=8*1024**3;print(json.dumps({'free_bytes':free,'minimum_required_bytes':8*1024**3}))"
            ),
            25,
        )
        base.write(self.output / "disk-preflight.json", json.loads(disk))
        assert (
            hashlib.sha256((ROOT / "candidate-manifest.json").read_bytes()).hexdigest()
            == self.state["candidate_manifest_sha256"]
        )
        staging = "/tmp/dash006-candidate-" + self.operation
        self.ssh("mkdir -m 700 " + shlex.quote(staging), 30)
        self.run(
            [
                base.GC,
                "compute",
                "scp",
                *[str(ROOT / name) for name in EXTRA_FILES],
                base.VM + ":" + staging + "/",
                "--tunnel-through-iap",
                *base.FLAGS,
            ],
            90,
        )
        self.ssh(
            "sudo -n mv "
            + " ".join(shlex.quote(staging + "/" + name) for name in EXTRA_FILES)
            + " "
            + shlex.quote(self.remote)
            + "/ && rmdir "
            + shlex.quote(staging),
            60,
        )
        install = build_installation_script(
            self.remote, self.operation, self.state["candidate_manifest_sha256"]
        )
        base.write(
            self.output / "candidate-overlay-install.json",
            json.loads(
                self.ssh(base.PREFIX + base.PYTHON + " -c " + shlex.quote(install), 40)
            ),
        )
        base.write(self.output / "before-candidate-cleanup.json", self.clean_app())
        self.require_admission_budget(2, "before-publication-admission.json")
        self.ssh(
            "sudo -n systemctl stop jarvis-dash005-backup.timer jarvis-dash005-hub", 25
        )
        policy = json.loads(
            self.ssh(
                base.PREFIX
                + base.PYTHON
                + " "
                + shlex.quote(self.remote + "/snapshot_policy.py")
                + " "
                + self.operation,
                35,
            )
        )
        assert policy["snapshot_policy_installed"] is True
        assert policy["dump_limit_bytes"] == 64_000_000
        base.write(self.output / "snapshot-policy-install.json", policy)
        self.state["snapshot_policy_installed"] = True
        self.save()
        self.snapshot("before-publication-backup.json")
        self.state["snapshot_readiness_verified_before_publication"] = True
        self.save()
        override = (
            "/run/systemd/system/jarvis-dash005-hub.service.d/dash006-candidate-"
            + self.operation
            + ".conf"
        )
        self.state["owned_candidate_override"] = override
        self.save()
        content = (
            "[Service]\nExecStart=\nExecStart="
            + base.PYTHON
            + " "
            + self.remote
            + "/candidate_serve.py\nEnvironment=PYTHONPATH="
            + self.remote
            + ":/opt/jarvis-dash005/source:/opt/jarvis-dash005\nStandardOutput=append:"
            + self.remote
            + "/private-candidate-hub.log\nStandardError=inherit\n"
        )
        code = (
            "import pathlib;p=pathlib.Path("
            + repr(override)
            + ");p.parent.mkdir(parents=True,exist_ok=True);assert not p.exists();p.write_text("
            + repr(content)
            + ")"
        )
        self.ssh(
            "sudo -n systemctl stop jarvis-dash005-hub && "
            + base.PREFIX
            + base.PYTHON
            + " -c "
            + shlex.quote(code)
            + " && sudo -n systemctl daemon-reload && sudo -n systemctl start jarvis-dash005-hub",
            90,
        )
        ready = "import ssl,urllib.request;r=urllib.request.urlopen('https://dash005.jarvis.internal/hub/login',context=ssl.create_default_context(cafile='/run/dash005-tls/ca.pem'),timeout=10);assert r.status==200"
        deadline = time.monotonic() + 60
        while True:
            try:
                self.ssh(base.PREFIX + base.PYTHON + " -c " + shlex.quote(ready), 20)
                break
            except RuntimeError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(1)
        self.controller_proof("initial-loaded-controller.json")
        self.verify_active_capture()

    def require_admission_budget(self, browsers, filename):
        assert browsers in {1, 2}
        result = json.loads(
            self.ssh(
                base.PREFIX
                + base.PYTHON
                + " "
                + shlex.quote(self.remote + "/admission_gate.py")
                + " "
                + str(browsers),
                40,
            )
        )
        assert result["server_utc_day"] == "2026-12-30" and result["scope"] == "dev"
        assert (
            result["read_only"] is True
            and result["quota_and_history_unchanged"] is True
        )
        base.write(self.output / filename, result)
        return result

    def snapshot(self, filename):
        command = (
            "sudo -n timeout --kill-after=2s 130s env PYTHONPATH=/opt/jarvis-dash005/source:/opt/jarvis-dash005 "
            + base.PYTHON
            + " /opt/jarvis-dash005/provider_backup.py snapshot"
        )
        proof = json.loads(self.ssh(command, 135))
        assert proof["bounded_streaming_dump"] is True
        assert proof["sql_dump_limit_bytes"] == 64_000_000
        assert 0 < proof["sql_dump_bytes"] <= 64_000_000
        assert 0 < proof["bytes"] <= 69_000_000
        assert proof["generation_metadata_readback_verified"] is True
        assert proof["existing_backup_contents_read"] is False
        assert proof["instance_id"] == "6192284370663884062"
        assert proof["source_revision"] == base.SOURCE
        assert (
            proof["snapshot_policy_source_sha256"]
            == self.manifest["files"]["provider_snapshot_stream.py"]["sha256"]
        )
        assert proof["bucket"] == "qtr-jarvis-stage-dash005-20261228"
        base.write(self.output / filename, proof)
        return proof

    def verify_active_capture(self):
        # One synthetic500, isolated from browser observations, proves the hook
        # executes in the actual Hub process even with its custom error renderer.
        canary = """import json,ssl,urllib.request,urllib.error
try:
 urllib.request.urlopen('https://dash005.jarvis.internal/hub/dash006-capture-canary',context=ssl.create_default_context(cafile='/run/dash005-tls/ca.pem'),timeout=10)
except urllib.error.HTTPError as error:
 assert error.code==500
 print(json.dumps({'synthetic_canary_status':500}))
else:raise AssertionError('SyntheticCanaryDidNotFail')
"""
        receipt = json.loads(
            self.ssh(base.PREFIX + base.PYTHON + " -c " + shlex.quote(canary), 25)
        )
        assert receipt == {"synthetic_canary_status": 500}
        self.collect_capture("live-canary-capture.json")
        self.state["active_capture_verified"] = True
        self.save()

    def collect_capture(self, filename):
        from capture_contract import validate_capture

        value = json.loads(
            self.ssh(
                base.PREFIX
                + base.PYTHON
                + " "
                + shlex.quote(self.remote + "/capture_contract.py")
                + " "
                + shlex.quote(self.remote),
                25,
            )
        )
        validate_capture(
            value,
            self.state["controller_pid"],
            self.manifest["files"]["exception_observer.py"]["sha256"],
        )
        base.write(self.output / filename, value)
        return value

    def controller_proof(self, filename):
        proof = json.loads(
            self.ssh(
                "sudo -n cat "
                + shlex.quote(self.remote + "/loaded-controller-proof.json"),
                25,
            )
        )
        assert set(proof) == {"candidate_revision", "modules", "pid"}
        assert proof["candidate_revision"] == self.manifest["candidate_revision"]
        assert proof["modules"] == {
            name: value["sha256"]
            for name, value in self.manifest["controller_modules"].items()
        }
        pid = int(
            self.ssh(
                "sudo -n systemctl show jarvis-dash005-hub --property=MainPID --value",
                20,
            ).strip()
        )
        assert proof["pid"] == pid and pid > 0
        if "controller_pid" in self.state:
            assert self.state["controller_pid"] == pid, "ControllerRestarted"
        self.state["controller_pid"] = pid
        self.save()
        base.write(self.output / filename, proof)

    def linux(self):
        if self.client_phase == "macos":
            from mac_clients import qualify

            return qualify(self)
        completed = []
        for browser in ["firefox", "chrome"]:
            if self.remaining() < 420:
                self.state["budget_stopped_before_browser"] = browser
                self.save()
                break
            self.controller_proof("before-" + browser + "-controller.json")
            base.write(
                self.output / ("before-" + browser + "-cleanup.json"), self.clean_app()
            )
            runtime = min(480, self.remaining() - 50)
            limit = min(400, runtime - 40)
            unit = "jarvis-dash006-client-" + self.operation + "-" + browser
            try:
                command = (
                    "sudo -n systemd-run --collect --wait --pipe --unit="
                    + unit
                    + " --property=KillMode=control-group --property=RuntimeMaxSec="
                    + str(runtime)
                    + " env PYTHONPATH=/opt/jarvis-dash005/source:/opt/jarvis-dash005 "
                    + base.PYTHON
                    + " "
                    + shlex.quote(self.remote + "/linux_case.py")
                    + " "
                    + self.operation
                    + " "
                    + browser
                    + " --limit "
                    + str(limit)
                )
                self.ssh(command, runtime + 20)
            finally:
                try:
                    self.ssh("sudo -n systemctl stop " + unit, 20)
                except base.ERRORS:
                    pass
                try:
                    value = json.loads(
                        self.ssh(
                            "sudo -n cat "
                            + shlex.quote(self.remote + "/controlled-exceptions.json"),
                            20,
                        )
                    )
                    base.write(self.output / "controlled-exceptions.json", value)
                except base.ERRORS:
                    pass
                for filename in [
                    "controlled-result.json",
                    "browser-result.json",
                    "reopen-progress.json",
                ]:
                    try:
                        value = json.loads(
                            self.ssh(
                                "sudo -n cat "
                                + shlex.quote(
                                    self.remote + "/linux-" + browser + "/" + filename
                                ),
                                25,
                            )
                        )
                        base.write(self.output / (browser + "-" + filename), value)
                    except base.ERRORS:
                        pass
                base.write(
                    self.output / ("after-" + browser + "-cleanup.json"),
                    self.clean_app(),
                )
            result = json.loads(
                (self.output / (browser + "-controlled-result.json")).read_text()
            )
            assert (
                result["qualified_client_slice"]
                and not result["client_fixture_cleanup_errors"]
                and not result["cleanup_errors"]
            )
            self.controller_proof("after-" + browser + "-controller.json")
            completed.append(browser)
        self.state["qualified_clients"] = completed
        self.state["qualified_phase"] = completed == ["firefox", "chrome"]
        self.save()

    def cleanup(self):
        failures = []
        if self.state.get("active_capture_verified") and self.state.get(
            "owned_candidate_override"
        ):
            try:
                self.collect_capture("before-operation-cleanup-capture.json")
                self.state["capture_collected_before_operation_cleanup"] = True
            except base.ERRORS as error:
                failures.append("CaptureCollection:" + type(error).__name__)
        if self.client_phase == "macos":
            from mac_clients import cleanup_local_outputs

            local_errors = cleanup_local_outputs(self)
            failures.extend(local_errors)
            self.state["local_fixture_cleanup_verified"] = not local_errors
        if self.state.get("owned_candidate_override"):
            try:
                override = self.state["owned_candidate_override"]
                assert (
                    override
                    == "/run/systemd/system/jarvis-dash005-hub.service.d/dash006-candidate-"
                    + self.operation
                    + ".conf"
                )
                code = (
                    "import pathlib;p=pathlib.Path("
                    + repr(override)
                    + ");p.unlink(missing_ok=True)"
                )
                self.ssh(
                    "sudo -n systemctl stop jarvis-dash005-hub && "
                    + base.PREFIX
                    + base.PYTHON
                    + " -c "
                    + shlex.quote(code)
                    + " && sudo -n systemctl daemon-reload",
                    60,
                )
                self.state["candidate_override_removed"] = True
            except base.ERRORS as error:
                failures.append("CandidateOverride:" + type(error).__name__)
        if self.state.get("scheduling_change_attempted"):
            try:
                vm = self.vm()
                self.duration = int(vm["scheduling"]["maxRunDuration"]["seconds"])
                assert self.duration in {PROVIDER_SECONDS, 1800}
                self.guard(vm)
            except base.ERRORS as error:
                failures.append("ScheduleReadback:" + type(error).__name__)
        super().cleanup()
        failures += self.state["cleanup_errors"]
        if self.state.get("scheduling_change_attempted"):
            try:
                vm = self.vm()
                self.guard(vm)
                assert vm["status"] == "TERMINATED"
                if self.duration != 1800:
                    self.set_schedule(1800)
                vm = self.vm()
                self.guard(vm)
                assert vm["status"] == "TERMINATED"
                base.write(
                    self.output / "restored-stopped-vm.json",
                    {
                        "id": vm["id"],
                        "status": vm["status"],
                        "scheduling": vm["scheduling"],
                        "lastStartTimestamp": vm.get("lastStartTimestamp"),
                        "lastStopTimestamp": vm.get("lastStopTimestamp"),
                    },
                )
                assert vm["scheduling"] == self.state["original_scheduling"]
                self.state["original_scheduling_restored"] = True
            except base.ERRORS as error:
                failures.append("ScheduleRestore:" + type(error).__name__)
        self.state["cleanup_errors"] = failures
        self.state["cleanup_verified"] = not failures
        self.state["resource_cleanup_verified"] = all(
            self.state.get(key) is True
            for key in [
                "local_fixture_cleanup_verified",
                "owned_viewer_cleanup_verified",
                "owned_operation_cleanup_verified",
                "original_scheduling_restored",
            ]
        ) and bool(self.state.get("vm_terminated_at"))
        self.state["snapshot_readiness_verified"] = (
            self.state.get("snapshot_readiness_verified_before_publication") is True
            and self.state.get("final_snapshot_verified") is True
        )
        if self.state.get("vm_terminated_at"):
            import datetime

            elapsed = math.ceil(
                (
                    datetime.datetime.fromisoformat(self.state["vm_terminated_at"])
                    - datetime.datetime.fromisoformat(self.state["started_at"])
                ).total_seconds()
            )
            self.state["conservative_lease_seconds"] = elapsed
            self.state["aggregate_conservative_seconds"] = (
                self.state["previous_conservative_seconds"] + elapsed
            )


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["macos"], default="macos")
    args = parser.parse_args()
    require_plan(
        hashlib.sha256((ROOT / "candidate-manifest.json").read_bytes()).hexdigest()
    )
    attempt = CandidateRun(args.phase)
    try:
        attempt.start()
        attempt.linux()
    except base.ERRORS as error:
        attempt.state["error_type"] = type(error).__name__
        attempt.state["error_code"] = (
            str(error)
            if __import__("re").fullmatch("[A-Za-z0-9]+", str(error))
            else "SeePrivateLog"
        )
    finally:
        attempt.cleanup()
        attempt.state["completed_at"] = base.now()
        attempt.save()
        print(json.dumps(attempt.state), flush=True)
        if (
            args.phase == "linux"
            and attempt.state["qualified_phase"]
            and attempt.state["cleanup_verified"]
        ):
            path = attempt.output / "execution.json"
            base.write(
                ROOT / "linux-completion.json",
                {
                    "execution_path": str(path.relative_to(ROOT)),
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "manifest_sha256": attempt.state["candidate_manifest_sha256"],
                },
            )
    return (
        0
        if all(
            attempt.state.get(key) is True
            for key in (
                "qualified_phase",
                "cleanup_verified",
                "snapshot_readiness_verified",
                "resource_cleanup_verified",
            )
        )
        and not attempt.state.get("error_type")
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
