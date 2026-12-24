"""Local image gate: real Compose, authenticated health and shared-volume restart."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_real_compose_editor_health_and_shared_storage_survive_restart(tmp_path):
    image = os.environ.get("JARVIS_MARIMO_IMAGE")
    if not image:
        pytest.skip("set JARVIS_MARIMO_IMAGE to an already built Linux runtime")
    project = "marimo-gate-" + uuid.uuid4().hex[:10]
    repository, tag = image.rsplit(":", 1)
    runtime = tmp_path / "runtime.env"
    runtime.write_text(
        f"IMAGE={repository}\nIMAGE_TAG={tag}\nRP_ENV=dev\n"
        "RP_CLOUD=aws\nRP_STORAGE_URI=s3://synthetic-only\nRP_SCRATCH_URI=s3://synthetic-only\n"
        "RP_MARIMO_TOKEN_SECRET_ID=synthetic-only-no-cloud-call\n"
    )
    # Test-only token generation happens inside private tmpfs. Production uses
    # the host's attached identity and the reviewed secret reference instead.
    override = tmp_path / "qualification.json"
    initializer = (
        "from pathlib import Path; import secrets,os; "
        "p=Path('/run/marimo/token'); "
        "p.write_text(secrets.token_urlsafe(32)); p.chmod(0o600)"
    )
    override.write_text(
        json.dumps(
            {
                "services": {
                    "marimo": {
                        "entrypoint": [
                            "/bin/bash",
                            "-ec",
                            f"python -c {shlex.quote(initializer)}; "
                            "exec /usr/bin/tini -- /usr/local/bin/entrypoint.sh marimo",
                        ],
                        # Also permits using the earlier qualification image to verify this tree.
                        "volumes": [
                            f"{ROOT / 'ctl/marimo_runtime.py'}:/app/ctl/marimo_runtime.py:ro"
                        ],
                    }
                }
            }
        )
    )
    base = [
        "docker",
        "compose",
        "--project-name",
        project,
        "--env-file",
        str(runtime),
        "-f",
        str(ROOT / "compose/notebook.yml"),
        "-f",
        str(ROOT / "compose/notebook.marimo.yml"),
        "-f",
        str(override),
    ]

    def docker(*arguments, timeout=180):
        return subprocess.run(
            [*base, *arguments], check=True, capture_output=True, text=True, timeout=timeout
        ).stdout

    try:
        docker("up", "-d", "--wait", "--wait-timeout", "150")
        assert json.loads(
            docker("exec", "-T", "marimo", "python", "-m", "ctl.marimo_runtime", "probe")
        )["ready"]
        docker(
            "exec",
            "-T",
            "jupyter",
            "python",
            "-c",
            "from pathlib import Path; "
            "Path('/data/notebooks/qualification.txt').write_text('saved')",
        )
        check = (
            "from pathlib import Path; "
            "assert Path('/data/notebooks/qualification.txt').read_text()=='saved'"
        )
        docker("exec", "-T", "marimo", "python", "-c", check)
        docker("restart", "--timeout", "15")
        docker("up", "-d", "--wait", "--wait-timeout", "90")
        for service in ("jupyter", "marimo"):
            docker("exec", "-T", service, "python", "-c", check)
        assert json.loads(
            docker("exec", "-T", "marimo", "python", "-m", "ctl.marimo_runtime", "probe")
        )["ready"]
        # Kill only the editor process. Container liveness alone cannot satisfy
        # the application health probe.
        docker(
            "exec",
            "-T",
            "marimo",
            "python",
            "-c",
            "from pathlib import Path; Path('/run/marimo/token').write_text('x'*43)",
        )
        result = subprocess.run(
            [*base, "exec", "-T", "marimo", "python", "-m", "ctl.marimo_runtime", "probe"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert result.returncode != 0
        assert "x" * 43 not in result.stdout + result.stderr
    finally:
        docker("down", "--volumes", "--remove-orphans", timeout=60)
