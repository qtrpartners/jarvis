"""Run the exact legacy staging client under explicit, enforced task limits."""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(1, str(Path.cwd()))

from scripts import maintenance_publication as policy  # noqa: E402
from scripts import maintenance_staging as staging  # noqa: E402
from scripts import maintenance_subject as subject  # noqa: E402

LIMITS = {
    "tasks": 1,
    "parallelism": 1,
    "cpu": "1",
    "memory": "1Gi",
    "timeout_seconds": 600,
    "max_retries": 0,
}


def absolute_dag_file(command: list[str], source: Path) -> list[str]:
    """Airflow 3.3.2 requires a file path inside its absolute DAG bundle root."""
    if command[:3] != ["airflow", "dags", "test"]:
        return command
    flag = "--dagfile-path"
    policy.require(command.count(flag) == 1, "Expected one frozen staging DAG file")
    index = command.index(flag) + 1
    policy.require(
        index < len(command) and command[index] == "dags/staging_integration.py",
        "Only the frozen staging DAG file may be normalized",
    )
    root = source.resolve()
    path = (root / command[index]).resolve()
    policy.require(path.is_relative_to(root) and path.is_file(), "Frozen staging DAG is missing")
    result = command.copy()
    result[index] = str(path)
    return result


def bounded_create(command: list[str], run_id: str) -> list[str]:
    if command[:4] != ["gcloud", "run", "jobs", "create"]:
        return command
    policy.require(
        len(command) > 4 and command[4] == "jarvis-p43-" + run_id,
        "Legacy staging may create only its exact task-owned job",
    )
    expected = {
        "--project": "qtr-jarvis-stage",
        "--region": "us-central1",
        "--image": subject.REFERENCE,
        "--service-account": "research-stage-job@qtr-jarvis-stage.iam.gserviceaccount.com",
        "--tasks": "1",
        "--max-retries": "0",
        "--task-timeout": "600s",
    }
    for flag, value in expected.items():
        policy.require(
            command.count(flag) == 1 and command[command.index(flag) + 1] == value,
            "Legacy job creation differs from the frozen bounded contract",
        )
    policy.require(
        not any(flag in command for flag in ["--cpu", "--memory", "--parallelism"]),
        "Legacy resource limits must be set only by the trusted wrapper",
    )
    return [*command, "--cpu", "1", "--memory", "1Gi", "--parallelism", "1"]


def load_legacy(path: Path):
    policy.require(
        policy.sha(path) == staging.LEGACY_HARNESS_SHA256,
        "Legacy application staging client changed",
    )
    spec = importlib.util.spec_from_file_location("jarvis_frozen_staging_client", path)
    policy.require(spec is not None and spec.loader is not None, "Legacy loader unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main() -> int:
    staging.check_source(Path.cwd())
    staging.check_runtime()
    subject.guard("maintenance-staging", "staging")
    run_id = os.environ["GITHUB_RUN_ID"] + "-" + os.environ["GITHUB_RUN_ATTEMPT"]
    policy.require(
        os.environ["GITHUB_RUN_ATTEMPT"] == "1" and len(run_id) <= 40,
        "No legacy staging retry or unbounded task identifier",
    )
    legacy = load_legacy(Path.cwd() / "scripts/gcp_staging_integration.py")
    base = legacy.CommandRunner

    class BoundedRunner(base):
        def run(self, command, **kwargs):
            command = absolute_dag_file(command, Path.cwd())
            return super().run(bounded_create(command, run_id), **kwargs)

    legacy.CommandRunner = BoundedRunner
    return legacy.main()


if __name__ == "__main__":
    raise SystemExit(main())
