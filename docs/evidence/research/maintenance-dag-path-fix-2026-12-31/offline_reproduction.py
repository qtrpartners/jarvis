import json
import os
import secrets
import signal
import subprocess
import tempfile
import time
from importlib.metadata import version
from pathlib import Path

import httpx

assert version("apache-airflow-core") == "3.3.2"
root = Path(tempfile.mkdtemp(prefix="maintenance-airflow-cli-"))
source = root / "checkout"
(source / "dags").mkdir(parents=True)
dag = source / "dags/staging_integration.py"
dag.write_text(
    "from datetime import datetime\n"
    "from airflow.sdk import DAG\n"
    "from airflow.providers.standard.operators.empty import EmptyOperator\n"
    'with DAG("maintenance_path_probe", start_date=datetime(2026,1,1),\n'
    "         schedule=None, catchup=False):\n"
    '    EmptyOperator(task_id="metadata_only")\n'
)
env = os.environ.copy()
env.update(
    AIRFLOW_HOME=str(root / "airflow"),
    AIRFLOW__DATABASE__SQL_ALCHEMY_CONN="sqlite:///" + str(root / "metadata.db"),
    AIRFLOW__CORE__DAGS_FOLDER=str(source / "dags"),
    AIRFLOW__CORE__LOAD_EXAMPLES="False",
    AIRFLOW__LOGGING__REMOTE_LOGGING="False",
    AIRFLOW__CORE__EXECUTOR="LocalExecutor",
    AIRFLOW__CORE__PARALLELISM="1",
    AIRFLOW__CORE__EXECUTION_API_SERVER_URL="http://127.0.0.1:8793/execution/",
    AIRFLOW__API_AUTH__JWT_SECRET=secrets.token_urlsafe(64),
)


def call(args, timeout=45):
    return subprocess.run(
        ["airflow", *args], cwd=source, env=env, capture_output=True, text=True, timeout=timeout
    )


p = call(["db", "migrate"])
assert p.returncode == 0, p.stderr[-1200:]
help = call(["dags", "test", "--help"])
assert "--mark-success-pattern" in help.stdout, help.stderr[-500:]
api_log = (root / "execution-api.log").open("wb")
api = subprocess.Popen(
    [
        "airflow",
        "api-server",
        "--apps",
        "execution",
        "--host",
        "127.0.0.1",
        "--port",
        "8793",
        "--workers",
        "1",
    ],
    cwd=source,
    env=env,
    stdout=api_log,
    stderr=subprocess.STDOUT,
    start_new_session=True,
)
for _ in range(100):
    try:
        if (
            httpx.get(
                "http://127.0.0.1:8793/execution/health", timeout=1, trust_env=False
            ).status_code
            == 200
        ):
            break
    except httpx.HTTPError:
        pass
    assert api.poll() is None, "local execution API exited"
    time.sleep(0.2)
else:
    raise RuntimeError("local execution API did not become ready")
results = []
for label, path in [("before", "dags/staging_integration.py"), ("after", str(dag.resolve()))]:
    p = call(
        [
            "dags",
            "test",
            "--use-executor",
            "maintenance_path_probe",
            "2026-12-31T00:00:00+00:00",
            "--dagfile-path",
            path,
        ]
    )
    text = p.stdout + p.stderr
    item = {
        "case": label,
        "exit": p.returncode,
        "relative_bundle_error": "is not in the subpath of" in text,
        "seconds_not_measured": True,
    }
    if label == "after" and p.returncode:
        print(text[-5000:], flush=True)
    results.append(item)
os.killpg(api.pid, signal.SIGTERM)
try:
    api.wait(timeout=10)
except subprocess.TimeoutExpired:
    os.killpg(api.pid, signal.SIGKILL)
    api.wait(timeout=5)
api_log.close()
assert results[0]["exit"] != 0 and results[0]["relative_bundle_error"], results
assert results[1]["exit"] == 0 and not results[1]["relative_bundle_error"], results
print(
    json.dumps(
        {
            "airflow": version("apache-airflow-core"),
            "source": (
                "minimal EmptyOperator DAG; actual LocalExecutor and authenticated "
                "loopback execution API; no cloud operators"
            ),
            "network": "container none",
            "cloud_actions": False,
            "cases": results,
        }
    ),
    flush=True,
)
