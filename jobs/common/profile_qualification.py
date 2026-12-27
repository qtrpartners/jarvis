"""Owned synthetic profile reproduction on a native allocated runtime.

This fixture uses a temporary SQLite source inside the allocated container. It
does not qualify a real market source or replace cloud PostgreSQL admission tests.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

from jobs.common.profiles import read, verify
from jobs.common.research.project import sha
from jobs.common.resources import (
    MANAGED_DIGEST,
    Admission,
    AdmissionConfig,
    cost_labels,
    resource_class,
)


def allocation(shape: dict[str, int], root: Path = Path("/sys/fs/cgroup")) -> dict:
    if (root / "cpu.max").exists() and (root / "memory.max").exists():
        quota, period = (root / "cpu.max").read_text().split()
        memory = int((root / "memory.max").read_text())
        kind = "cgroup-v2"
    elif (root / "cpu/cpu.cfs_quota_us").exists() and (
        root / "memory/memory.limit_in_bytes"
    ).exists():
        quota = (root / "cpu/cpu.cfs_quota_us").read_text().strip()
        period = (root / "cpu/cpu.cfs_period_us").read_text().strip()
        memory = int((root / "memory/memory.limit_in_bytes").read_text())
        kind = "cgroup-v1"
    elif os.environ.get("CLOUD_RUN_JOB"):
        # Cloud Run can hide cgroups. No local limit is invented: the controller
        # must verify this exact execution's native resource specification.
        return {"kind": "cloud_run_execution_readback_required", "cpu": None, "memory_gib": None}
    else:
        raise ValueError("native resource observations are unavailable")
    if quota == "max" or int(quota) <= 0:
        raise ValueError("native CPU limit is unbounded")
    measured_cpu = int(quota) / int(period)
    if measured_cpu != shape["cpu"]:
        if not os.environ.get("CLOUD_RUN_JOB") or not 0 < measured_cpu < shape["cpu"]:
            raise ValueError("native CPU limit differs from the requested class")
        # Cloud Run reserves CPU for its platform (observed 3.721 of a 4-vCPU
        # allocation). Retain the measured quota; require authenticated execution
        # specification readback for the allocated/billed class separately.
        kind = "cloud_run_cgroup_with_reserved_cpu_readback_required"
    if memory != shape["memory_gib"] * 1024**3:
        raise ValueError("native memory limit differs from the requested class")
    return {"kind": kind, "cpu": measured_cpu, "memory_gib": shape["memory_gib"]}


def _qualify(resource: str) -> dict:
    import jupytext
    import nbformat

    from ctl.research.scaffold import initialize
    from ctl.research.service import verify_result
    from jobs.common.profiles import workload
    from jobs.common.research.api import prepare, preview
    from jobs.common.research.fixture import seed
    from jobs.common.research.project import check_notebooks, execute_notebooks, source_contract

    identity = read()
    verify(identity)
    identity.allows(resource)
    shape = resource_class(resource)
    allocation_evidence = allocation(shape)
    with tempfile.TemporaryDirectory(prefix="jarvis-profile-qualification-") as temporary:
        root = Path(temporary)
        env = seed(root / "database", "profiles", "qualification")
        admission = json.loads(env["RP_RESOURCE_CONFIG"])
        admission["managed"] = True
        env["RP_RESOURCE_CONFIG"] = json.dumps(admission)
        os.environ.update(env)
        project = root / "project"
        initialize(project, "profiles", "qualification")
        (project / "src/rp_profiles/study.py").write_text(
            "from jobs.common.profiles import workload\n"
            "def run(context):\n"
            f"    result = workload({identity.profile!r})\n"
            "    prices = context.table('prices').column('close').to_pylist()\n"
            "    return result | {'mean_close': sum(prices) / len(prices),\n"
            "                     'instrument_count': float(len(prices))}\n"
        )
        expected = workload(identity.profile) | {"mean_close": 11.5, "instrument_count": 2.0}
        # Keep the maintained generated applications and assert every numerical
        # metric independently in their fresh interpreters, without saving outputs.
        notebook_path = project / "notebooks/jupyter/study.ipynb"
        notebook = nbformat.read(notebook_path, as_version=4)
        notebook.cells[-1].source += f"\nassert metrics == {expected!r}"
        nbformat.write(notebook, notebook_path)
        jupytext.write(notebook, notebook_path.with_suffix(".py"), fmt="py:percent")
        native = project / "notebooks/marimo/study.py"
        native.write_text(
            native.read_text().replace(
                '    assert metrics["mean_close"] == 11.5', f"    assert metrics == {expected!r}"
            )
        )
        for arguments in (
            ["add", "."],
            [
                "-c",
                "user.name=Jarvis Qualification",
                "-c",
                "user.email=qualification@example.invalid",
                "commit",
                "-m",
                "Qualify profile",
            ],
        ):
            subprocess.run(
                ["git", "-C", str(project), *arguments], capture_output=True, check=True, timeout=30
            )
        check_notebooks(project)
        build = source_contract(project)
        day = date(2026, 12, 20)
        if preview(project, day, seed=17) != expected:
            raise ValueError("maintained preview differs from numerical contract")
        execute_notebooks(project)
        request = prepare(
            project,
            day,
            image_digest=os.environ["RP_IMAGE_DIGEST"],
            resource=resource,
            seed=17,
            runtime_profile=identity,
        )
        build_file = root / "build.json"
        build_file.write_text(build.model_dump_json())
        worker = (
            os.environ
            | env
            | {
                "RP_RESEARCH_REQUEST": request.model_dump_json(),
                "RP_RESOURCE_CLASS": resource,
                "RP_RESEARCH_PROJECT_ROOT": str(project),
                "RP_RESEARCH_BUILD_FILE": str(build_file),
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
                str(day),
                "--run-id",
                request.run_id,
            ],
            capture_output=True,
            text=True,
            timeout=shape["timeout_seconds"] + 30,
            env=worker,
        )
        if completed.returncode:
            raise RuntimeError("detached research failed: " + completed.stderr[-2000:])
        prefix = Path(env["RP_LOCAL_ROOT"]) / "artifacts/research" / request.run_id
        manifest = verify_result(
            {
                "run_id": request.run_id,
                "request": request.model_dump(mode="json"),
                "output_uri": str(prefix),
            }
        )
        if manifest.metrics != expected:
            raise ValueError("batch and notebook results differ")
        return {
            "scope": "native_allocation_synthetic_database_reproduction",
            "profile": identity.profile,
            "identity": identity.model_dump(mode="json"),
            "resource": resource,
            "requested_cpu": shape["cpu"],
            "allocation_evidence": allocation_evidence,
            "requested_memory_gib": shape["memory_gib"],
            "metrics": expected,
            "jupyter_marimo_batch_equal": True,
            "manifest_sha256": sha((prefix / "run-manifest.json").read_bytes()),
            "manifest": manifest.model_dump(mode="json"),
            "source_sha": os.environ["RP_SOURCE_SHA"],
            "maintained_project_commit": build.code_commit,
            "result_sha256": manifest.outputs[0].sha256,
        }


def qualify(resource: str) -> dict:
    # Cloud runs reserve the actual shared PostgreSQL ledger before fixture work.
    # Local reproduction is explicitly separate and can use its owned SQLite ledger.
    if os.environ.get("RP_CLOUD") not in {"gcp", "aws", "azure"}:
        return _qualify(resource)
    config = AdmissionConfig.from_env()
    if not config.managed:
        raise ValueError("native qualification requires managed shared admission")
    ledger = Admission(config)
    attempt = None
    labels = cost_labels(resource)
    try:
        attempt = ledger.acquire(resource, labels)
        result = _qualify(resource)
        ledger.finish(attempt, "complete")
        return result | {
            "shared_postgresql_admission": True,
            "managed_policy_hash": MANAGED_DIGEST,
            "native_attempt": attempt,
            "native_cost_labels": labels,
        }
    except BaseException:
        if attempt is not None:
            ledger.finish(attempt, "failed")
        raise
    finally:
        ledger.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resource", required=True)
    print(json.dumps(qualify(parser.parse_args().resource), sort_keys=True))
