"""Local image gate: real Compose, authenticated health and shared-volume restart."""

from __future__ import annotations

import hashlib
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
    cloud = os.environ.get("JARVIS_MARIMO_CLOUD", "aws")
    if cloud not in {"gcp", "aws", "azure"}:
        raise ValueError("invalid image qualification cloud")
    fingerprint = hashlib.sha256(b"synthetic-notebook-qualification-v1").hexdigest()
    repository, tag = image.rsplit(":", 1)
    runtime = tmp_path / "runtime.env"
    runtime.write_text(
        f"IMAGE={repository}\nIMAGE_TAG={tag}\nRP_ENV=dev\n"
        f"RP_CLOUD={cloud}\nRP_CONFIG_FINGERPRINT={fingerprint}\n"
        "RP_STORAGE_URI=/tmp/synthetic-only\nRP_SCRATCH_URI=/tmp/synthetic-only\n"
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
        identities = []
        for service in ("jupyter", "marimo"):
            identifier = docker("ps", "-q", service).strip()
            identities.append(
                json.loads(
                    subprocess.run(
                        ["docker", "inspect", identifier],
                        check=True,
                        capture_output=True,
                        text=True,
                    ).stdout
                )[0]
            )
        assert identities[0]["Image"] == identities[1]["Image"]
        assert all(
            f"RP_CONFIG_FINGERPRINT={fingerprint}" in item["Config"]["Env"] for item in identities
        )
        browser_result = None
        if os.environ.get("JARVIS_NOTEBOOK_BROWSER") == "1":
            from scripts.notebook_browser import qualify

            native = (
                'import marimo\n__generated_with = "0.26.1"\napp = marimo.App()\n'
                '@app.cell\ndef _():\n    value = "original"\n    return (value,)\n'
                'if __name__ == "__main__":\n    app.run()\n'
            )
            docker(
                "exec",
                "-T",
                "jupyter",
                "python",
                "-c",
                "from pathlib import Path; import nbformat; "
                "p=Path('/data/notebooks'); "
                f"(p/'qualification.py').write_text({native!r}); "
                "nbformat.write(nbformat.v4.new_notebook(cells=["
                "nbformat.v4.new_code_cell('value = 1')],metadata={'kernelspec':{"
                "'name':'python3','display_name':'Python 3','language':'python'}}),"
                "p/'qualification.ipynb')",
            )
            token = docker("exec", "-T", "marimo", "cat", "/run/marimo/token").strip()
            browser_result = qualify(
                "http://127.0.0.1:2718",
                "http://127.0.0.1:8888",
                token,
                native_path="/data/notebooks/qualification.py",
                jupyter_path="qualification.ipynb",
            )
            assert token not in docker("logs", "--no-color")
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
            if browser_result:
                docker(
                    "exec",
                    "-T",
                    service,
                    "python",
                    "-c",
                    "from pathlib import Path; import nbformat; p=Path('/data/notebooks'); "
                    "assert 'jarvis-browser-saved' in (p/'qualification.py').read_text(); "
                    "assert 'jarvis-jupyter-saved' in "
                    "nbformat.read(p/'qualification.ipynb',as_version=4).cells[0].source",
                )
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
        evidence = os.environ.get("JARVIS_NOTEBOOK_EVIDENCE")
        if evidence and browser_result:
            Path(evidence).write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "cloud": cloud,
                "image_reference": image,
                        "image_id": identities[0]["Image"],
                        "source_sha": identities[0]["Config"]["Labels"].get(
                            "org.opencontainers.image.revision", "unknown"
                        ),
                        "lock_sha256": hashlib.sha256((ROOT / "uv.lock").read_bytes()).hexdigest(),
                        "configuration_sha256": fingerprint,
                        "checks": browser_result
                        | {
                            "shared_storage_restart": True,
                            "identical_release_identity": True,
                            "invalid_token_denied": True,
                        },
                    },
                    sort_keys=True,
                    indent=2,
                )
                + "\n"
            )
    finally:
        docker("down", "--volumes", "--remove-orphans", timeout=60)
