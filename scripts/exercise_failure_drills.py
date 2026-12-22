"""P6.6 isolated local failure exercises; never accepts a live connection/profile.

Owns one disposable PostgreSQL server, then invokes container-scoped Airflow
fault/restore exercises. Reports operational aggregates, never production SLOs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
POSTGRES = "postgres:16@sha256:f1c3376c26f2609ab9f29f71f824103fe2fcd8ee0346485cb6122a4f93df6f94"
INCREMENTAL = "tests/test_data_access/test_incremental.py::"
RESOURCES = "tests/test_jobs/test_resources.py::"
CASES = {
    "consumer_precommit_kill": INCREMENTAL
    + "test_killed_process_cannot_leave_partial_rows_or_checkpoint",
    "consumer_postcommit_kill": INCREMENTAL
    + "test_killed_process_after_commit_resumes_without_duplicate",
    "consumer_ack_loss": INCREMENTAL + "test_commit_acknowledgement_loss_does_not_duplicate",
    "malformed_database_result": INCREMENTAL
    + "test_invalid_result_schema_is_quarantined_without_advancing",
    "database_permission_revoked": INCREMENTAL
    + "test_native_permission_revocation_preserves_checkpoint_and_recovers",
    "database_unavailable": INCREMENTAL
    + "test_real_unavailable_database_endpoint_does_not_acknowledge",
    "batch_timeout_descendants": RESOURCES + "test_timeout_kills_descendants_before_return",
    "batch_cancel": RESOURCES + "test_cancellation_stops_supervised_work",
}


def command(args: list[str], env: dict[str, str], timeout: int = 60) -> str:
    result = subprocess.run(
        args, env=env, cwd=ROOT, capture_output=True, text=True, timeout=timeout, check=False
    )
    if result.returncode:
        # Provider/process output stays out of the aggregate report.
        raise RuntimeError(f"drill command failed: {args[0]} (exit {result.returncode})")
    return result.stdout


def exercise(directory: Path, image: str) -> dict:
    if os.environ.get("RP_ENV") == "prod" or os.environ.get("RP_ANALYSIS_MODE") == "governed":
        raise ValueError("failure fixtures refuse production/governed sessions")
    if directory.is_symlink() or directory.exists():
        raise ValueError("use a new private evidence directory")
    if not image or image.startswith("-"):
        raise ValueError("a prebuilt local runtime image is required")
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("RP_", "AIRFLOW_", "JARVIS_TEST_"))
    }
    host = env.get("DOCKER_HOST", "")
    if host and not host.startswith("unix://"):
        raise ValueError("only a local Unix Docker daemon is allowed")
    endpoint = command(
        ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"], env
    ).strip()
    if not endpoint.startswith("unix://"):
        raise ValueError("only a local Unix Docker context is allowed")
    image_id = command(["docker", "image", "inspect", "--format", "{{.Id}}", image], env).strip()
    source_commit = command(["git", "rev-parse", "HEAD"], env).strip()
    qualified_files = [
        "scripts/exercise_failure_drills.py",
        "scripts/smoke-image.sh",
        "tests/test_data_access/test_incremental.py",
        "tests/test_jobs/test_resources.py",
        "jobs/common/data_access/incremental.py",
        "jobs/common/resources.py",
        "jobs/common/platform_probe.py",
    ]
    source_hashes = {
        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in qualified_files
    }
    directory.mkdir(parents=True, mode=0o700)
    name = "jarvis-failure-" + uuid4().hex[:12]
    smoke_suffix = "failure-" + uuid4().hex[:12]
    env["JARVIS_SMOKE_SUFFIX"] = smoke_suffix
    smoke_names = [
        "jarvis-smoke-" + role + "-" + smoke_suffix
        for role in ("feed", "notebook", "api", "scheduler", "db")
    ]
    started = datetime.now(UTC)
    cases = []
    cleanup_ok = False
    failure = None
    active_scenario = "fixture_setup"
    try:
        command(
            [
                "docker",
                "run",
                "--detach",
                "--name",
                name,
                "--env",
                "POSTGRES_DB=jarvis_test",
                "--env",
                "POSTGRES_PASSWORD=jarvis-test-only",
                "--publish",
                "127.0.0.1::5432",
                POSTGRES,
            ],
            env,
        )
        port = command(["docker", "port", name, "5432/tcp"], env).strip().rsplit(":", 1)[1]
        ready = False
        for _ in range(30):
            result = subprocess.run(
                ["docker", "exec", name, "pg_isready", "-U", "postgres"],
                env=env,
                capture_output=True,
                timeout=10,
            )
            if result.returncode == 0:
                ready = True
                break
            time.sleep(1)
        if not ready:
            raise RuntimeError("fixture database readiness failed")
        env["JARVIS_TEST_POSTGRES_PORT"] = port
        for label, node in CASES.items():
            active_scenario = label
            before = time.monotonic()
            junit = directory / f"{label}.xml"
            command([sys.executable, "-m", "pytest", "-q", node, "--junitxml", str(junit)], env, 90)
            parsed = ElementTree.parse(junit)
            tests = list(parsed.iter("testcase"))
            # SQLite skips for native-only cases are expected; PostgreSQL must pass.
            passing = [
                test
                for test in tests
                if test.find("skipped") is None
                and test.find("failure") is None
                and test.find("error") is None
            ]
            if not passing or any(
                test.find("failure") is not None or test.find("error") is not None for test in tests
            ):
                raise RuntimeError("drill lacks successful test evidence")
            if "test_incremental" in node and not any(
                "postgresql" in test.attrib["name"] for test in passing
            ):
                raise RuntimeError("native PostgreSQL drill was skipped")
            cases.append(
                {
                    "scenario": label,
                    "passed": True,
                    "scope": "local_fixture",
                    "passed_cases": len(passing),
                    "elapsed_seconds": time.monotonic() - before,
                }
            )
            junit.unlink()  # Keep aggregates only, not captured test/tool output.
        active_scenario = "control_and_metadata_container_faults"
        output = command(
            ["bash", "scripts/smoke-image.sh", image, "gcp", "--failure-drills"], env, 600
        )
        native = [
            json.loads(line.split("=", 1)[1])
            for line in output.splitlines()
            if line.startswith("JARVIS_FAILURE_DRILL=")
        ]
        if {row["scenario"] for row in native} != {
            "control_process_loss",
            "metadata_logical_restore",
        }:
            raise RuntimeError("container fault evidence incomplete")
        if not all(row["passed"] is True for row in native):
            raise RuntimeError("container fault exercise failed")
        cases.extend(dict(row, scope="local_disposable_airflow_postgresql") for row in native)
    except (Exception, KeyboardInterrupt) as error:
        failure = type(error).__name__
    finally:
        try:
            result = subprocess.run(
                ["docker", "rm", "--force", "--volumes", name],
                env=env,
                capture_output=True,
                timeout=30,
            )
            cleanup_ok = result.returncode == 0
            subprocess.run(
                ["docker", "rm", "--force", "--volumes", *smoke_names],
                env=env,
                capture_output=True,
                timeout=30,
            )
            subprocess.run(
                ["docker", "network", "rm", "jarvis-smoke-" + smoke_suffix],
                env=env,
                capture_output=True,
                timeout=30,
            )
            remaining = command(["docker", "ps", "-a", "--format", "{{.Names}}"], env).splitlines()
            networks = command(
                ["docker", "network", "ls", "--format", "{{.Name}}"], env
            ).splitlines()
            cleanup_ok = (
                cleanup_ok
                and not set(smoke_names).intersection(remaining)
                and ("jarvis-smoke-" + smoke_suffix not in networks)
            )
        except (OSError, RuntimeError, subprocess.SubprocessError):
            cleanup_ok = False
        for junit in directory.glob("*.xml"):
            junit.unlink()
    report = {
        "schema_version": 1,
        "scope": "p6.6_local_synthetic_only",
        "started_at": started.isoformat(),
        "finished_at": datetime.now(UTC).isoformat(),
        "runtime_image": image,
        "runtime_image_id": image_id,
        "source_commit": source_commit,
        "qualified_source_sha256": source_hashes,
        "failed_stage": active_scenario if failure else None,
        "scenarios": cases,
        "fixture_database_removed": cleanup_ok,
        "passed": failure is None and cleanup_ok and len(cases) == 10,
        "failure_kind": failure,
        "cloud_failover_iam_paging_qualification": "pending",
        "production_authorization": False,
    }
    (directory / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--image", required=True)
    args = parser.parse_args()
    try:
        report = exercise(args.directory, args.image)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        parser.exit(2, "invalid/unavailable isolated failure-drill context\n")
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
