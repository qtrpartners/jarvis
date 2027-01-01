"""Standalone isolated-host qualification capsule; never runs a production app.

Uses the real Docker daemon and immutable maintenance image on fresh lease VMs.
Application units remain masked. Original-host promotion is a separate, blocked
transaction; this capsule cannot be selected for a production resource name.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import resource
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen

MASKS = (
    "docker.service",
    "docker.socket",
    "containerd.service",
    "jarvis-compose@.service",
    "jarvis-compose@control.service",
    "jarvis-compose@feed.service",
    "jarvis-compose@notebook.service",
    "jarvis-platform-metrics.service",
    "jarvis-platform-metrics.timer",
    "jarvis-notebook-storage.service",
)
DAEMONS = {"docker.service", "docker.socket", "containerd.service"}
VERSION = (
    "import importlib.metadata,json,pyarrow;"
    "print(json.dumps({'apache-airflow':importlib.metadata.version('apache-airflow'),"
    "'pyarrow':pyarrow.__version__,'arrow_cpp':pyarrow.cpp_version},sort_keys=True))"
)
VERSIONS = {"apache-airflow": "3.3.2", "pyarrow": "26.0.1", "arrow_cpp": "26.0.1"}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_regular(path, maximum=1024**2):
    if path.is_symlink() or path.parent.resolve(strict=True) != path.parent:
        raise ValueError("Real non-symlink host file required")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        raw = f.read(maximum + 1)
    if len(raw) > maximum:
        raise ValueError("Host input exceeds bound")
    return raw


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class Agent:
    def __init__(self, request, *, root=Path("/"), runner=None):
        self.request, self.root = request, root
        if set(request) != {"role", "action", "image", "instance_id", "expires", "prefix", "host"}:
            raise ValueError("Exact scoped host request required")
        self.role, self.action = request["role"], request["action"]
        if self.role not in {"control", "feed", "notebook"} or self.action not in {
            "inhibited",
            "prepare",
            "activate",
            "verify",
        }:
            raise ValueError("Unsupported host action")
        self.prefix = request["prefix"]
        if not re.fullmatch(r"jarvis-forward-[a-z0-9-]{1,38}", self.prefix):
            raise ValueError("Isolated qualification prefix required")
        if not re.fullmatch(
            r"us-central1-docker\.pkg\.dev/qtr-jarvis-(?:prod|stage)/research/base"
            r"(?::[A-Za-z0-9_.-]+)?@sha256:[0-9a-f]{64}",
            request["image"],
        ):
            raise ValueError("Exact immutable maintenance image required")
        if (
            time.time()
            >= datetime.fromisoformat(request["expires"].replace("Z", "+00:00")).timestamp() - 30
        ):
            raise TimeoutError("Host action lacks full stop reserve")
        self.units = root / "etc/systemd/system"
        self.state = root / "var/lib/jarvis-forward" / self.prefix
        self.state.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.state.resolve() != self.state:
            raise ValueError("Linked host state directory forbidden")
        self.runner = runner or self.run

    def run(self, args):
        if args[0] == "docker":
            args = ["docker", "--config", str(self.state / "docker"), *args[1:]]
        number = len(list(self.state.glob("*.out")))
        stem = self.state / (self.role + "-" + self.action + "-" + str(number))

        def limits():
            resource.setrlimit(resource.RLIMIT_FSIZE, (2 * 1024**2, 2 * 1024**2))

        with stem.with_suffix(".out").open("xb") as out, stem.with_suffix(".err").open("xb") as err:
            process = subprocess.Popen(
                args,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                start_new_session=True,
                preexec_fn=limits,
            )
            try:
                code = process.wait(timeout=180)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=10)
                raise TimeoutError("Host command timed out; scoped logs retained") from None
        if code:
            raise RuntimeError("Host command failed; private bounded logs retained")
        raw = stem.with_suffix(".out").read_bytes()
        if len(raw) > 65536:
            raise ValueError("Host command output exceeds metadata bound")
        return raw.decode().strip()

    def marker(self, action):
        path = self.state / (self.role + "-" + action + ".json")
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(
                {"image": self.request["image"], "state": "intent", "retry_allowed": False}, f
            )
            f.flush()
            os.fsync(f.fileno())
        sync_dir(self.state)

    def complete(self, action):
        path = self.state / (self.role + "-" + action + "-complete.json")
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump({"image": self.request["image"], "state": "complete"}, f)
            f.flush()
            os.fsync(f.fileno())
        sync_dir(self.state)

    def registry_login(self):
        request = Request(
            "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token",
            headers={"Metadata-Flavor": "Google"},
        )
        with urlopen(request, timeout=5) as response:
            if response.headers.get("Metadata-Flavor") != "Google":
                raise ValueError("Expected GCE credential response")
            raw = response.read(16385)
        if len(raw) > 16384:
            raise ValueError("Credential response exceeds bound")
        token = json.loads(raw)["access_token"]
        if not isinstance(token, str) or not token or any(c.isspace() for c in token):
            raise ValueError("Expected existing bounded bearer credential")
        directory = self.state / "docker"
        directory.mkdir(mode=0o700, exist_ok=True)
        if directory.resolve() != directory:
            raise ValueError("Linked credential directory forbidden")
        # Credential is only stdin; neither argv, host logs nor returned evidence contains it.
        with (
            (self.state / (self.role + "-registry.out")).open("xb") as out,
            (self.state / (self.role + "-registry.err")).open("xb") as err,
        ):
            result = subprocess.run(
                [
                    "docker",
                    "--config",
                    str(directory),
                    "login",
                    "--username",
                    "oauth2accesstoken",
                    "--password-stdin",
                    "us-central1-docker.pkg.dev",
                ],
                input=token.encode(),
                stdout=out,
                stderr=err,
                timeout=30,
                check=False,
            )
        if result.returncode:
            raise RuntimeError("Scoped registry authentication failed; no retry")

    def masked(self, names):
        for name in names:
            if (
                not (self.units / name).is_symlink()
                or os.readlink(self.units / name) != "/dev/null"
            ):
                raise ValueError("Expected native unit mask missing")

    def daemon_preimages(self):
        token = self.request["host"]["inhibition_token"]
        if not re.fullmatch(r"[0-9a-f]{32}", token):
            raise ValueError("Exact offline inhibition journal required")
        journal = self.root / "var/lib/jarvis-cold-repair" / token
        raw = read_regular(journal / "journal.json")
        if sha(raw) != self.request["host"]["inhibition_journal_sha256"]:
            raise ValueError("Offline journal changed")
        record = json.loads(raw)
        if record["result"] != "masked" or set(record["applied"]) != set(MASKS):
            raise ValueError("Complete offline inhibition journal required")
        # Fresh qualification images must have no local daemon overrides. Never
        # reconstruct or restore an unreviewed service file from an old host.
        for name in DAEMONS:
            if record["preimages"]["units"][name] != {"kind": "absent"}:
                raise ValueError("Qualification daemon preimage is not absent")
        return journal

    def inhibited(self):
        self.masked(MASKS)
        self.daemon_preimages()
        for name in DAEMONS:
            output = self.runner(["systemctl", "show", "--property=ActiveState", "--value", name])
            if output not in {"inactive", "failed"}:
                raise ValueError("Daemon is active before qualification preparation")
        directory = self.root / "var/lib/docker/containers"
        configs = list(directory.glob("*/hostconfig.json")) if directory.exists() else []
        if len(configs) > 64:
            raise ValueError("Container inventory exceeds scope")
        for p in configs:
            if json.loads(read_regular(p))["RestartPolicy"]["Name"] not in {"", "no"}:
                raise ValueError("A retained container could auto-start")

    def prepare(self):
        self.inhibited()
        self.marker("prepare")
        # Application supervisors remain masked while only stock daemons are restored.
        for name in DAEMONS:
            (self.units / name).unlink()
        sync_dir(self.units)
        self.runner(["systemctl", "daemon-reload"])
        self.runner(["systemctl", "start", "containerd.service", "docker.service"])
        if self.runner(["docker", "ps", "-q"]):
            raise ValueError("Unexpected application auto-start")
        self.registry_login()
        self.runner(["docker", "pull", "--quiet", self.request["image"]])
        image = json.loads(self.runner(["docker", "image", "inspect", self.request["image"]]))
        expected = self.request["image"].rsplit("@", 1)[1]
        if len(image) != 1 or not any(
            x.endswith("@" + expected) for x in image[0].get("RepoDigests", [])
        ):
            raise ValueError("Pulled image digest differs")
        self.masked(set(MASKS) - DAEMONS)

    def activate(self):
        self.masked(set(MASKS) - DAEMONS)
        receipt = self.state / (self.role + "-prepare-complete.json")
        if json.loads(read_regular(receipt)).get("image") != self.request["image"]:
            raise ValueError("Prior successful exact-image preparation required")
        self.marker("activate")
        name = self.prefix + "-" + self.role
        script = VERSION + ";import time;time.sleep(600)"
        identifier = self.runner(
            [
                "docker",
                "create",
                "--name",
                name,
                "--label",
                "io.jarvis.forward=" + self.prefix,
                "--network",
                "none",
                "--read-only",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges",
                "--restart",
                "no",
                "--entrypoint",
                "python",
                self.request["image"],
                "-u",
                "-c",
                script,
            ]
        )
        if not re.fullmatch(r"[0-9a-f]{64}", identifier):
            raise ValueError("Exact new container ID required")
        self.runner(["docker", "start", identifier])
        self.verify()

    def verify(self):
        self.masked(set(MASKS) - DAEMONS)
        name = self.prefix + "-" + self.role
        value = json.loads(self.runner(["docker", "inspect", name]))
        if len(value) != 1:
            raise ValueError("Exact qualification container required")
        item = value[0]
        if (
            item["Config"]["Image"] != self.request["image"]
            or item["Config"].get("Labels", {}).get("io.jarvis.forward") != self.prefix
            or not item["State"]["Running"]
            or item["HostConfig"]["RestartPolicy"]["Name"] != "no"
            or item["HostConfig"]["NetworkMode"] != "none"
            or item.get("Mounts")
        ):
            raise ValueError("Qualification container identity/isolation drift")
        versions = json.loads(self.runner(["docker", "exec", item["Id"], "python", "-c", VERSION]))
        if versions != VERSIONS:
            raise ValueError("Actual immutable container runtime versions differ")
        return versions

    def execute(self):
        result = getattr(self, self.action)()
        if self.action in {"prepare", "activate"}:
            self.complete(self.action)
        return {
            "result": "pass",
            "role": self.role,
            "instance_id": self.request["instance_id"],
            "image": self.request["image"],
            "qualification_only": True,
            "production_application_activated": False,
            "runtime_versions": result if self.action == "verify" else None,
        }


def main():
    os.umask(0o077)
    if os.geteuid() != 0:
        raise ValueError("Noninteractive root qualification capsule required")
    raw = sys.stdin.buffer.read(65537)
    if len(raw) > 65536:
        raise ValueError("Host request exceeds bound")
    request = json.loads(raw)
    with urlopen(
        Request(
            "http://metadata.google.internal/computeMetadata/v1/instance/id",
            headers={"Metadata-Flavor": "Google"},
        ),
        timeout=5,
    ) as response:
        identity = response.read(128).decode()
    if identity != request["instance_id"]:
        raise ValueError("GCE metadata identity differs from reviewed native host")
    with urlopen(
        Request(
            "http://metadata.google.internal/computeMetadata/v1/instance/name",
            headers={"Metadata-Flavor": "Google"},
        ),
        timeout=5,
    ) as response:
        name = response.read(128).decode()
    if name != request["prefix"] + "-" + request["role"]:
        raise ValueError("Original production hosts cannot run this qualification capsule")
    print(json.dumps(Agent(request).execute(), sort_keys=True))


if __name__ == "__main__":
    main()
