"""Execute one owner-authorized half-hour lease and always clean up/stop it."""

import argparse
import base64
import datetime
import hashlib
import json
import os
import shlex
import signal
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

import connect_proxy

ROOT = Path(__file__).resolve().parent
GC = "/Users/josh/.local/share/jarvis-bootstrap/tools/google-cloud-sdk/bin/gcloud"
VM = "dash005-20261228"
SOURCE = "d50690b81d07510b22980cb3d6c93a938ac43031"
IMAGE = "us-central1-docker.pkg.dev/qtr-jarvis-stage/dash005-20261228/core@sha256:04c72cf1ef58a1bc7a0eeff73d6cbd09db5dd6caeab17cb82b666565c0c1cd31"
MAIN = "b27290f1f72a8fc8d67265fe7f82706b4f1682e2"
FLAGS = ["--project=qtr-jarvis-stage", "--zone=us-central1-a", "--quiet"]
PREFIX = "sudo -n env PYTHONPATH=/opt/jarvis-dash005/source:/opt/jarvis-dash005 "
PYTHON = "/opt/jarvis-dash005/source/.venv/bin/python"
ERRORS = (
    AssertionError,
    OSError,
    ValueError,
    KeyError,
    TypeError,
    RuntimeError,
    TimeoutError,
    subprocess.SubprocessError,
)


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")
    path.chmod(0o600)


def stop_process(process):
    if process is None or process.poll() is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=8)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=8)
    except ProcessLookupError:
        process.wait(timeout=8)


class Run:
    def __init__(self, phase):
        self.phase = phase
        self.operation = uuid.uuid4().hex
        self.output = ROOT / "runs" / (phase + "-" + self.operation)
        self.output.mkdir(mode=0o700, parents=True)
        self.remote = "/opt/jarvis-dash005/dash006-client-" + self.operation
        self.state = {
            "operation_id": self.operation,
            "phase": phase,
            "started_at": now(),
            "source_revision": SOURCE,
            "image": IMAGE,
            "maximum_vm_seconds": 1800,
            "maximum_starts_this_diagnosis": 1,
            "maximum_aggregate_node_seconds": 3600,
            "aggregate_incremental_cap_usd": 2,
            "windows_held": True,
            "vm_start_attempted": False,
            "qualified_phase": False,
            "cleanup_verified": False,
            "owner_acceptance": False,
        }
        self.started = None
        self.log_index = 0
        self.tunnel = self.proxy = self.proxy_thread = None

    def save(self):
        write(self.output / "execution.json", self.state)

    def run(self, args, timeout=90):
        self.log_index += 1
        process = subprocess.Popen(
            args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True
        )
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.communicate(timeout=8)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.communicate()
            raise
        reply = subprocess.CompletedProcess(args, process.returncode, stdout, stderr)
        (self.output / ("private-command-" + str(self.log_index) + ".log")).write_bytes(
            reply.stdout + b"\n" + reply.stderr
        )
        if reply.returncode:
            raise RuntimeError("CommandFailure" + str(self.log_index))
        return reply.stdout.decode()

    def vm(self):
        return json.loads(
            self.run(
                [GC, "compute", "instances", "describe", VM, *FLAGS, "--format=json"]
            )
        )

    def guard(self, vm):
        assert vm["id"] == "6192284370663884062"
        assert vm["name"] == VM and vm["machineType"].endswith("/e2-standard-16")
        assert len(vm["disks"]) == 1 and vm["disks"][0]["source"].endswith(
            "/disks/dash005-20261228-validation"
        )
        assert vm["networkInterfaces"][0]["networkIP"] == "10.253.120.10"
        schedule = vm["scheduling"]
        assert (
            schedule["instanceTerminationAction"] == "STOP"
            and not schedule["automaticRestart"]
        )
        assert int(schedule["maxRunDuration"]["seconds"]) == 1800
        meta = {v["key"]: v.get("value") for v in vm["metadata"]["items"]}
        assert (
            meta["dash005-source-revision"] == SOURCE
            and meta["dash005-runtime-image"] == IMAGE
        )

    def ssh(self, command, timeout=90):
        return self.run(
            [
                GC,
                "compute",
                "ssh",
                VM,
                "--tunnel-through-iap",
                *FLAGS,
                "--command=" + command,
                "--ssh-flag=-oConnectTimeout=10",
            ],
            timeout,
        )

    def preflight(self):
        manifest = json.loads((ROOT / "review-manifest.json").read_text())
        for name, expected in manifest["files"].items():
            data = (ROOT / name).read_bytes()
            assert {
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            } == expected
        self.guard(self.vm())
        assert self.vm()["status"] == "TERMINATED"
        assert (
            self.run(
                ["gh", "api", "repos/qtrpartners/jarvis/commits/main", "--jq", ".sha"]
            ).strip()
            == MAIN
        )
        checks = json.loads(
            self.run(
                [
                    "gh",
                    "api",
                    "repos/qtrpartners/jarvis/commits/"
                    + MAIN
                    + "/check-runs?per_page=100",
                ]
            )
        )
        assert checks["total_count"] == 50 and all(
            c["conclusion"] == "success" for c in checks["check_runs"]
        )
        write(
            self.output / "main-ci-clearance.json",
            {"main": MAIN, "checked_at": now(), "checks": checks["check_runs"]},
        )
        prior = ROOT.parent / "private-gcp-plan" / "runs"
        paths = [
            prior / "linux-f9fd3f8c80474a6fb5e4999b976ced4b/execution.json",
            prior / "combined-b1844697d5ac445980460b859388213f/execution.json",
            prior / "continuation-v4-58689018d24544208e13842b66bbc5e5/execution.json",
        ]
        seconds = 0
        for path in paths:
            receipt = json.loads(path.read_text())
            assert receipt["vm_terminated_at"]
            seconds += __import__("math").ceil(
                (
                    datetime.datetime.fromisoformat(receipt["vm_terminated_at"])
                    - datetime.datetime.fromisoformat(receipt["started_at"])
                ).total_seconds()
            )
        assert seconds + 1800 <= 3600
        assert json.loads(paths[-1].read_text())["cleanup_verified"]
        reservation = ROOT / "one-start-reservation.json"
        assert not reservation.exists(), "DiagnosisStartAlreadyReserved"
        write(
            reservation,
            {
                "operation": self.operation,
                "reserved_at": now(),
                "previous_seconds": seconds,
                "maximum_additional_seconds": 1800,
                "aggregate_ceiling_seconds": 3600,
                "incremental_cap_usd": 2,
                "authority": "Current owner instruction to complete updated-viewer diagnosis before qualification",
            },
        )
        self.state["previous_conservative_seconds"] = seconds
        self.state["review_manifest_sha256"] = hashlib.sha256(
            (ROOT / "review-manifest.json").read_bytes()
        ).hexdigest()
        self.save()

    def start(self):
        self.preflight()
        self.state["vm_start_attempted"] = True
        self.started = time.monotonic()
        self.save()
        self.run([GC, "compute", "instances", "start", VM, *FLAGS], 180)
        self.guard(self.vm())
        deadline = time.monotonic() + 120
        while True:
            try:
                self.ssh("true", 20)
                break
            except (RuntimeError, subprocess.TimeoutExpired):
                if time.monotonic() >= deadline:
                    raise TimeoutError("OwnedSSHNotReady") from None
                time.sleep(4)
        self.ssh(
            "sudo -n systemctl stop jarvis-dash005-backup.timer && sudo -n systemctl start jarvis-dash005-hub"
        )
        files = [
            "provider_control.py",
            "browser_probe.py",
            "observed_hub.py",
            "observed_serve.py",
            "browser_bootstrap.py",
            "linux_case.py",
            "connect_proxy.py",
            "component_service.py",
        ]
        self.ssh("sudo -n mkdir -m 700 " + shlex.quote(self.remote))
        staging = "/tmp/dash006-upload-" + self.operation
        self.ssh("mkdir -m 700 " + shlex.quote(staging))
        upload = self.run(
            [
                GC,
                "compute",
                "scp",
                *[str(ROOT / name) for name in files],
                VM + ":" + staging + "/",
                "--tunnel-through-iap",
                *FLAGS,
            ],
            120,
        )
        del upload
        self.ssh(
            "sudo -n mv "
            + " ".join(shlex.quote(staging + "/" + name) for name in files)
            + " "
            + shlex.quote(self.remote)
            + "/ && rmdir "
            + shlex.quote(staging)
        )
        ready = """import ssl,time,urllib.request,urllib.error
end=time.monotonic()+120
while True:
 try:
  with urllib.request.urlopen('https://dash005.jarvis.internal/hub/login',context=ssl.create_default_context(cafile='/run/dash005-tls/ca.pem'),timeout=5) as response: assert response.status==200
  print('private_tls_hub_ready');break
 except (FileNotFoundError,urllib.error.URLError):
  if time.monotonic()>=end:raise TimeoutError('PrivateTLSHubNotReady')
  time.sleep(1)
"""
        self.ssh(PREFIX + PYTHON + " -c " + shlex.quote(ready), 140)
        self.state["private_tls_hub_ready_at"] = now()
        self.save()

    def clean_app(self):
        text = self.ssh(
            PREFIX + PYTHON + " /opt/jarvis-dash005/provider_cleanup.py", 90
        )
        result = json.loads(text)
        assert result["cleanup"] == {"containers": 0, "networks": 0, "home_images": 0}
        assert (
            result["live_registry_sessions"] == 0
            and result["final_state"] == "unpublished"
        )
        return result

    def remaining(self):
        return int(1500 - (time.monotonic() - self.started))

    def linux(self):
        for browser in getattr(self, "selected_linux_browsers", ["chrome", "firefox"]):
            assert self.remaining() > 300, "InsufficientBoundedLeaseRemaining"
            write(
                self.output / ("before-" + browser + "-cleanup.json"), self.clean_app()
            )
            limit = min(600, self.remaining() - 60)
            unit = "jarvis-dash006-client-" + self.operation + "-" + browser
            try:
                command = (
                    "sudo -n systemd-run --collect --wait --pipe --unit="
                    + unit
                    + " --property=KillMode=control-group --property=RuntimeMaxSec="
                    + str(self.remaining())
                    + " env PYTHONPATH=/opt/jarvis-dash005/source:/opt/jarvis-dash005 "
                    + PYTHON
                    + " "
                    + shlex.quote(self.remote + "/linux_case.py")
                    + " "
                    + self.operation
                    + " "
                    + browser
                    + " --limit "
                    + str(limit)
                )
                self.ssh(command, self.remaining())
            finally:
                try:
                    self.ssh("sudo -n systemctl stop " + unit, 30)
                except (RuntimeError, subprocess.SubprocessError):
                    pass
                for filename in ["controlled-result.json", "browser-result.json"]:
                    try:
                        data = self.ssh(
                            "sudo -n cat "
                            + shlex.quote(
                                self.remote + "/linux-" + browser + "/" + filename
                            ),
                            30,
                        )
                        write(
                            self.output / (browser + "-" + filename), json.loads(data)
                        )
                    except (RuntimeError, ValueError, subprocess.SubprocessError):
                        pass
                write(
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
        self.state["qualified_phase"] = True

    def diagnostic(self):
        override = (
            "/run/systemd/system/jarvis-dash005-hub.service.d/dash006-reopen-"
            + self.operation
            + ".conf"
        )
        self.state["owned_runtime_override"] = override
        self.save()
        content = (
            "[Service]\nExecStart=\nExecStart="
            + PYTHON
            + " "
            + self.remote
            + "/observed_serve.py\nEnvironment=PYTHONPATH="
            + self.remote
            + ":/opt/jarvis-dash005/source:/opt/jarvis-dash005\nStandardOutput=append:"
            + self.remote
            + "/private-hub-observations.log\nStandardError=inherit\n"
        )
        setup = (
            "import pathlib; p=pathlib.Path("
            + repr(override)
            + ");p.parent.mkdir(parents=True,exist_ok=True);assert not p.exists();p.write_text("
            + repr(content)
            + ")"
        )
        self.ssh(
            "sudo -n systemctl stop jarvis-dash005-hub && "
            + PREFIX
            + PYTHON
            + " -c "
            + shlex.quote(setup)
            + " && sudo -n systemctl daemon-reload && sudo -n systemctl start jarvis-dash005-hub",
            120,
        )
        ready = "import ssl,urllib.request; r=urllib.request.urlopen('https://dash005.jarvis.internal/hub/login',context=ssl.create_default_context(cafile='/run/dash005-tls/ca.pem'),timeout=20);assert r.status==200"
        deadline = time.monotonic() + 90
        while True:
            try:
                self.ssh(PREFIX + PYTHON + " -c " + shlex.quote(ready), 30)
                break
            except RuntimeError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(1)
        write(self.output / "before-diagnosis-cleanup.json", self.clean_app())
        try:
            self.ssh(
                PREFIX
                + PYTHON
                + " "
                + shlex.quote(self.remote + "/linux_case.py")
                + " "
                + self.operation
                + " firefox --limit 720",
                min(900, self.remaining()),
            )
        except RuntimeError:
            self.state["browser_gate_failed"] = True
        finally:
            for name in [
                "controlled-result.json",
                "browser-result.json",
                "reopen-progress.json",
            ]:
                try:
                    value = self.ssh(
                        "sudo -n cat "
                        + shlex.quote(self.remote + "/linux-firefox/" + name),
                        30,
                    )
                    write(self.output / name, json.loads(value))
                except (RuntimeError, ValueError, subprocess.SubprocessError):
                    pass
        self.state["diagnostic_recorded"] = (
            self.output / "controlled-result.json"
        ).exists()

    def collect_probe(self):
        parser = """import json,pathlib
p=pathlib.Path(PATH)
items=[]
if p.exists():
 for line in p.read_text().splitlines():
  if not line.startswith('dash_reopen_probe:'):continue
  value=json.loads(line.split(':',1)[1])
  assert set(value)=={'stage','before','after','status','seconds'}
  assert value['stage'] in {'get','post'} and type(value['status']) is int
  for field in ['before','after']:
   assert set(value[field])<={'actor','ready','pending','has_session','native_session_live','native_session_current','probe_error'}
   for key,v in value[field].items():
    if key=='actor':assert v in {'alice','bob','other'}
    else:assert type(v) is bool
  items.append(value)
  assert len(items)<=128
print(json.dumps(items))
""".replace("PATH", repr(self.remote + "/private-hub-observations.log"))
        value = json.loads(self.ssh(PREFIX + PYTHON + " -c " + shlex.quote(parser), 40))
        write(self.output / "hub-reopen-observations.json", value)

    def clean_components(self):
        code = """import json,pathlib,subprocess
prefix='dash006-client-'+OP[:16]
for i in range(2):
 name=prefix+'-component-'+str(i)
 found=subprocess.run(['docker','inspect',name],capture_output=True)
 if found.returncode==0:
  value=json.loads(found.stdout)[0]
  assert value['Config']['Labels']['com.jarvis.task']==prefix
  subprocess.run(['docker','rm','-f',name],check=True,capture_output=True)
network=prefix+'-component'
found=subprocess.run(['docker','network','inspect',network],capture_output=True)
if found.returncode==0:
 assert json.loads(found.stdout)[0]['Labels']['com.jarvis.task']==prefix
 subprocess.run(['docker','network','rm',network],check=True,capture_output=True)
print(json.dumps({'component_containers':0,'component_networks':0}))
""".replace("OP", repr(self.operation))
        value = json.loads(self.ssh(PREFIX + PYTHON + " -c " + shlex.quote(code), 60))
        write(self.output / "safari-component-owned-cleanup.json", value)

    def macos(self):
        case = "macos-arm64-firefox"
        write(self.output / "before-macos-cleanup.json", self.clean_app())
        text = self.ssh(
            PREFIX
            + PYTHON
            + " "
            + shlex.quote(self.remote + "/provider_control.py")
            + " prepare "
            + self.operation
            + " "
            + case
        )
        config = json.loads(text)
        directory = self.output / case
        directory.mkdir(mode=0o700)
        write(directory / "client-config.json", config)
        ca = directory / "task-ca.pem"
        ca.write_bytes(base64.b64decode(config["ca_pem_base64"], validate=True))
        from browser_probe import validate

        validate(config, ca)
        profile = directory / "firefox-profile"
        profile.mkdir(mode=0o700)
        certutil = "/opt/homebrew/opt/nss/bin/certutil"
        self.run([certutil, "-N", "--empty-password", "-d", "sql:" + str(profile)])
        self.run(
            [
                certutil,
                "-A",
                "-d",
                "sql:" + str(profile),
                "-n",
                "DASH006 temporary task CA",
                "-t",
                "C,,",
                "-i",
                str(ca),
            ]
        )
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        control_path = Path("/private/tmp/jarvis-d6-" + self.operation[:16] + ".sock")
        assert not control_path.exists()
        self.state["temporary_ssh_control_socket"] = str(control_path)
        log = (self.output / "private-iap-tunnel.log").open("wb")
        self.tunnel = subprocess.Popen(
            [
                GC,
                "compute",
                "ssh",
                VM,
                "--tunnel-through-iap",
                *FLAGS,
                "--ssh-flag=-N",
                "--ssh-flag=-oControlMaster=yes",
                "--ssh-flag=-oControlPath=" + str(control_path),
                "--ssh-flag=-oExitOnForwardFailure=yes",
                "--ssh-flag=-L127.0.0.1:" + str(port) + ":10.253.120.10:443",
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        deadline = time.monotonic() + 45
        while True:
            if self.tunnel.poll() is not None:
                raise RuntimeError("PrivateTunnelExited")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=1):
                    break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError("PrivateTunnelNotReady") from None
                time.sleep(0.3)
        from urllib.parse import urlsplit

        hosts = {
            urlsplit(value).hostname
            for value in [config["base_url"], *config["origins"].values()]
        }
        self.proxy, self.proxy_thread = connect_proxy.create(
            "127.0.0.1", 0, ("127.0.0.1", port), hosts
        )
        args = [
            "/usr/bin/env",
            "NODE_EXTRA_CA_CERTS=" + str(ca),
            sys.executable,
            str(ROOT / "browser_probe_v3.py"),
            "--directory",
            str(directory),
            "--browser",
            "firefox",
            "--control-script",
            self.remote + "/provider_control.py",
            "--control-python",
            PYTHON,
            "--remote-control",
            GC,
            "--ssh-control-path",
            str(control_path),
            "--forward-port",
            str(port),
            "--proxy",
            "http://127.0.0.1:" + str(self.proxy.server_port),
        ]
        self.run(args, min(900, self.remaining()))
        result = json.loads((directory / "browser-result.json").read_text())
        assert result["qualified_client_slice"] and not result["cleanup_errors"]
        write(self.output / "after-macos-cleanup.json", self.clean_app())
        self.state["qualified_phase"] = True

    def safari_component(self):
        assert self.remaining() > 240, "InsufficientSafariLeaseRemaining"
        import urllib.parse

        config = json.loads(
            self.ssh(
                PREFIX
                + PYTHON
                + " "
                + shlex.quote(self.remote + "/component_service.py"),
                150,
            )
        )
        write(self.output / "private-component-config.json", config)
        ports = []
        for _ in range(2):
            with socket.socket() as free:
                free.bind(("127.0.0.1", 0))
                ports.append(free.getsockname()[1])
        args = [
            GC,
            "compute",
            "ssh",
            VM,
            "--tunnel-through-iap",
            *FLAGS,
            "--ssh-flag=-N",
            "--ssh-flag=-oExitOnForwardFailure=yes",
        ]
        for local, url in zip(ports, config["urls"]):
            remote_port = urllib.parse.urlsplit(url).port
            args.append(
                "--ssh-flag=-L127.0.0.1:"
                + str(local)
                + ":127.0.0.1:"
                + str(remote_port)
            )
        with (self.output / "private-component-tunnel.log").open("wb") as log:
            tunnel = subprocess.Popen(
                args, stdout=log, stderr=subprocess.STDOUT, start_new_session=True
            )
        driver = None
        try:
            deadline = time.monotonic() + 45
            for port in ports:
                while True:
                    assert tunnel.poll() is None
                    try:
                        with socket.create_connection(("127.0.0.1", port), timeout=1):
                            break
                    except OSError:
                        if time.monotonic() >= deadline:
                            raise TimeoutError("ComponentTunnelNotReady") from None
                        time.sleep(0.2)
            with socket.socket() as free:
                free.bind(("127.0.0.1", 0))
                driver_port = free.getsockname()[1]
            with (self.output / "private-safaridriver.log").open("wb") as log:
                driver = subprocess.Popen(
                    ["/usr/bin/safaridriver", "-p", str(driver_port)],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
            deadline = time.monotonic() + 15
            while True:
                assert driver.poll() is None
                try:
                    with socket.create_connection(
                        ("127.0.0.1", driver_port), timeout=1
                    ):
                        break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("SafariDriverNotReady") from None
                    time.sleep(0.2)
            status = self.run(["/usr/sbin/netstat", "-an", "-p", "tcp"])
            endpoints = [
                row.split()[3]
                for row in status.splitlines()
                if "LISTEN" in row
                and len(row.split()) >= 6
                and row.split()[3].endswith("." + str(driver_port))
            ]
            assert endpoints and all(
                value.startswith(("127.0.0.1.", "::1.")) for value in endpoints
            ), "WebDriverMustBeLoopbackOnly"
            source = Path("/Users/josh/Projects/jarvis-dash006-private-gcp")
            sys.path.insert(0, str(source))
            from tests.test_dashboard.safari_probe import probe

            urls = ["http://127.0.0.1:" + str(port) + "/apps/rex008/" for port in ports]
            result = probe(
                urls, config["token"], "http://127.0.0.1:" + str(driver_port)
            )
            result.update(
                {
                    key: config[key]
                    for key in [
                        "image",
                        "runtime_image",
                        "runtime_architecture",
                        "source_revision",
                        "profile_lock_hash",
                        "app_sha256",
                    ]
                }
            )
            result.update(
                {
                    "scope": "native macOS Safari component over authenticated SSH to two frozen-image GCP backends; private GCP browser TLS/Hub authorization remains separate",
                    "current_deep_editor_assertion": True,
                    "qualified_component": True,
                    "qualified_private_GCP_client": False,
                    "harness_revision": MAIN,
                    "safari_probe_sha256": hashlib.sha256(
                        (source / "tests/test_dashboard/safari_probe.py").read_bytes()
                    ).hexdigest(),
                    "owner_acceptance": False,
                }
            )
            write(self.output / "safari-component-result.json", result)
        finally:
            for process in [driver, tunnel]:
                stop_process(process)
            self.state["safari_listener_stopped"] = True

    def cleanup(self):
        failures = []
        if self.state.get("owned_runtime_override"):
            try:
                self.collect_probe()
            except ERRORS as error:
                failures.append("ProbeCollection:" + type(error).__name__)
            try:
                path = self.state["owned_runtime_override"]
                assert (
                    path
                    == "/run/systemd/system/jarvis-dash005-hub.service.d/dash006-reopen-"
                    + self.operation
                    + ".conf"
                )
                cleanup = (
                    "import pathlib;p=pathlib.Path("
                    + repr(path)
                    + ");p.unlink(missing_ok=True)"
                )
                self.ssh(
                    "sudo -n systemctl stop jarvis-dash005-hub && "
                    + PREFIX
                    + PYTHON
                    + " -c "
                    + shlex.quote(cleanup)
                    + " && sudo -n systemctl daemon-reload",
                    60,
                )
                self.state["owned_runtime_override_removed"] = True
            except ERRORS as error:
                failures.append("OverrideCleanup:" + type(error).__name__)
        try:
            if self.proxy:
                connect_proxy.close(self.proxy, self.proxy_thread)
            stop_process(self.tunnel)
        except (OSError, ValueError, subprocess.SubprocessError):
            failures.append("LocalTunnelOrProxyCleanup")
        try:
            import shutil

            for path in self.output.glob("macos-*/firefox-profile"):
                assert not path.is_symlink() and path.parent.parent == self.output
                shutil.rmtree(path)
            socket_path = self.state.get("temporary_ssh_control_socket")
            if socket_path:
                assert (
                    socket_path
                    == "/private/tmp/jarvis-d6-" + self.operation[:16] + ".sock"
                )
                Path(socket_path).unlink(missing_ok=True)
        except (OSError, ValueError, AssertionError):
            failures.append("LocalProfileOrSocketCleanup")
        if self.state["vm_start_attempted"]:
            try:
                self.guard(self.vm())
                write(self.output / "final-owned-cleanup.json", self.clean_app())
                text = self.ssh(
                    "sudo -n systemctl stop jarvis-dash005-backup.timer jarvis-dash005-hub && "
                    + PREFIX
                    + PYTHON
                    + " /opt/jarvis-dash005/provider_backup.py snapshot",
                    120,
                )
                write(self.output / "final-backup.json", json.loads(text))
                # Exact operation labels only; preserve any preexisting base image.
                cleanup = """import json,pathlib,subprocess,shutil
root=pathlib.Path(ROOT)
assert root.parent==pathlib.Path('/opt/jarvis-dash005') and root.name=='dash006-client-'+OP
tag='dash006-client-'+OP[:16]
def call(*a):return subprocess.check_output(a,text=True).strip()
containers=call('docker','ps','-aq','--filter','label=com.jarvis.task='+tag).split()
for item in containers:subprocess.run(['docker','rm','-f',item],check=True,capture_output=True)
networks=call('docker','network','ls','-q','--filter','label=com.jarvis.task='+tag).split()
for item in networks:subprocess.run(['docker','network','rm',item],check=True,capture_output=True)
images=call('docker','image','ls','-q','--filter','label=com.jarvis.task='+tag).split()
for item in set(images):subprocess.run(['docker','image','rm',item],check=True,capture_output=True)
ownership=root/'browser-base-ownership.json'
if ownership.exists():
 value=json.loads(ownership.read_text())
 if not value['preexisting']:
  inspect=subprocess.run(['docker','image','inspect',value['image']],capture_output=True)
  if inspect.returncode==0:subprocess.run(['docker','image','rm',value['image']],check=True,capture_output=True)
  else:assert b'No such image' in inspect.stderr
  check=subprocess.run(['docker','image','inspect',value['image']],capture_output=True)
  assert check.returncode!=0 and b'No such image' in check.stderr
assert not call('docker','ps','-aq','--filter','label=com.jarvis.task='+tag)
assert not call('docker','network','ls','-q','--filter','label=com.jarvis.task='+tag)
for path in root.parent.glob('dash006-'+OP+'-*.json'):
 assert path.is_file() and not path.is_symlink();path.unlink()
if root.exists():assert not root.is_symlink();shutil.rmtree(root)
print(json.dumps({'owned_client_containers':0,'owned_client_networks':0,'operation_directory_removed':True,'only_task_images_removed':True}))
""".replace("ROOT", repr(self.remote)).replace("OP", repr(self.operation))
                value = self.ssh(PREFIX + PYTHON + " -c " + shlex.quote(cleanup), 90)
                write(self.output / "final-client-cleanup.json", json.loads(value))
            except ERRORS as error:
                failures.append("OwnedCleanup:" + type(error).__name__)
            finally:
                try:
                    self.run([GC, "compute", "instances", "stop", VM, *FLAGS], 180)
                    vm = self.vm()
                    self.guard(vm)
                    assert vm["status"] == "TERMINATED"
                    self.state["vm_terminated_at"] = now()
                    write(
                        self.output / "stopped-vm-readback.json",
                        {
                            "id": vm["id"],
                            "status": vm["status"],
                            "scheduling": vm["scheduling"],
                        },
                    )
                except ERRORS as error:
                    failures.append("VMStop:" + type(error).__name__)
        self.state["cleanup_errors"] = failures
        self.state["cleanup_verified"] = not failures


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["diagnostic"])
    args = parser.parse_args()
    attempt = Run(args.phase)
    attempt.save()
    try:
        attempt.start()
        getattr(attempt, args.phase)()
    except ERRORS as error:
        attempt.state["error_type"] = type(error).__name__
        attempt.state["error_code"] = (
            str(error)
            if __import__("re").fullmatch("[A-Za-z0-9]+", str(error))
            else "SeePrivateCommandLog"
        )
    finally:
        attempt.cleanup()
        attempt.state["completed_at"] = now()
        attempt.save()
        print(json.dumps(attempt.state))
    return (
        0
        if attempt.state.get("diagnostic_recorded")
        and attempt.state["cleanup_verified"]
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
