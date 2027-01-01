"""Disposable-copy application transaction with a fresh private Docker daemon.

Original units and Docker storage remain inhibited and untouched. Real scheduler,
API, DAG processor, feed and Jupyter entrypoints use only newly generated fixture
configuration. Production authorization belongs to a separate closed gate.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import resource
import secrets
import signal
import subprocess
import time
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen

from scripts import maintenance_copy_application as application
from scripts import maintenance_copy_contract as contract

FEED_FIXTURE = """import asyncio,json
from datetime import UTC,datetime
import websockets
async def connected(socket):
    for n in range(12):
        tick={'type':'tick','timestamp':datetime.now(UTC).isoformat(),
              'symbol':'REHEARSAL','price':100+n,'size':1}
        await socket.send(json.dumps(tick))
        await asyncio.sleep(.2)
    await socket.wait_closed()
async def main():
    async with websockets.serve(connected,'0.0.0.0',8765):
        await asyncio.Future()
asyncio.run(main())
"""
VERSION = (
    "import importlib.metadata,json,pyarrow;print(json.dumps({"
    "'apache-airflow':importlib.metadata.version('apache-airflow'),"
    "'pyarrow':pyarrow.__version__,'arrow_cpp':pyarrow.cpp_version}))"
)
FEED_PROOF = """import glob,json,pyarrow.parquet as p
files=glob.glob('/rehearsal-output/**/*.parquet',recursive=True)
assert 0<len(files)<=64
rows=sum(p.read_metadata(f).num_rows for f in files)
assert rows>=2
print(json.dumps({'parts':len(files),'synthetic_rows':rows}))
"""
NETWORK_PROOF = """import json,socket
result={}
for label,address,port in [('metadata','169.254.169.254',80),('public','1.1.1.1',443)]:
    try:
        with socket.create_connection((address,port),timeout=2):result[label]=True
    except OSError:result[label]=False
assert result=={'metadata':False,'public':False}
print(json.dumps(result))
"""


class Commands:
    def __init__(self, state: Path, expires: float):
        self.state, self.expires, self.count = state, expires, 0

    def __call__(self, args: list[str], *, timeout=30, stdin=None, env=None) -> str:
        self.count += 1
        budget = min(timeout, self.expires - time.time() - 10)
        if self.count > 512 or budget <= 0:
            raise TimeoutError("Guest command or lease budget exhausted")
        stem = self.state / f"command-{time.time_ns()}-{self.count}"

        def bound_output():
            resource.setrlimit(resource.RLIMIT_FSIZE, (2 * 1024**2, 2 * 1024**2))

        started = time.monotonic()
        with stem.with_suffix(".out").open("xb") as out, stem.with_suffix(".err").open("xb") as err:
            process = subprocess.Popen(
                args,
                stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                start_new_session=True,
                preexec_fn=bound_output,
                env=env or {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "HOME": str(self.state)},
            )
            try:
                process.communicate(stdin, timeout=budget)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.communicate(timeout=10)
                stem.with_suffix(".json").write_text(
                    json.dumps(
                        {
                            "argv_sha256": contract.digest(args),
                            "returncode": process.returncode,
                            "elapsed_seconds": time.monotonic() - started,
                            "timed_out": True,
                            "retry": False,
                        }
                    )
                )
                raise TimeoutError("Guest command expired; no mutation retry") from None
        receipt = {
            "argv_sha256": contract.digest(args),
            "returncode": process.returncode,
            "elapsed_seconds": time.monotonic() - started,
            "retry": False,
        }
        stem.with_suffix(".json").write_text(json.dumps(receipt))
        if process.returncode:
            raise RuntimeError("Guest command failed; bounded private logs retained")
        raw = stem.with_suffix(".out").read_bytes()
        if len(raw) > 1024**2:
            raise ValueError("Guest response exceeds readback bound")
        return raw.decode().strip()


class CopyGuest:
    def __init__(
        self, request: dict, *, root=Path("/"), runner=None, clock=time.time, sleep=time.sleep
    ):
        self.request, self.root, self.clock, self.sleep = request, root, clock, sleep
        self.role, self.prefix = request["role"], request["prefix"]
        if self.role not in application.COMMANDS or request["image"] != application.APP_IMAGE:
            raise ValueError("Exact fixed application role/image required")
        application.prefix_valid(self.prefix)
        self.expires = datetime.fromisoformat(request["expires"].replace("Z", "+00:00")).timestamp()
        self.host = request["host"]
        self.document = json.loads((root / contract.CONTRACT).read_text())
        complete = json.loads(
            (root / "var/lib/jarvis-copy-rehearsal/offline-complete.json").read_text()
        )
        contract.validate_identity(self.document["identity"], self.role)
        if (
            contract.digest(self.document) != self.host["copy_contract_sha256"]
            or self.document.get("kind") != "disposable-original-copy"
            or self.document.get("schema_version") != 1
            or self.document["identity"]["copy_name"] != self.prefix + "-" + self.role
            or self.document["role"] != self.role
            or self.document["original_changes_authorized"] is not False
            or contract.digest(complete) != self.host["offline_receipt_sha256"]
            or complete.get("contract_sha256") != self.host["copy_contract_sha256"]
            or complete.get("role") != self.role
            or complete.get("original_changes_authorized") is not False
        ):
            raise ValueError("Exact disposable-copy preservation contract required")
        self.state = root / "run/jarvis-copy-rehearsal"
        self.state.mkdir(mode=0o700, parents=True, exist_ok=True)
        if (
            self.state.is_symlink()
            or self.state.resolve() != self.state
            or self.state.stat().st_mode & 0o077
        ):
            raise ValueError("Owned private guest state required")
        self.run = runner or Commands(self.state, self.expires)
        self.socket = "/run/jarvis-copy-rehearsal/docker.sock"
        self.data = "/var/lib/jarvis-copy-runtime"
        self.network = self.prefix + "-" + self.role

    def docker(self, *args, timeout=30, stdin=None):
        return self.run(
            [
                "/usr/bin/docker",
                "--host",
                "unix://" + self.socket,
                "--config",
                str(self.state / "docker-config"),
                *args,
            ],
            timeout=timeout,
            stdin=stdin,
        )

    def private_write(self, name, value):
        path = self.state / name
        with path.open("x") as stream:
            stream.write(value if isinstance(value, str) else json.dumps(value, sort_keys=True))
            stream.flush()
            os.fsync(stream.fileno())
        path.chmod(0o600)
        return path

    def inhibited(self):
        proof = contract.verify_preservation(self.root, self.document)
        for unit in (
            "docker.service",
            "docker.socket",
            "containerd.service",
            "jarvis-compose@" + self.role + ".service",
        ):
            value = self.run(
                ["/usr/bin/systemctl", "show", unit, "--property=ActiveState", "--value"]
            )
            if value not in {"inactive", "failed"}:
                raise ValueError("An original daemon/application unit is active")
        return proof

    def marker(self, action):
        return self.private_write(
            action + "-intent.json",
            {
                "image": self.request["image"],
                "contract_sha256": self.host["copy_contract_sha256"],
                "action": action,
                "retry": False,
            },
        )

    def wait(self, read, maximum):
        deadline = min(self.expires - 15, self.clock() + maximum)
        while self.clock() < deadline:
            value = read()
            if value:
                return value
            self.sleep(2)
        raise TimeoutError("Application fixture/health readback expired")

    def name(self, service):
        return self.network + "-" + service

    def create_service(self, name, service, environment_file):
        args = [
            "create",
            "--name",
            self.name(name),
            "--label",
            "io.jarvis.copy=" + self.prefix,
            "--network",
            self.network,
            "--network-alias",
            name,
            "--restart",
            "no",
        ]
        if name != "copy-db":
            args += ["--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--init"]
        else:
            args += [
                "--health-cmd",
                "pg_isready -U rehearsal -d airflow",
                "--health-interval",
                "2s",
                "--health-timeout",
                "3s",
                "--health-retries",
                "30",
            ]
        if "environment" in service:
            args += ["--env-file", str(environment_file)]
        if service.get("read_only"):
            args += ["--read-only"]
        for port in service.get("ports", []):
            args += ["--publish", port]
        for tmpfs in service.get("tmpfs", []):
            args += ["--tmpfs", tmpfs]
        for mount in service.get("volumes", []):
            option = "type=bind,source=" + mount["source"] + ",target=" + mount["target"]
            if mount.get("read_only"):
                option += ",readonly"
            if mount.get("bind"):
                option += ",bind-propagation=" + mount["bind"]["propagation"]
            args += ["--mount", option]
        args += [service["image"], *service.get("command", [])]
        identifier = self.docker(*args)
        if not re.fullmatch(r"[0-9a-f]{64}", identifier):
            raise ValueError("Exact newly created application container ID required")
        self.private_write(
            "container-" + name + ".json",
            {"id": identifier, "image": service["image"], "name": self.name(name)},
        )
        return identifier

    def container_id(self, name):
        value = json.loads((self.state / ("container-" + name + ".json")).read_text())
        if value.get("name") != self.name(name) or not re.fullmatch(
            r"[0-9a-f]{64}", value.get("id", "")
        ):
            raise ValueError("Exact private container creation receipt required")
        return value["id"]

    def start_daemons(self):
        parent = self.root / self.data.lstrip("/")
        if parent.exists() or parent.is_symlink():
            raise FileExistsError(
                "Fresh daemon storage is single-use; retained Docker storage is forbidden"
            )
        parent.mkdir(mode=0o700)
        remaining = int(self.expires - self.clock() - 15)
        if remaining < 600:
            raise TimeoutError("Full application preparation window required")
        self.private_write(
            "daemon.json",
            {
                **application.daemon_image_store_policy(),
                "iptables": True,
                "ip6tables": False,
                "bridge": "none",
                "live-restore": False,
                "log-driver": "json-file",
                "log-opts": {"max-size": "2m", "max-file": "2"},
            },
        )
        for kind, args in [
            (
                "containerd",
                [
                    "/usr/bin/containerd",
                    "--root",
                    self.data + "/containerd",
                    "--state",
                    str(self.state / "containerd"),
                    "--address",
                    str(self.state / "containerd.sock"),
                ],
            ),
            (
                "dockerd",
                [
                    "/usr/bin/dockerd",
                    "--containerd",
                    str(self.state / "containerd.sock"),
                    "--config-file",
                    str(self.state / "daemon.json"),
                    "--data-root",
                    self.data + "/docker",
                    "--exec-root",
                    str(self.state / "exec"),
                    "--host",
                    "unix://" + self.socket,
                    "--pidfile",
                    str(self.state / "docker.pid"),
                ],
            ),
        ]:
            self.run(
                [
                    "/usr/bin/systemd-run",
                    "--quiet",
                    "--unit=" + self.network + "-" + kind,
                    "--property=Restart=no",
                    "--property=Delegate=yes",
                    "--property=RuntimeMaxSec=" + str(remaining),
                    "--",
                    *args,
                ]
            )
        self.wait(lambda: (self.root / self.socket.lstrip("/")).exists(), 30)
        info = json.loads(self.docker("info", "--format", "{{json .}}"))
        application.require_config_id_store(info)
        if info.get("DockerRootDir") != self.data + "/docker" or self.docker("ps", "-aq"):
            raise ValueError("New private Docker data root must begin empty")

    def pull_application(self):
        request = Request(
            "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token",
            headers={"Metadata-Flavor": "Google"},
        )
        with urlopen(request, timeout=5) as response:
            token = json.load(response)["access_token"]
        self.docker(
            "login",
            "-u",
            "oauth2accesstoken",
            "--password-stdin",
            "us-central1-docker.pkg.dev",
            stdin=(token + "\n").encode(),
        )
        self.docker("pull", "--quiet", application.APP_IMAGE, timeout=180)
        value = json.loads(self.docker("image", "inspect", application.APP_IMAGE))
        if (
            len(value) != 1
            or application.APP_IMAGE not in value[0].get("RepoDigests", [])
            or value[0].get("Id") != application.APP_CONFIG
            or value[0].get("Config", {}).get("User") != "app"
            or value[0].get("Config", {}).get("Volumes")
            or value[0].get("Config", {}).get("Entrypoint")
            != ["/usr/bin/tini", "--", "/usr/local/bin/entrypoint.sh"]
        ):
            raise ValueError("Exact production-registry immutable image readback required")
        return value[0]

    def load_database_fixture(self):
        path = self.root / "opt/jarvis-copy-rehearsal/fixtures/postgres.tar"
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024**3:
            raise ValueError("Bounded task-provided PostgreSQL archive required")
        hasher = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024**2), b""):
                hasher.update(chunk)
        if hasher.hexdigest() != self.host["postgres_tar_sha256"]:
            raise ValueError("PostgreSQL fixture archive changed")
        self.docker("load", "--input", str(path), timeout=120)
        value = json.loads(self.docker("image", "inspect", application.PG_IMAGE))
        if len(value) != 1 or value[0]["Id"] != application.PG_IMAGE:
            raise ValueError("Immutable PostgreSQL fixture image ID differs")

    def notebook_mount(self):
        device = self.host["notebook_device"]
        if not re.fullmatch(r"/dev/disk/by-id/google-jarvis-notebooks(?:-part1)?", device):
            raise ValueError("Exact task notebook device alias required")
        if (
            self.run(["/usr/sbin/blkid", "-s", "UUID", "-o", "value", device])
            != self.host["notebook_fs_uuid"]
        ):
            raise ValueError("Notebook copy filesystem identity differs")
        mount = self.root / "mnt/jarvis-notebooks"
        if mount.is_symlink():
            raise ValueError("Notebook mount cannot be a link")
        mount.mkdir(mode=0o750, parents=True, exist_ok=True)
        current = json.loads(
            self.run(
                [
                    "/usr/bin/findmnt",
                    "--json",
                    "--target",
                    str(mount),
                    "--output",
                    "SOURCE,TARGET,FSTYPE,UUID,OPTIONS",
                ]
            )
        )["filesystems"]
        if len(current) != 1:
            raise ValueError("One measured notebook mount required")
        if current[0]["target"] != str(mount):
            self.run(
                ["/usr/bin/mount", "-t", "ext4", "-o", "rw,nodev,nosuid,noexec", device, str(mount)]
            )
            current = json.loads(
                self.run(
                    [
                        "/usr/bin/findmnt",
                        "--json",
                        "--target",
                        str(mount),
                        "--output",
                        "SOURCE,TARGET,FSTYPE,UUID,OPTIONS",
                    ]
                )
            )["filesystems"]
        if (
            len(current) != 1
            or current[0]["target"] != str(mount)
            or current[0]["fstype"] != "ext4"
            or current[0]["uuid"] != self.host["notebook_fs_uuid"]
            or not {"rw", "nodev", "nosuid", "noexec"}.issubset(
                set(current[0]["options"].split(","))
            )
        ):
            raise ValueError("Verified private data-copy mount required before activation")
        target = mount / ("." + self.prefix)
        target.mkdir(mode=0o700, exist_ok=False)
        return target

    def prepare(self):
        self.inhibited()
        self.marker("prepare")
        if os.statvfs(self.root).f_bavail * os.statvfs(self.root).f_frsize < 8 * 1024**3:
            raise ValueError("Eight GiB free copy space required; no implicit resize")
        self.start_daemons()
        image = self.pull_application()
        self.private_write(
            "application-image.json",
            {
                "id": image["Id"],
                "entrypoint": image["Config"].get("Entrypoint"),
                "volumes": image["Config"].get("Volumes", {}),
            },
        )
        password = secrets.token_hex(32)
        self.private_write("fixture-password", password)
        environment = application.fixture_environment(self.prefix, password)
        app_env = self.private_write(
            "application.env", "".join(k + "=" + v + "\n" for k, v in environment.items())
        )
        uid = int(
            self.docker(
                "run",
                "--rm",
                "--network",
                "none",
                "--entrypoint",
                "id",
                application.APP_IMAGE,
                "-u",
            )
        )
        if not 1 <= uid <= 2**31 - 1:
            raise ValueError("Expected unprivileged application identity")
        target = self.notebook_mount() if self.role == "notebook" else None
        if target:
            os.chown(target, uid, 0)
        if self.role == "feed":
            output = self.state / "output"
            output.mkdir(mode=0o700)
            os.chown(output, uid, 0)
            self.private_write("feed_fixture.py", FEED_FIXTURE).chmod(0o644)
        if self.role == "control":
            source = self.root / "opt/research/control/compose/airflow_api_bootstrap.py"
            key = "opt/research/control/compose/airflow_api_bootstrap.py"
            if key not in self.document["preserved_files"]:
                raise ValueError(
                    "Trusted retained API bootstrap must be included in preservation review"
                )
            self.private_write("airflow_api_bootstrap.py", source.read_text()).chmod(0o644)
            self.load_database_fixture()
        retained = {
            "services": {
                name: {"command": command}
                for name, command in self.host["retained_commands"].items()
            }
        }
        model = application.compile_application(
            self.role,
            retained,
            self.prefix,
            password,
            "/mnt/jarvis-notebooks/." + self.prefix if target else None,
        )
        self.private_write("application.json", model)
        self.docker(
            "network",
            "create",
            "--internal",
            "--label",
            "io.jarvis.copy=" + self.prefix,
            self.network,
        )
        denied = json.loads(
            self.docker(
                "run",
                "--rm",
                "--network",
                self.network,
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges",
                "--entrypoint",
                "python",
                application.APP_IMAGE,
                "-c",
                NETWORK_PROOF,
                timeout=15,
            )
        )
        if denied != {"metadata": False, "public": False}:
            raise ValueError("Application network must deny metadata and public egress")
        self.private_write("network-denial.json", denied)
        if self.role == "control":
            db = model["services"]["copy-db"]
            db_env = self.private_write(
                "database.env", "".join(k + "=" + v + "\n" for k, v in db["environment"].items())
            )
            identifier = self.create_service("copy-db", db, db_env)
            self.docker("start", identifier)
            # pg_isready is a read. Initialization/migration runs once only.
            self.wait(lambda: self.database_ready(), 60)
            self.docker(
                "run",
                "--rm",
                "--network",
                self.network,
                "--env-file",
                str(app_env),
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges",
                application.APP_IMAGE,
                "migration",
                timeout=180,
            )
            self.schema_fixture()
        elif self.role == "feed":
            fixture = model["services"]["copy-feed-fixture"]
            identifier = self.create_service("copy-feed-fixture", fixture, app_env)
            self.docker("start", identifier)
        self.private_write(
            "prepare-complete.json",
            {
                "image": self.request["image"],
                "contract_sha256": self.host["copy_contract_sha256"],
                "application_sha256": contract.digest(model),
            },
        )
        self.inhibited()

    def database_ready(self):
        value = json.loads(self.docker("inspect", self.container_id("copy-db")))
        if len(value) != 1 or not value[0]["State"]["Running"]:
            return False
        return value[0]["State"].get("Health", {}).get("Status") == "healthy"

    def schema_fixture(self):
        value = self.docker(
            "run",
            "--rm",
            "--network",
            self.network,
            "--env-file",
            str(self.state / "application.env"),
            application.APP_IMAGE,
            "migration-current",
            timeout=60,
        )
        result = json.loads(value.splitlines()[-1])
        if (
            result.get("state") != "current"
            or result.get("compatible") is not True
            or result.get("airflow_version") != "3.3.2"
            or result.get("database_heads") != ["d2f4e1b3c5a7"]
            or result.get("image_heads") != ["d2f4e1b3c5a7"]
        ):
            raise ValueError("Fixture schema/image compatibility is not current")
        return {
            "fixture_database_current": True,
            "head": "d2f4e1b3c5a7",
            "production_database_accessed": False,
        }

    def model(self):
        value = json.loads((self.state / "application.json").read_text())
        password = (self.state / "fixture-password").read_text()
        application.validate_application(self.role, value, self.prefix, password)
        return value

    def inspect_service(self, name, specification):
        identifier = self.container_id(name)
        rows = json.loads(self.docker("inspect", identifier))
        if len(rows) != 1:
            raise ValueError("One exact owned application container required")
        value = rows[0]
        if value.get("Id") != identifier or value.get("Name") != "/" + self.name(name):
            raise ValueError("Actual container ID/name differs from creation receipt")
        configuration, host = value["Config"], value["HostConfig"]
        image = json.loads(self.docker("image", "inspect", specification["image"]))
        if (
            len(image) != 1
            or value["Image"] != image[0]["Id"]
            or configuration.get("Entrypoint") != image[0]["Config"].get("Entrypoint")
        ):
            raise ValueError("Actual immutable image identity/entrypoint drift")
        expected_env = specification.get("environment", {})
        actual_env = dict(v.split("=", 1) for v in configuration.get("Env", []) if "=" in v)
        if (
            configuration["Image"] != specification["image"]
            or configuration.get("Labels", {}).get("io.jarvis.copy") != self.prefix
            or host["RestartPolicy"]["Name"] != "no"
            or host["NetworkMode"] != self.network
            or any(actual_env.get(k) != v for k, v in expected_env.items())
            or host.get("Privileged")
            or host.get("Devices")
            or host.get("PidMode") == "host"
            or host.get("IpcMode") == "host"
        ):
            raise ValueError("Actual application image/environment/isolation drift")
        expected_ports = {}
        for entry in specification.get("ports", []):
            address, source, target = entry.split(":")
            expected_ports[target + "/tcp"] = [{"HostIp": address, "HostPort": source}]
        if (
            (host.get("PortBindings") or {}) != expected_ports
            or set(value.get("NetworkSettings", {}).get("Networks", {})) != {self.network}
            or configuration.get("User", "") != image[0]["Config"].get("User", "")
            or host.get("CapAdd")
        ):
            raise ValueError("Actual loopback ports, sole network or image user drift")
        expected_mounts = {
            (m["source"], m["target"]): not m.get("read_only", False)
            for m in specification.get("volumes", [])
        }
        actual_mounts = {
            (m["Source"], m["Destination"]): m["RW"]
            for m in value.get("Mounts", [])
            if m.get("Type") != "tmpfs"
        }
        if actual_mounts != expected_mounts:
            raise ValueError("Actual configuration/data mount drift")
        if "command" in specification and configuration.get("Cmd") != specification["command"]:
            raise ValueError("Actual container command drift")
        if name in application.COMMANDS[self.role] and (
            configuration.get("Cmd") != specification["command"]
            or set(host.get("CapDrop", [])) != {"ALL"}
            or not any(
                v in {"no-new-privileges", "no-new-privileges:true"}
                for v in host.get("SecurityOpt", [])
            )
        ):
            raise ValueError("Actual application command or privilege boundary drift")
        return value["State"]["Running"]

    def activate(self):
        self.inhibited()
        prepared = json.loads((self.state / "prepare-complete.json").read_text())
        model = self.model()
        if (
            prepared["image"] != application.APP_IMAGE
            or prepared["application_sha256"] != contract.digest(model)
            or prepared["contract_sha256"] != self.host["copy_contract_sha256"]
        ):
            raise ValueError("Exact completed application preparation required")
        self.marker("activate")
        for name in application.COMMANDS[self.role]:
            identifier = self.create_service(
                name, model["services"][name], self.state / "application.env"
            )
            self.docker("start", identifier)
        self.wait(self.health, 140)
        self.private_write(
            "activate-complete.json",
            {"image": application.APP_IMAGE, "application_sha256": contract.digest(model)},
        )
        return self.verify()

    def health(self):
        model = self.model()
        if not all(
            self.inspect_service(name, model["services"][name])
            for name in application.COMMANDS[self.role]
        ):
            return False
        if self.role == "control":
            try:
                with urlopen("http://127.0.0.1:8080/api/v2/monitor/health", timeout=3) as response:
                    value = json.load(response)
            except (OSError, ValueError):
                return False
            return all(
                value.get(k, {}).get("status") == "healthy"
                for k in ("metadatabase", "scheduler", "dag_processor")
            )
        if self.role == "feed":
            # Read only new synthetic Parquet metadata, never copied user data.
            value = self.docker(
                "exec",
                self.container_id("feed"),
                "python",
                "-c",
                "import glob,json;print(json.dumps({'parts':len(glob.glob("
                "'/rehearsal-output/**/*.parquet',recursive=True))}))",
            )
            return json.loads(value)["parts"] > 0
        try:
            with urlopen("http://127.0.0.1:8888/api/status", timeout=3) as response:
                return response.status == 200
        except OSError:
            return False

    def verify(self):
        preserved = self.inhibited()
        model = self.model()
        if json.loads((self.state / "network-denial.json").read_text()) != {
            "metadata": False,
            "public": False,
        }:
            raise ValueError("Complete network-denial preparation receipt required")
        networks = json.loads(self.docker("network", "inspect", self.network))
        if len(networks) != 1 or networks[0].get("Internal") is not True:
            raise ValueError("Application network lost its internal-only boundary")
        versions = []
        for name in set(model["services"]) - set(application.COMMANDS[self.role]):
            if not self.inspect_service(name, model["services"][name]):
                raise ValueError("Fixture container is not running")
        for name in application.COMMANDS[self.role]:
            if not self.inspect_service(name, model["services"][name]):
                raise ValueError("Actual application is not running")
            actual = json.loads(
                self.docker("exec", self.container_id(name), "python", "-c", VERSION)
            )
            if actual != application.VERSIONS:
                raise ValueError("Actual fixed application runtime versions differ")
            versions.append(actual)
        if not self.health():
            raise ValueError("Actual application role health is not ready")
        proof = {
            "services": list(application.COMMANDS[self.role]),
            "runtime_versions": versions,
            "application_healthy": True,
            "preservation": preserved,
            "production_configuration_used": False,
            "production_database_accessed": False,
        }
        if self.role == "control":
            proof["schema"] = self.schema_fixture()
        elif self.role == "feed":
            proof["synthetic_feed"] = json.loads(
                self.docker("exec", self.container_id("feed"), "python", "-c", FEED_PROOF)
            )
        else:
            proof["notebook_copy_mount_uuid_sha256"] = hashlib.sha256(
                self.host["notebook_fs_uuid"].encode()
            ).hexdigest()
        return proof

    def execute(self):
        action = self.request["action"]
        if action not in {"inhibited", "prepare", "activate", "verify"}:
            raise ValueError("Exact original-copy action required")
        result = getattr(self, action)()
        return {
            "result": "pass",
            "role": self.role,
            "instance_id": self.request["instance_id"],
            "image": self.request["image"],
            "disposable_copy_only": True,
            "production_application_activated": False,
            "copy_application_evidence": result,
        }
