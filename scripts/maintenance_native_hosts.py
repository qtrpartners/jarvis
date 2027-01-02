"""Pinned existing native masters; fixed hash-bound host capsule, no auth fallback."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import signal
import stat
import subprocess
import time
from datetime import datetime
from pathlib import Path

from scripts.maintenance_native_connector import Connector


class NativeHosts:
    def __init__(self, scope, api=None, *, capsule_name="maintenance_host_agent.py"):
        if scope.get("kind") != "qualification" or any(
            scope["vms"][role]["name"] != scope["prefix"] + "-" + role
            for role in ("control", "feed", "notebook")
        ):
            raise ValueError("Native host capsule is restricted to fresh qualification names")
        self.scope = scope
        self.entries = dict(scope["native_masters"])
        self.counts = {}
        self.connector = Connector(scope, api) if api is not None else None
        if capsule_name not in {"maintenance_host_agent.py", "maintenance_original_host_agent.py"}:
            raise ValueError("Only committed qualification capsules are selectable")
        self.source = Path(__file__).with_name(capsule_name).read_text()
        if hashlib.sha256(self.source.encode()).hexdigest() != scope["host_agent_sha256"]:
            raise ValueError("Reviewed host agent source differs")

    def call(self, role, action, image):
        if (
            role not in ("control", "feed", "notebook")
            or action not in ("inhibited", "prepare", "activate", "verify")
            or image != self.scope["image"]
        ):
            raise ValueError("Exact scoped role/action/image required")
        entry = self.entries[role]
        if not entry.get("authenticated_once"):
            if action != "inhibited" or self.connector is None:
                raise RuntimeError("Only the initial inhibited check may authenticate once")
            entry = self.connector.connect(role)
            self.entries[role] = entry
        socket = Path(entry["socket"])
        parent = socket.parent
        info = socket.lstat()
        if (
            socket.is_symlink()
            or not stat.S_ISSOCK(info.st_mode)
            or info.st_uid != os.geteuid()
            or parent.is_symlink()
            or parent.stat().st_uid != os.geteuid()
            or stat.S_IMODE(parent.stat().st_mode) != 0o700
        ):
            raise ValueError("Owned authenticated native socket required")
        instance = self.scope["vms"][role]["id"]
        if (
            entry["instance_id"] != instance
            or not entry.get("strict_host_key_pinning")
            or not entry.get("authenticated_once")
        ):
            raise ValueError("Exact pinned master proof required")
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", entry["username"]):
            raise ValueError("Safe frozen POSIX identity required")
        deadline = datetime.fromisoformat(self.scope["expires"].replace("Z", "+00:00")).timestamp()
        timeout = {"inhibited": 30, "prepare": 600, "activate": 180, "verify": 60}[action]
        if timeout + 30 >= deadline - time.time():
            raise TimeoutError("Native action window exhausted")
        argv = [
            "/usr/bin/ssh",
            "-F",
            "/dev/null",
            "-T",
            "-S",
            str(socket),
            "-oControlMaster=no",
            "-oBatchMode=yes",
            "-oProxyCommand=/usr/bin/false",
            "-oConnectionAttempts=1",
            "-oConnectTimeout=5",
            "-oPubkeyAuthentication=no",
            "-oPasswordAuthentication=no",
            "-oKbdInteractiveAuthentication=no",
            "-l",
            entry["username"],
            "compute." + instance,
        ]
        check = subprocess.run(
            argv[:-1] + ["-O", "check", argv[-1]], capture_output=True, timeout=10, check=False
        )
        if check.returncode:
            raise RuntimeError("Native master missing; no reauthentication/fallback")
        request = {
            "role": role,
            "action": action,
            "image": image,
            "instance_id": instance,
            "expires": self.scope["expires"],
            "prefix": self.scope["prefix"],
            "host": self.scope["hosts"][role],
        }
        evidence = Path(self.scope["operator_auth"]["evidence_directory"])
        from scripts.maintenance_native_connector import private

        private(evidence, directory=True)
        label = role + "-" + action
        self.counts[label] = self.counts.get(label, 0) + 1
        stem = evidence / (label + "-" + str(self.counts[label]))
        started = time.time()
        expired = False

        def limit_output():
            import resource

            resource.setrlimit(resource.RLIMIT_FSIZE, (2 * 1024**2, 2 * 1024**2))

        with stem.with_suffix(".out").open("x") as out, stem.with_suffix(".err").open("x") as err:
            process = subprocess.Popen(
                [*argv, "sudo -n /usr/bin/python3 -c " + shlex.quote(self.source)],
                stdin=subprocess.PIPE,
                stdout=out,
                stderr=err,
                text=True,
                start_new_session=True,
                preexec_fn=limit_output,
            )
            try:
                process.communicate(json.dumps(request), timeout=timeout)
            except subprocess.TimeoutExpired:
                expired = True
                os.killpg(process.pid, signal.SIGKILL)
                process.communicate(timeout=10)
        receipt = {
            "started": started,
            "finished": time.time(),
            "returncode": process.returncode,
            "timed_out": expired,
            "retry_allowed": False,
            "native_mux_only": True,
        }
        stem.with_suffix(".json").write_text(json.dumps(receipt))
        stem.with_suffix(".json").chmod(0o600)
        output = stem.with_suffix(".out").read_bytes()
        if expired or process.returncode or len(output) > 65536:
            raise RuntimeError(
                "Native host action failed; no action retry; private host logs retained"
            )
        return json.loads(output)
