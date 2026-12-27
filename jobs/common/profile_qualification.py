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
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from jobs.common.profiles import read, verify
from jobs.common.research.models import BuildContract, ResearchRequest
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
    if quota == "max" or int(quota) <= 0 or int(quota) / int(period) != shape["cpu"]:
        raise ValueError("native CPU limit differs from the requested class")
    if memory != shape["memory_gib"] * 1024**3:
        raise ValueError("native memory limit differs from the requested class")
    return {"kind": kind, "cpu": shape["cpu"], "memory_gib": shape["memory_gib"]}


def _qualify(resource: str) -> dict:
    import nbformat
    from nbclient import NotebookClient

    from ctl.research.service import verify_result
    from jobs.common.analysis import AnalysisPolicy
    from jobs.common.research.fixture import seed
    from jobs.common.research.runner import pin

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
        source = project / "src/rp_profiles"
        source.mkdir(parents=True)
        (source / "__init__.py").write_text("")
        (source / "study.py").write_text(
            "from jobs.common.profiles import workload\n"
            "def run(context):\n"
            f"    result = workload({identity.profile!r})\n"
            "    prices = context.table('prices').column('close').to_pylist()\n"
            "    return result | {'mean_close': sum(prices) / len(prices)}\n"
        )
        (project / "research.toml").write_text(
            'schema_version = 1\n[project]\nname = "profiles"\n'
            'entrypoint = "rp_profiles.study:run"\nuniverse_role = "universe"\n'
            '[[inputs]]\nrole = "universe"\ndataset = "universe"\nday_offset = -1\n'
            '[[inputs]]\nrole = "prices"\ndataset = "prices"\nday_offset = 0\n'
            '[parameters.schema]\ntype = "object"\nadditionalProperties = false\n'
        )
        files = {
            str(p.relative_to(project)): sha(p.read_bytes())
            for p in project.rglob("*")
            if p.is_file()
        }
        from jobs.common.data_access.contracts import canonical_json

        build = BuildContract(
            project="profiles",
            entrypoint="rp_profiles.study:run",
            code_commit=os.environ["RP_SOURCE_SHA"],
            code_tree_hash=sha(canonical_json(files)),
            dependency_lock_hash=identity.lock_hash,
            source_files=files,
        )
        policy = AnalysisPolicy.from_env()
        day = date(2026, 12, 20)
        request = ResearchRequest(
            run_id=os.urandom(16).hex(),
            project="profiles",
            actor="qualification",
            environment="dev",
            run_date=day,
            known_at=datetime.combine(day, datetime.max.time(), UTC),
            mode="as_known",
            resource_class=resource,
            code_commit=build.code_commit,
            code_tree_hash=build.code_tree_hash,
            dependency_lock_hash=build.dependency_lock_hash,
            image_digest=os.environ["RP_IMAGE_DIGEST"],
            image_reference=os.environ["RP_IMAGE_DIGEST"],
            runtime_profile=identity,
            entrypoint=build.entrypoint,
            parameters={},
            seed=17,
            universe_role="universe",
            inputs=(
                pin(
                    policy,
                    "universe",
                    "universe",
                    day - timedelta(days=1),
                    datetime.combine(day - timedelta(days=1), datetime.max.time(), UTC),
                ),
                pin(
                    policy, "prices", "prices", day, datetime.combine(day, datetime.max.time(), UTC)
                ),
            ),
        )
        request_file, build_file = root / "request.json", root / "build.json"
        request_file.write_text(request.model_dump_json())
        build_file.write_text(build.model_dump_json())
        common = (
            "import json\nfrom pathlib import Path\n"
            "from jobs.common.research.models import ResearchRequest,BuildContract\n"
            "from jobs.common.research.runner import evaluate\n"
            f"request=ResearchRequest.model_validate_json(Path({str(request_file)!r}).read_bytes())\n"
            f"build=BuildContract.model_validate_json(Path({str(build_file)!r}).read_bytes())\n"
            f"metrics=evaluate(request,Path({str(project)!r}),build)\n"
        )
        notebook = nbformat.v4.new_notebook(
            cells=[nbformat.v4.new_code_cell(common + "print(json.dumps(metrics,sort_keys=True))")]
        )
        executed = NotebookClient(notebook, timeout=120, kernel_name="python3").execute()
        output = executed.cells[0].outputs[-1]["text"]
        expected = json.loads(output)
        # The second editor executes the same maintained function in another process.
        native = root / "native.py"
        native.write_text(
            "import marimo\napp=marimo.App()\n@app.cell\ndef _():\n"
            + "\n".join("    " + line for line in common.splitlines())
            + "\n    print(json.dumps(metrics,sort_keys=True))\n    return (metrics,)\n"
        )
        native_run = subprocess.run(
            [
                sys.executable,
                "-c",
                "import runpy,sys;runpy.run_path(sys.argv[1])['app'].run()",
                str(native),
            ],
            capture_output=True,
            text=True,
            timeout=120,
            check=True,
        )
        if json.loads(native_run.stdout.strip().splitlines()[-1]) != expected:
            raise ValueError("native and Jupyter results differ")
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
            "source_sha": build.code_commit,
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
