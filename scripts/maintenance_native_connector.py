"""One explicit-key authentication per freshly started isolated role, no retries."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shlex
import signal
import stat
import subprocess
import time
from pathlib import Path

from scripts.maintenance_cloud_adapter import COMPUTE, PROJECT, ZONE
from scripts.maintenance_cloud_io import canonical
from scripts.maintenance_host_keys import host_keys


def private(path, *, directory=False):
    value = path.lstat()
    mode = 0o700 if directory else 0o600
    if path.is_symlink() or value.st_uid != os.geteuid() or stat.S_IMODE(value.st_mode) != mode:
        raise ValueError("Owned private task file/directory required")
    if (
        directory
        and not stat.S_ISDIR(value.st_mode)
        or not directory
        and not stat.S_ISREG(value.st_mode)
    ):
        raise ValueError("Unexpected native task file kind")


class Connector:
    def __init__(self, scope, api, *, helper_only=False):
        self.roles = ("helper",) if helper_only else ("control", "feed", "notebook")
        if (
            scope.get("kind") != "qualification"
            or not re.fullmatch(r"jarvis-forward-[0-9a-f]{8}", scope.get("prefix", ""))
            or set(scope["vms"]) != set(self.roles)
            or any(
                scope["vms"][role]["name"] != scope["prefix"] + "-" + role for role in self.roles
            )
        ):
            raise ValueError("Production authentication is outside this qualification connector")
        self.scope, self.api = scope, api
        self.auth = scope["operator_auth"]
        self.root = Path(self.auth["evidence_directory"])
        private(self.root, directory=True)
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", self.auth["username"]):
            raise ValueError("Exact safe primary POSIX identity required")

    def connect(self, role):
        if role not in self.roles:
            raise ValueError("Native authentication role is outside this connector's scope")
        vm = self.scope["vms"][role]
        prefix = self.root / (role + "-connect")
        intent = prefix.with_suffix(".json")
        if intent.exists():
            raise FileExistsError("Native authentication attempt already consumed")
        key = Path(self.auth["private_key"])
        public = Path(str(key) + ".pub")
        private(key)
        private(public)
        private(key.parent, directory=True)
        if hashlib.sha256(public.read_bytes()).hexdigest() != self.auth["public_key_sha256"]:
            raise ValueError("Frozen task public key differs")
        profile = json.loads(
            subprocess.check_output(
                [
                    self.auth["gcloud"],
                    "compute",
                    "os-login",
                    "describe-profile",
                    "--project=" + PROJECT,
                    "--format=json",
                ],
                text=True,
                timeout=30,
            )
        )
        pair = public.read_text().split()[:2]
        keys = [
            v
            for v in profile.get("sshPublicKeys", {}).values()
            if v.get("key", "").split()[:2] == pair
        ]
        if (
            len(keys) != 1
            or not 300 < int(keys[0]["expirationTimeUsec"]) / 1e6 - time.time() <= 3700
        ):
            raise ValueError("One existing bounded registered task key required")
        if not any(
            v.get("primary")
            and v["username"] == self.auth["username"]
            and str(v["uid"]) == str(self.auth["uid"])
            for v in profile.get("posixAccounts", [])
        ):
            raise ValueError("Primary POSIX identity drift")
        socket = Path(self.scope["native_masters"][role]["socket"])
        private(socket.parent, directory=True)
        if socket.exists() or socket.is_symlink() or len(os.fsencode(socket)) >= 100:
            raise ValueError("New short control socket required")
        metadata = None
        end = time.monotonic() + 120
        while time.monotonic() < end:
            current = self.api.request(
                "compute.googleapis.com", COMPUTE + "/instances/" + vm["name"]
            )
            if current["id"] != vm["id"] or current["status"] != "RUNNING":
                raise ValueError("Native target identity/state drift")
            metadata = self.api.request(
                "compute.googleapis.com",
                COMPUTE + "/instances/" + vm["name"] + "/getGuestAttributes",
                query={"queryPath": ""},
            )
            values = [
                json.loads(v["value"])
                for v in metadata.get("queryValue", {}).get("items", [])
                if v.get("namespace") == "jarvis-authdiag" and v.get("key") == "latest"
            ]
            observed = values[0] if len(values) == 1 else {}
            if (
                observed.get("expected_task_key_visible")
                and observed.get("authorized_keys_helper_ready")
                and observed.get("observer_sha256") == self.auth["observer_sha256"]
                and observed.get("sshd_settings", {}).get("loglevel") == "DEBUG3"
                and 0 <= time.time() - observed.get("server_clock_epoch", 0) < 45
            ):
                break
            time.sleep(15)
        else:
            raise TimeoutError("Server readiness expired; no authentication attempted")
        lines = host_keys(metadata)
        if not lines:
            raise ValueError("Authenticated GCE host keys absent")
        known = prefix.with_suffix(".known_hosts")
        with known.open("x") as f:
            f.write("".join("compute." + vm["id"] + " " + line + "\n" for line in lines))
        known.chmod(0o600)
        subprocess.run(
            ["/usr/bin/ssh-keygen", "-lf", str(known)], check=True, capture_output=True, timeout=5
        )
        proxy = shlex.join(
            [
                self.auth["gcloud"],
                "compute",
                "start-iap-tunnel",
                vm["name"],
                "22",
                "--listen-on-stdin",
                "--project=" + PROJECT,
                "--zone=" + ZONE,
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
            str(key),
            "-oIdentitiesOnly=yes",
            "-oIdentityAgent=none",
            "-oBatchMode=yes",
            "-oPasswordAuthentication=no",
            "-oKbdInteractiveAuthentication=no",
            "-oForwardAgent=no",
            "-oConnectionAttempts=1",
            "-oConnectTimeout=15",
            "-oUserKnownHostsFile=" + str(known),
            "-oStrictHostKeyChecking=yes",
            "-oHostKeyAlias=compute." + vm["id"],
            "-oProxyCommand=" + proxy,
            "-M",
            "-N",
            "-f",
            "-oControlMaster=yes",
            "-oControlPath=" + str(socket),
            "-oControlPersist=3600",
            "-oServerAliveInterval=15",
            "-oServerAliveCountMax=2",
            "-oExitOnForwardFailure=yes",
            "-l",
            self.auth["username"],
            "compute." + vm["id"],
        ]
        with intent.open("x") as f:
            json.dump(
                {
                    "instance_id": vm["id"],
                    "argv_sha256": hashlib.sha256(canonical(argv)).hexdigest(),
                    "authentication_attempts": 1,
                    "retry_allowed": False,
                },
                f,
            )
        intent.chmod(0o600)
        with (
            prefix.with_suffix(".out").open("x") as out,
            prefix.with_suffix(".err").open("x") as err,
        ):
            proc = subprocess.Popen(
                argv, stdin=subprocess.DEVNULL, stdout=out, stderr=err, start_new_session=True
            )
            try:
                code = proc.wait(timeout=45)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait(timeout=10)
                raise TimeoutError("Native opening expired; no reconnect") from None
        if code:
            raise RuntimeError("Native authentication failed; trace retained, no reconnect")
        blob = public.read_text().split()[1]
        fingerprint = "SHA256:" + base64.b64encode(
            hashlib.sha256(base64.b64decode(blob, validate=True)).digest()
        ).decode().rstrip("=")
        trace = prefix.with_suffix(".err").read_text()
        if not any(
            "Offering public key:" in v and fingerprint in v for v in trace.splitlines()
        ) or not any("Server accepts key:" in v and fingerprint in v for v in trace.splitlines()):
            raise RuntimeError(
                "Intended key offer/acceptance not captured; stop without reauthentication"
            )
        return {
            "instance_id": vm["id"],
            "socket": str(socket),
            "username": self.auth["username"],
            "strict_host_key_pinning": True,
            "authenticated_once": True,
        }
