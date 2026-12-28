"""Produce the dashboard's source manifest in the actual frozen Linux image."""

import os
import subprocess
import uuid
from pathlib import Path

from jobs.common.research.models import RunManifest

NOTEBOOK = """import marimo

app = marimo.App()

@app.cell
def _():
    import marimo as mo
    import os
    os.environ["RP_DASHBOARD_PROFILE"] = "1"
    from jobs.common.dashboard.runtime import context
    dashboard = context()
    scale = mo.ui.slider(1, 9, value=2, label="Scale")
    mo.vstack([mo.md("Synthetic fixture dashboard"),
               mo.md(dashboard.provenance["notice"]),
               mo.md("Pinned known-at: " + dashboard.provenance["known_at"]),
               mo.md(" | ".join(item["dataset"] + ": " + item["snapshot"] + "/" + item["revision"]
                                for item in dashboard.provenance["inputs"])), scale])
    return dashboard, mo, scale

@app.cell
def _(dashboard, mo, scale):
    try:
        result = dashboard.query({"scale": scale.value})
        mo.output.replace(mo.vstack([mo.md("Pinned inputs; not a current-market feed."),
                   mo.md(f"Mean close: {result['mean_close']:.4f}")]))
    except Exception:
        mo.output.replace(mo.md("Data unavailable. Retry after access and service are restored."))
    return

if __name__ == "__main__":
    app.run()
"""

SCRIPT = """import json, os
from datetime import date
from pathlib import Path
from jobs.common.research.api import prepare
from jobs.common.research.project import source_contract
from jobs.common.profiles import read
from jobs.common.harness import main
from jobs.research import run
project=Path("/research-project")
profile=read()
request=prepare(project,date(2026,12,20),image_digest=os.environ["RP_IMAGE_DIGEST"],
                runtime_profile=profile,seed=17,cache_mode="bypass",clean=True)
build=source_contract(project)
Path("/tmp/build.json").write_text(build.model_dump_json())
os.environ.update(RP_RESEARCH_REQUEST=request.model_dump_json(),
                  RP_RESOURCE_CLASS=request.resource_class,PYTHONHASHSEED=str(request.seed),
                  RP_RESEARCH_PROJECT_ROOT=str(project),RP_RESEARCH_BUILD_FILE="/tmp/build.json",
                  RP_RESEARCH_PLATFORM_LOCK="/app/uv.lock")
assert main("research",run,["--date",str(request.run_date),"--run-id",request.run_id])==0
manifest=Path("/outputs/artifacts/research")/request.run_id/"run-manifest.json"
Path("/outputs/exact-manifest.json").write_bytes(manifest.read_bytes())
"""


def manifest(f, notebook=NOTEBOOK):
    import docker

    project = f["project"]
    (project / "notebooks/marimo/study.py").write_text(notebook)
    subprocess.run(
        ["git", "-C", str(project), "add", "notebooks/marimo/study.py"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(project), "commit", "-m", "Reviewed synthetic live fixture"],
        check=True,
        capture_output=True,
    )
    for path in (project, *project.rglob("*")):
        path.chmod(0o755 if path.is_dir() else 0o644)
    policy = f["workspace_policy"]
    environment = f["environment"]() | {
        "RP_ANALYSIS_CONFIG": f["workspace_users"]["alice"].analysis.model_dump_json(),
        "RP_LOCAL_ROOT": "/outputs",
        "RP_IMAGE_DIGEST": policy.image_digest,
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "safe.directory",
        "GIT_CONFIG_VALUE_0": "/research-project",
        "PYTHONHASHSEED": "17",
    }
    ca = Path(os.environ["RP_WORKSPACE_DATABASE_CA_FILE"])
    output = project.parent / ("native-worker-output-" + uuid.uuid4().hex[:12])
    output.mkdir(mode=0o700)
    os.chown(output, 50000, 50000)
    client = docker.from_env()
    container = client.containers.create(
        policy.image,
        ["python", "-c", SCRIPT],
        name="jarvis-dash-source-" + uuid.uuid4().hex[:12],
        labels={"com.jarvis.task": "rex008-dashboard-source"},
        entrypoint=[],
        user="50000:50000",
        environment=environment,
        read_only=True,
        cap_drop=["ALL"],
        security_opt=["no-new-privileges:true"],
        network_mode="host",
        extra_hosts={e.hostname: e.address for e in policy.egress},
        nano_cpus=1_000_000_000,
        mem_limit=2 * 1024**3,
        pids_limit=128,
        volumes={
            str(project): {"bind": "/research-project", "mode": "ro"},
            str(output): {"bind": "/outputs", "mode": "rw"},
            str(ca): {"bind": "/run/workspace/ca.pem", "mode": "ro"},
        },
        tmpfs={
            "/tmp": "rw,nosuid,nodev,size=134217728,mode=1777",
        },
    )
    try:
        container.start()
        assert container.wait(timeout=120)["StatusCode"] == 0, "actual-image source worker failed"
        raw = (output / "exact-manifest.json").read_bytes()
        assert len(raw) < 1_000_000
        value = RunManifest.model_validate_json(raw)
        assert value.request.runtime_profile == policy.profile
        assert value.request.image_digest == policy.image_digest
        return value
    finally:
        container.remove(force=True)
