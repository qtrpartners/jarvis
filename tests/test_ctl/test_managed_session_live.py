"""Opt-in real editor admission, workspace ownership and idle cleanup on Linux."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

import pytest

from jobs.common.research.fixture import seed
from jobs.common.resources import Admission, AdmissionConfig


@pytest.mark.skipif(
    sys.platform != "linux" or not os.environ.get("JARVIS_PROFILE_SESSION_IMAGE"),
    reason="requires an explicitly selected Linux profile image and Docker",
)
def test_owned_editor_idles_out_without_refunding_admission(tmp_path):
    def docker(*args):
        return subprocess.check_output(["docker", *args], text=True, timeout=60).strip()

    image = os.environ["JARVIS_PROFILE_SESSION_IMAGE"]
    image = json.loads(docker("image", "inspect", image))[0]["Id"]
    profile = tmp_path / "runtime-profile.json"
    profile.write_text(
        docker("run", "--rm", "--entrypoint", "cat", image, "/app/runtime-profile.json")
    )
    name = "rex003-session-db-" + uuid.uuid4().hex[:12]
    process = None
    ledger = None
    try:
        docker(
            "run",
            "--detach",
            "--name",
            name,
            "--env",
            "POSTGRES_DB=jarvis_test",
            "--env",
            "POSTGRES_PASSWORD=jarvis-test-only",
            "postgres@sha256:23af655ba1ddf74eaa002e3deaf5fce022ab8791672336a7c1fb0ef2d57efb7f",
        )
        for _ in range(30):
            ready = subprocess.run(
                ["docker", "exec", name, "pg_isready", "-U", "postgres"],
                capture_output=True,
                timeout=10,
            )
            if ready.returncode == 0:
                break
            time.sleep(0.2)
        else:
            pytest.fail("owned session database did not become ready")
        address = json.loads(docker("inspect", name))[0]["NetworkSettings"]["IPAddress"]
        env = seed(tmp_path / "fixture", "session", "researcher")
        env |= {"RP_CLOUD": "gcp", "RP_SESSION_TEST_AUTH": '{"password":"jarvis-test-only"}'}
        env["RP_RESOURCE_CONFIG"] = json.dumps(
            {
                "state": {
                    "plugin": "postgresql",
                    "host": address,
                    "database": "jarvis_test",
                    "user": "postgres",
                    "sslmode": "disable",
                    "credential_env": "RP_SESSION_TEST_AUTH",
                },
                "initialize": True,
                "managed": True,
            }
        )
        config = AdmissionConfig.from_env(env)
        ledger = Admission(config, env)
        workspace = tmp_path / "workspace"
        workspace.mkdir(mode=0o700)
        saved = workspace / "owned.py"
        saved.write_text("# owned synthetic workspace\n")
        with socket.socket() as bound:
            bound.bind(("127.0.0.1", 0))
            port = bound.getsockname()[1]
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "ctl.main",
                "research",
                "session",
                str(workspace),
                "--image",
                image,
                "--profile-identity",
                str(profile),
                "--resource",
                "small",
                "--idle",
                "10",
                "--ttl",
                "40",
                "--port",
                str(port),
            ],
            env=os.environ | env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        observed = False
        deadline = time.monotonic() + 60
        while process.poll() is None and time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/api/status", timeout=1
                ) as response:
                    observed |= response.status == 200
            except (urllib.error.URLError, TimeoutError):
                pass
            time.sleep(0.2)
        output = process.communicate(timeout=10)[0]
        assert observed, output
        assert process.returncode == 124, output
        row = ledger.store.execute(
            "SELECT status,cpu_seconds,labels FROM resource_attempt"
        ).fetchone()
        assert row[0:2] == ("idle", 1830)
        assert json.loads(row[2])["cost_owner"] == "researcher"
        assert saved.read_text() == "# owned synthetic workspace\n"
        assert saved.stat().st_uid == os.getuid()
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            process.wait(timeout=30)
        if ledger is not None:
            ledger.close()
        docker("rm", "--force", name)
