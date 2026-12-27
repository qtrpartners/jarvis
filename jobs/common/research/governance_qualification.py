"""Explicit owned synthetic REX-004 staging fixture; never a production workload."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import UTC, date, datetime, timedelta

from jobs.common.analysis import AnalysisDenied, AnalysisPolicy, client
from jobs.common.data_access import Query
from jobs.common.data_access.adapters import PostgreSQLAdapter
from jobs.common.data_access.contracts import ContractError
from jobs.common.profiles import read, verify
from jobs.common.research.exports import export
from jobs.common.research.governance import Controls
from jobs.common.research.meter import cgroup_sample
from jobs.common.research.observability import (
    Dependency,
    RateCard,
    StorageTarget,
    append_observation,
    report,
    storage_health,
    usage,
)
from jobs.common.resources import Admission, AdmissionConfig, cost_labels


def guard() -> dict[str, str]:
    env = dict(os.environ)
    if (
        env.get("RP_REX004_QUALIFICATION") != "owned_synthetic_only"
        or env.get("RP_ENV") != "stage"
        or env.get("RP_PROJECT_ID") != "qtr-jarvis-stage"
        or env.get("RP_COST_PROJECT") != "rex004"
        or sys.platform != "linux"
        or os.geteuid() == 0
    ):
        raise RuntimeError("REX-004 fixture requires explicit owned GCP staging context")
    verify(read())
    return env


def actor() -> dict:
    env = guard()
    policy = AnalysisPolicy.from_env(env)
    if policy.governance is None:
        raise RuntimeError("fixture requires the individual authority")
    if policy.project != "rex004" or any(
        not (source.database or "").startswith("rex004_")
        for source in (*policy.data.sources.values(), policy.audit, policy.governance.authority)
    ):
        raise RuntimeError("fixture can only access owned synthetic market/audit databases")
    role = env["RP_REX004_ACTOR"]
    if role not in {"alice", "bob"} or policy.principal != "researcher_" + role:
        raise RuntimeError("fixture individual identity mismatch")
    before, started = cgroup_sample(), time.monotonic()
    cases = {}
    approved = client(env)
    table, evidence = approved.read_partition(
        "prices", date(2026, 12, 20), max_rows=10, timeout_seconds=30
    )
    assert table.num_rows == 2 and evidence["contract_validation"]["verified"]
    cases["approved_snapshot"] = True
    other = policy.model_copy(
        update={"principal": "researcher_bob" if role == "alice" else "researcher_alice"}
    )
    try:
        with (
            Controls(other, env) as controls,
            controls.access(Query(dataset="prices", max_rows=10)),
        ):
            raise AssertionError("spoofed actor authorized")
    except AnalysisDenied:
        cases["spoofed_actor_denied"] = True
    try:
        with (
            Controls(policy.model_copy(update={"environment": "prod"}), env) as controls,
            controls.access(Query(dataset="prices", max_rows=10)),
        ):
            raise AssertionError("wrong environment authorized")
    except AnalysisDenied:
        cases["wrong_environment_denied"] = True
    source = policy.data.sources["market"]
    connection = PostgreSQLAdapter().connect(source, env)
    try:
        connection.read_only = False
        try:
            connection.execute("DELETE FROM prices WHERE FALSE")
        except Exception as error:
            assert getattr(error, "sqlstate", None) == "42501"
            cases["native_write_denied"] = True
        else:
            raise AssertionError("native reader has write privileges")
        finally:
            connection.rollback()
        if role == "alice":
            try:
                connection.execute("SELECT 1 FROM restricted_prices LIMIT 1")
            except Exception as error:
                assert getattr(error, "sqlstate", None) == "42501"
                cases["native_restricted_view_denied"] = True
            else:
                raise AssertionError("native restricted source readable")
            finally:
                connection.rollback()
    finally:
        connection.close()
    if role == "bob":
        assert approved.read(Query(dataset="restricted_prices", max_rows=10))[0].num_rows == 2
        cases["restricted_identity_read"] = True
        try:
            approved.read(Query(dataset="unknown_prices", max_rows=10))
        except AnalysisDenied:
            cases["unknown_classification_denied"] = True
        else:
            raise AssertionError("unknown classification authorized")
    else:
        try:
            approved.read_partition(
                "bad_prices", date(2026, 12, 20), max_rows=10, timeout_seconds=30
            )
        except ContractError:
            cases["quality_failure_denied"] = True
        else:
            raise AssertionError("corrupt publication accepted")
    destination = env["RP_REX004_EXPORT_URI"]
    query = Query(dataset="prices", max_rows=100, approval_id="rex004_approved_export")
    if role == "alice":
        try:
            export(query.model_copy(update={"approval_id": None}), destination, "stage", env)
        except AnalysisDenied:
            cases["bulk_export_without_approval_denied"] = True
        else:
            raise AssertionError("unapproved bulk export accepted")
        exported = export(query, destination, "stage", env)
        assert exported["rows"] == 2
        cases["approved_gcs_export"] = True
        try:
            export(query, destination.replace(".parquet", "_changed.parquet"), "stage", env)
        except AnalysisDenied:
            cases["changed_destination_denied"] = True
        else:
            raise AssertionError("approval was not bound to destination")
    from google.api_core.exceptions import Forbidden, PermissionDenied
    from google.cloud import secretmanager, storage

    try:
        secretmanager.SecretManagerServiceClient().access_secret_version(
            name=env["RP_REX004_OTHER_SECRET_VERSION"], timeout=15
        )
    except (Forbidden, PermissionDenied):
        cases["other_secret_denied_by_iam"] = True
    else:
        raise AssertionError("individual service identity can retrieve another credential")
    foreign = env["RP_REX004_FOREIGN_EXPORT_URI"].removeprefix("gs://").split("/", 1)
    try:
        storage.Client().bucket(foreign[0]).blob(foreign[1]).upload_from_string(
            b"owned qualification denial probe", if_generation_match=0, timeout=15
        )
    except (Forbidden, PermissionDenied):
        cases["foreign_export_prefix_denied_by_iam"] = True
    else:
        raise AssertionError("individual service identity can export into another prefix")
    today = datetime.now(UTC).date()
    view = report(policy, env, today - timedelta(days=10), today + timedelta(days=1))
    assert view["principal"] == policy.principal
    assert view["datasets"]["prices"]["freshness"]["state"] == "stale"
    assert view["storage"]["shared_workspace"]["observation"]["state"] == "unavailable"
    assert view["upstream"]["approved_database"]["observation"]["state"] == "incident"
    expected_attempts = int(env["RP_REX004_EXPECTED_ATTEMPTS"])
    assert expected_attempts > 0
    assert (
        view["admission"]["state"] == "known"
        and view["admission"]["attempts"] == expected_attempts
    )
    if role == "alice":
        assert view["quality"]["datasets"]["bad_prices"]["quality_failures"] >= 1
    cases["scoped_observability"] = True
    measured = usage(before, time.monotonic() - started, "small", env)
    append_observation(
        policy.governance.authority, env, "usage", env["RP_REX004_ATTEMPT_KEY"], measured
    )
    result = {
        "schema_version": 1,
        "scope": "rex004_owned_synthetic_actor",
        "actor": role,
        "cases": cases,
        "usage": measured.model_dump(mode="json"),
        "view": view,
        "source_revision": env["RP_REX004_SOURCE_REVISION"],
    }
    if role == "alice":
        held = PostgreSQLAdapter().connect(source, env)
        held.execute("SELECT 1 FROM prices LIMIT 1")
        print(
            json.dumps({"scope": "rex004_ready_for_native_revocation", "actor": role}), flush=True
        )
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            try:
                held.execute("SELECT 1")
            except Exception:
                cases["existing_source_session_terminated"] = True
                break
            time.sleep(2)
        held.close()
        assert cases.get("existing_source_session_terminated")
        try:
            client(env).read(Query(dataset="prices", max_rows=10))
        except AnalysisDenied:
            cases["revoked_identity_denied"] = True
        else:
            raise AssertionError("revoked identity still completes a read")
    return result


def controller() -> dict:
    env = guard()
    from google.cloud import run_v2

    from jobs.common.data_access.models import Source

    ops = Source.model_validate_json(env["RP_RESEARCH_OBSERVATION_WRITER_CONFIG"])
    rate = RateCard.model_validate_json(env["RP_REX004_RATE_CARD"])
    append_observation(ops, env, "pricing", "gcp_usc1", rate, ttl_seconds=86400)
    append_observation(
        ops,
        env,
        "dependency",
        "approved_database",
        Dependency(state="incident", code="degraded", reference="synthetic_incident"),
    )
    append_observation(
        ops,
        env,
        "storage",
        "shared_workspace",
        storage_health(StorageTarget(name="shared_workspace", path="/missing-owned-shared-mount")),
    )
    ledger = Admission(AdmissionConfig.from_env(env), env)
    own = None
    records = []
    try:
        own = ledger.acquire("small", cost_labels("small", env))
        for who, job in json.loads(env["RP_REX004_CHILD_JOBS"]).items():
            if who not in {"alice", "bob"} or not job.startswith(
                "projects/qtr-jarvis-stage/locations/us-central1/jobs/rex004-"
            ):
                raise RuntimeError("qualification cannot invoke an unrelated job")
            labels = cost_labels("small", env | {"RP_COST_OWNER": "researcher_" + who})
            attempt = ledger.acquire("small", labels)
            state = None
            print(
                json.dumps(
                    {"scope": "rex004_child_admitted", "actor": who, "attempt": attempt, "job": job}
                ),
                flush=True,
            )
            try:
                operation = run_v2.JobsClient().run_job(name=job, timeout=30, retry=None)
                execution_name = operation.metadata.name
                if not execution_name.startswith(job + "/executions/"):
                    raise RuntimeError("native submission lacks an owned execution reference")
                # LRO polling needs location-wide run.operations.get. Keep the
                # controller's read authority on its two job resources instead.
                executions = run_v2.ExecutionsClient()
                deadline = time.monotonic() + 600
                while True:
                    execution = executions.get_execution(
                        name=execution_name, timeout=30, retry=None
                    )
                    if execution.completion_time:
                        break
                    if time.monotonic() >= deadline:
                        raise TimeoutError("owned child execution is unresolved")
                    time.sleep(2)
                state = (
                    "complete"
                    if execution.succeeded_count == 1 and not execution.failed_count
                    else "failed"
                )
                assert state == "complete"
                records.append({"actor": who, "attempt": attempt, "execution": execution.name})
            finally:
                # An ambiguous API/timeout never releases an unresolved worker's lease.
                if state is not None:
                    ledger.finish(attempt, state)
        completed = subprocess.run(
            [sys.executable, "-m", "jobs.common.research.meter", "--seconds", "70", "--busy"],
            check=True,
            capture_output=True,
            text=True,
            timeout=90,
        )
        meter = json.loads(completed.stdout)
        assert meter["cpu_seconds"] is not None and meter["cpu_seconds"] > 0
        ledger.finish(own, "complete")
        return {
            "schema_version": 1,
            "scope": "rex004_owned_synthetic_controller",
            "attempt": own,
            "children": records,
            "meter": meter,
            "source_revision": env["RP_REX004_SOURCE_REVISION"],
        }
    except Exception:
        if own is not None:
            ledger.finish(own, "failed")
        raise
    finally:
        ledger.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["actor", "controller"])
    args = parser.parse_args()
    result = actor() if args.mode == "actor" else controller()
    print(json.dumps(result, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
