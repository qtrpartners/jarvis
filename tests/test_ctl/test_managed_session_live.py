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

import psycopg
import pytest

from jobs.common.analysis import AnalysisPolicy, QueryAudit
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
    certificates = tmp_path / "tls"
    certificates.mkdir()
    try:
        docker(
            "run",
            "--detach",
            "--rm",
            "--name",
            name,
            "--env",
            "POSTGRES_DB=jarvis_test",
            "--env",
            "POSTGRES_PASSWORD=jarvis-test-only",
            "--mount",
            f"type=bind,src={certificates},dst=/fixture,readonly",
            "--entrypoint",
            "/bin/sh",
            "postgres@sha256:23af655ba1ddf74eaa002e3deaf5fce022ab8791672336a7c1fb0ef2d57efb7f",
            "-c",
            "while ! test -f /fixture/ready; do sleep 0.2; done; "
            "mkdir /tmp/tls; cp /fixture/server.* /tmp/tls/; "
            "chown postgres:postgres /tmp/tls/*; chmod 600 /tmp/tls/server.key; "
            "exec docker-entrypoint.sh postgres -c ssl=on "
            "-c ssl_cert_file=/tmp/tls/server.crt -c ssl_key_file=/tmp/tls/server.key",
        )
        address = json.loads(docker("inspect", name))[0]["NetworkSettings"]["IPAddress"]
        subprocess.run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "1",
                "-subj",
                "/CN=rex003-session",
                "-addext",
                "subjectAltName=IP:" + address,
                "-keyout",
                str(certificates / "server.key"),
                "-out",
                str(certificates / "server.crt"),
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )
        (certificates / "server.key").chmod(0o600)
        (certificates / "ready").touch()
        # pg_isready on the Unix socket also succeeds for PostgreSQL's temporary
        # initialization server. Wait for the actual verified TCP/TLS path used
        # by the host and the editor, rather than racing that bootstrap phase.
        for _ in range(60):
            try:
                with psycopg.connect(
                    host=address,
                    dbname="jarvis_test",
                    user="postgres",
                    password="jarvis-test-only",
                    sslmode="verify-full",
                    sslrootcert=str(certificates / "server.crt"),
                    connect_timeout=1,
                ):
                    break
            except psycopg.OperationalError:
                time.sleep(0.2)
        else:
            pytest.fail("owned session database did not accept verified TLS")
        env = seed(tmp_path / "fixture", "session", "researcher")
        env |= {"RP_CLOUD": "gcp", "RP_SESSION_TEST_AUTH": '{"password":"jarvis-test-only"}'}
        env["RP_RESOURCE_CONFIG"] = json.dumps(
            {
                "state": {
                    "plugin": "postgresql",
                    "host": address,
                    "database": "jarvis_test",
                    "user": "postgres",
                    "sslmode": "verify-full",
                    "sslrootcert": str(certificates / "server.crt"),
                    "credential_env": "RP_SESSION_TEST_AUTH",
                },
                "initialize": True,
                "managed": True,
            }
        )
        policy = json.loads(env["RP_ANALYSIS_CONFIG"])
        policy["audit"] = json.loads(env["RP_RESOURCE_CONFIG"])["state"]
        env["RP_ANALYSIS_CONFIG"] = AnalysisPolicy.model_validate(policy).model_dump_json()
        audit = QueryAudit(AnalysisPolicy.from_env(env).audit, env)
        audit.initialize()
        audit.close()
        config = AdmissionConfig.from_env(env)
        ledger = Admission(config, env)
        workspace = tmp_path / "workspace"
        workspace.mkdir(mode=0o700)
        saved = workspace / "owned.py"
        saved.write_text("# owned synthetic workspace\n")
        with socket.socket() as bound:
            bound.bind(("127.0.0.1", 0))
            port = bound.getsockname()[1]
        operator_file = tmp_path / "operator.env"
        operator_file.touch(mode=0o600)
        process = subprocess.Popen(
            [
                sys.executable,
                "-c",
                "import sys;from pathlib import Path;from ctl.commands import _util;"
                "_util.ENV_FILE=Path(sys.argv.pop(1));from ctl.main import main;main()",
                str(operator_file),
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
            except (urllib.error.URLError, TimeoutError, ConnectionError):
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
