"""Native isolated maintained-Airflow-to-harness synthetic qualification."""

import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

BASE = Path("/qualification")


def run_research():
    from airflow.sdk import get_current_context

    from dags.lineage_context import inject_parent

    context = get_current_context()
    holder = SimpleNamespace(overrides={"container_overrides": [{}]})
    inject_parent({"task": holder, "ti": context["ti"], "logical_date": context["logical_date"]})
    env = json.loads((BASE / "worker-env.json").read_text())
    parent = holder.overrides["container_overrides"][0]["env"][0]["value"]
    env["RP_LINEAGE_PARENT"] = parent
    request = json.loads(env["RP_RESEARCH_REQUEST"])
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "jobs.common.resources",
            "exec",
            "research",
            "--date",
            request["run_date"],
            "--run-id",
            request["run_id"],
        ],
        env=os.environ | env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    (BASE / "research-job.log").write_text(result.stdout + "\n" + result.stderr)
    assert result.returncode == 0, "Owned synthetic research job failed; inspect its private log"
    prefix = Path(env["RP_LOCAL_ROOT"]) / "artifacts/research" / request["run_id"]
    marker = json.loads((prefix / "_SUCCESS").read_text())
    assert marker["lineage"]["state"] == "journalled"
    event = marker["lineage"]["event"]
    assert len(event["inputs"]) == 2 and event["outputs"]
    assert event["run"]["facets"]["parent"]["run"]["runId"] == json.loads(parent)["run"]["runId"]
    from jobs.common.config import get_settings
    from jobs.common.research.catalog import resolve

    os.environ.update(env)
    get_settings.cache_clear()
    catalog = resolve(str(prefix / "run-manifest.json"))
    assert len(catalog["inputs"]) == 2
    report = {
        "run_id": request["run_id"],
        "manifest_uri": str(prefix / "run-manifest.json"),
        "publication_uri": str(prefix / "_SUCCESS"),
        "event": event,
        "parent": json.loads(parent),
        "catalog": catalog,
        "metrics": json.loads((prefix / "run-manifest.json").read_text())["metrics"],
    }
    (BASE / "harness-receipt.json").write_text(json.dumps(report, indent=2) + "\n")


if sys.argv[1:] == ["setup"]:
    from ctl.research.scaffold import initialize
    from jobs.common.research.api import prepare
    from jobs.common.research.fixture import seed
    from jobs.common.research.project import source_contract

    project = BASE / "project"
    initialize(project, "lineage_fixture", "joshua_myers")
    env = seed(BASE / "fixture", "lineage_fixture", "joshua_myers")
    policy = json.loads(env["RP_ANALYSIS_CONFIG"])
    policy["environment"] = "stage"
    env["RP_ENV"] = "stage"
    env["RP_ANALYSIS_CONFIG"] = json.dumps(policy)
    os.environ.update(env)
    request = prepare(
        project, date(2026, 12, 20), image_digest=os.environ["QUALIFICATION_IMAGE_DIGEST"], seed=17
    )
    contract = source_contract(project)
    (BASE / "build.json").write_text(contract.model_dump_json())
    env.update(
        {
            "RP_RESEARCH_REQUEST": request.model_dump_json(),
            "RP_IMAGE_DIGEST": request.image_digest,
            "RP_RESOURCE_CLASS": "medium",
            "RP_RESEARCH_PROJECT_ROOT": str(project),
            "RP_RESEARCH_BUILD_FILE": str(BASE / "build.json"),
            "RP_RESEARCH_PLATFORM_LOCK": str(project / "environment/uv.lock"),
            "RP_ANALYSIS_MODE": "governed",
        }
    )
    (BASE / "worker-env.json").write_text(json.dumps(env))
    print(json.dumps({"fixture": "synthetic approved SQLite sources", "prepared": True}))
else:
    import pendulum
    from airflow.providers.standard.operators.python import PythonOperator
    from airflow.sdk import DAG

    with DAG(
        "jpr022_qualification_" + os.environ["QUALIFICATION_ID"],
        start_date=pendulum.datetime(2026, 12, 20, tz="UTC"),
        schedule=None,
        catchup=False,
    ) as dag:
        PythonOperator(task_id="research", python_callable=run_research)
    if __name__ == "__main__":
        result = dag.test(logical_date=pendulum.datetime(2026, 12, 20, tz="UTC"))
        assert str(result.state) == "success", result.state
        print(json.dumps({"airflow_dag_state": str(result.state)}))
