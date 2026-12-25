"""Generated CI, clean notebook execution and independent pinned batch reproduction."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import nbformat
import pytest
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager
from nbclient import NotebookClient
from pydantic import ValidationError

from ctl.research.scaffold import initialize
from ctl.research.service import verify_result
from jobs.common.data_access.models import DataAccessError
from jobs.common.research.api import prepare, preview
from jobs.common.research.fixture import seed
from jobs.common.research.models import ResearchError, ResearchRequest
from jobs.common.research.project import check_notebooks, source_contract

DAY = date(2026, 12, 20)


def test_published_schema_matches_runtime_contract():
    from jobs.common.research.models import RunManifest

    schema = Path(__file__).resolve().parents[2] / "schemas/research-run-manifest.v1.json"
    assert json.loads(schema.read_text()) == RunManifest.model_json_schema()


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / "project"
    initialize(root, "alpha", "alice")
    env = seed(tmp_path / "fixture", "alpha", "alice")
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return root, env


def test_generated_project_ci_and_clean_notebook(project, tmp_path):
    root, env = project
    check_notebooks(root)
    subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        cwd=root,
        env=os.environ | env,
        check=True,
        capture_output=True,
        timeout=60,
    )
    expected = preview(root, DAY, seed=17)
    kernel = tmp_path / "kernels" / "jarvis-research"
    kernel.mkdir(parents=True)
    (kernel / "kernel.json").write_text(
        json.dumps(
            {
                "argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
                "display_name": "Research fixture",
                "language": "python",
            }
        )
    )
    manager = KernelManager(
        kernel_name="jarvis-research",
        kernel_spec_manager=KernelSpecManager(kernel_dirs=[str(kernel.parent)]),
    )
    notebook = NotebookClient(
        nbformat.read(root / "notebooks/jupyter/study.ipynb", as_version=4), km=manager, timeout=60
    ).execute(cwd=str(root), env=os.environ | env)
    manager.shutdown_kernel(now=True)
    assert str(expected["mean_close"]) in str(notebook.cells[-1].outputs)
    executed = subprocess.run(
        [
            sys.executable,
            "-c",
            "import json,runpy; "
            "print(json.dumps(dict(runpy.run_path('notebooks/marimo/study.py')['app'].run()[1])"
            "['metrics']))",
        ],
        cwd=root,
        env=os.environ | env,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    assert json.loads(executed.stdout.strip().splitlines()[-1]) == expected
    check_notebooks(root)  # Execution did not persist incidental outputs into source.


@pytest.mark.parametrize("source", ["import requests", "open('private.csv')", "eval('1')"])
def test_native_notebook_input_guard_never_executes_user_code(project, source):
    root, _ = project
    path = root / "notebooks/marimo/study.py"
    path.write_text(
        path.read_text().replace(
            "    import marimo as mo", "    " + source + "\n    import marimo as mo"
        )
    )
    with pytest.raises(ResearchError, match="alternate data-input"):
        check_notebooks(root)


def test_legacy_jupyter_projects_and_scratch_remain_compatible(project):
    root, _ = project
    import shutil

    shutil.rmtree(root / "notebooks/marimo")
    for path in (root / "notebooks/jupyter").iterdir():
        path.rename(root / "notebooks" / path.name)
    (root / "notebooks/scratch/experimental.py").write_text("this is not valid Python!")
    check_notebooks(root)


def test_independent_batch_manifest_survives_workspace_loss(project, tmp_path):
    root, env = project
    expected = preview(root, DAY, seed=17)
    request = prepare(root, DAY, image_digest="sha256:" + "a" * 64, seed=17)
    build = source_contract(root)
    # Copy the committed source to a separate build tree, as the image builder does.
    import shutil

    baked = tmp_path / "baked"
    shutil.copytree(root, baked, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    build_file = tmp_path / "build.json"
    build_file.write_text(build.model_dump_json())
    worker = (
        os.environ
        | env
        | {
            "RP_RESEARCH_REQUEST": request.model_dump_json(),
            "RP_IMAGE_DIGEST": request.image_digest,
            "RP_RESOURCE_CLASS": "medium",
            "RP_RESEARCH_PROJECT_ROOT": str(baked),
            "RP_RESEARCH_BUILD_FILE": str(build_file),
            "RP_RESEARCH_PLATFORM_LOCK": str(baked / "environment/uv.lock"),
            "RP_ANALYSIS_MODE": "governed",
        }
    )
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "jobs.common.resources",
            "exec",
            "research",
            "--date",
            str(DAY),
            "--run-id",
            request.run_id,
        ],
        env=worker,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    prefix = Path(env["RP_LOCAL_ROOT"]) / "artifacts/research" / request.run_id
    record = {
        "output_uri": str(prefix),
        "run_id": request.run_id,
        "request": request.model_dump(mode="json"),
    }
    manifest = verify_result(record)
    assert manifest.metrics == expected
    assert manifest.request.code_commit == build.code_commit
    assert all(pin.known_at <= request.known_at for pin in manifest.inputs)
    # Loss of the original notebook working tree cannot remove the durable result.
    shutil.rmtree(root)
    assert verify_result(record).metrics == expected
    original = (prefix / "_SUCCESS").read_bytes()
    # A duplicate ID cannot replace or hide the original success receipt.
    duplicate = subprocess.run(
        [
            sys.executable,
            "-m",
            "jobs.common.resources",
            "exec",
            "research",
            "--date",
            str(DAY),
            "--run-id",
            request.run_id,
        ],
        env=worker,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert duplicate.returncode != 0
    assert (prefix / "_SUCCESS").read_bytes() == original
    (prefix / "result.json").write_text('{"metrics":{}}')
    with pytest.raises(ResearchError):
        verify_result(record)


def test_source_drift_and_dirty_notebooks_fail_publication(project):
    root, _ = project
    path = root / "src/rp_alpha/study.py"
    path.write_text(path.read_text() + "\n# changed source\n")
    with pytest.raises(ResearchError, match="clean committed"):
        prepare(root, DAY, image_digest="sha256:" + "a" * 64)
    notebook_path = root / "notebooks/jupyter/study.ipynb"
    notebook = nbformat.read(notebook_path, as_version=4)
    notebook.cells[-1].outputs = [nbformat.v4.new_output("stream", text="private output")]
    nbformat.write(notebook, notebook_path)
    with pytest.raises(ResearchError, match="stripped"):
        check_notebooks(root)


def test_catalog_discovery_is_bounded_and_audited(project):
    from jobs.common.analysis import client

    approved = client()
    rows = approved.publications("prices", DAY, DAY + timedelta(days=1))
    assert len(rows) == 1
    assert rows[0]["dataset"] == "prices"
    assert rows[0]["checksum"]
    assert "close" not in rows[0]
    with pytest.raises(DataAccessError):
        approved.publications("prices", DAY, DAY)


def test_historical_data_rejects_current_universe(project):
    root, _ = project
    request = prepare(root, DAY, image_digest="sha256:" + "a" * 64)
    raw = request.model_dump(mode="json")
    raw["inputs"][1]["partition"] = "2026-12-18"
    with pytest.raises(ValidationError, match="later or stale universe"):
        ResearchRequest.model_validate(raw)


@pytest.mark.parametrize(
    "fault", ["future", "universe", "calendar", "adjustments", "environment", "snapshot"]
)
def test_research_safeguards(project, fault):
    root, _ = project
    request = prepare(root, DAY, image_digest="sha256:" + "a" * 64)
    raw = request.model_dump(mode="json")
    if fault == "future":
        raw["known_at"] = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    elif fault == "universe":
        raw["inputs"][0]["known_at"] = "2026-12-20T01:00:00Z"
    elif fault == "calendar":
        raw["inputs"][1]["documentation"]["calendar"] = "different_calendar"
    elif fault == "adjustments":
        raw["inputs"][1]["documentation"]["adjustments"] = "point_in_time_adjusted"
    else:
        from jobs.common.research.runner import evaluate

        if fault == "environment":
            raw["environment"] = "stage"
        else:
            raw["inputs"][1]["checksum"] = "0" * 64
        modified = ResearchRequest.model_validate(raw)
        with pytest.raises(ResearchError):
            evaluate(modified, root, source_contract(root))
        return
    with pytest.raises((ValidationError, ResearchError)):
        ResearchRequest.model_validate(raw)
