#!/usr/bin/env bash
# Smoke every runtime role, including the explicit database migrator, from one
# provider-specific Jarvis image.

set -euo pipefail

if [[ $# -lt 2 || $# -gt 3 ]]; then
  echo "usage: $0 <image> <gcp|aws|azure> [--failure-drills]" >&2
  exit 2
fi

image=$1
cloud=$2
if [[ $# -eq 3 && $3 != --failure-drills ]]; then
  echo "unsupported smoke mode" >&2
  exit 2
fi
failure_drills=${3:-}

case "$cloud" in
  gcp)
    storage_uri=gs://jarvis-smoke
    ;;
  aws)
    storage_uri=s3://jarvis-smoke
    ;;
  azure)
    storage_uri=abfs://research@jarvissmoke.dfs.core.windows.net
    ;;
  *)
    echo "unsupported cloud: $cloud" >&2
    exit 2
    ;;
esac

run_suffix=${JARVIS_SMOKE_SUFFIX:-${cloud}-$$}
if [[ ! $run_suffix =~ ^[a-z0-9-]{1,40}$ ]]; then
  echo "invalid isolated smoke suffix" >&2
  exit 2
fi
network="jarvis-smoke-${run_suffix}"
database="jarvis-smoke-db-${run_suffix}"
scheduler="jarvis-smoke-scheduler-${run_suffix}"
api="jarvis-smoke-api-${run_suffix}"
notebook="jarvis-smoke-notebook-${run_suffix}"
marimo="jarvis-smoke-marimo-${run_suffix}"
feed="jarvis-smoke-feed-${run_suffix}"

docker image inspect "$image" >/dev/null
# Exercise the installed patched wheel, including normal Brotli decoding, in
# every provider/profile image rather than trusting the source lock alone.
docker run --rm --read-only --network none --cap-drop ALL \
  --security-opt no-new-privileges --interactive --entrypoint python "$image" - \
  < "$(dirname "${BASH_SOURCE[0]}")/check-pyarrow-runtime.py" \
  | tee "${JARVIS_ARROW_EVIDENCE_FILE:-/dev/null}"
# Check the actual installed kernel, independently of the source lock. Native
# authenticated kernel tests separately exercise readiness and execution.
docker run --rm --read-only --network none --cap-drop ALL \
  --security-opt no-new-privileges --interactive --entrypoint python "$image" - \
  < "$(dirname "${BASH_SOURCE[0]}")/check-kernel-runtime.py" \
  | tee "${JARVIS_KERNEL_EVIDENCE_FILE:-/dev/null}"
if [[ $cloud == aws ]]; then
  docker run --rm --entrypoint python "$image" -c '
import hashlib, json, ssl
from pathlib import Path
root = Path("/etc/jarvis/trust")
manifest = json.loads((root / "aws-rds-us-east-1.json").read_text())
bundle = root / manifest["filename"]
assert hashlib.sha256(bundle.read_bytes()).hexdigest() == manifest["sha256"]
context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
context.load_verify_locations(str(bundle))
assert context.cert_store_stats()["x509_ca"] >= 3
'
fi
fernet_key=$(docker run --rm --entrypoint python "$image" -c \
  'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')

cleanup() {
  docker rm -f -v "$feed" "$marimo" "$notebook" "$api" "$scheduler" "$database" >/dev/null 2>&1 || true
  docker network rm "$network" >/dev/null 2>&1 || true
}
trap cleanup EXIT

wait_for() {
  local label=$1
  shift
  for _ in $(seq 1 90); do
    if "$@" >/dev/null 2>&1; then
      return 0
    fi
    sleep 2
  done
  echo "timed out waiting for $label" >&2
  return 1
}

common_env=(
  --env RP_ENV=dev
  --env RP_CLOUD="$cloud"
  --env RP_STORAGE_URI="$storage_uri"
  --env RP_PROJECT_ID=jarvis-smoke
  --env RP_REGION=us-central1
  --env RP_RESOURCE_GROUP=jarvis-smoke
  --env RP_BATCH_JOB_NAME=research-job
  --env RP_BATCH_JOB_QUEUE=research-queue
  --env RP_IMAGE=jarvis-smoke
  --env RP_IMAGE_TAG=smoke
  --env RP_AZURE_ACI_SUBNET_ID=/subscriptions/smoke/subnets/jobs
  --env RP_AZURE_JOB_IDENTITY_ID=/subscriptions/smoke/identities/jobs
  --env AIRFLOW_DB_HOST="$database"
  --env AIRFLOW_DB_PORT=5432
  --env AIRFLOW_DB_USER=airflow
  --env AIRFLOW_DB_PASSWORD=airflow-smoke
  --env AIRFLOW_DB_NAME=airflow
  --env AIRFLOW__DATABASE__SQL_ALCHEMY_CONN=postgresql+psycopg2://airflow:airflow-smoke@${database}:5432/airflow
  --env AIRFLOW__CORE__FERNET_KEY="$fernet_key"
  --env AIRFLOW__CORE__EXECUTOR=LocalExecutor
  --env AIRFLOW__CORE__LOAD_EXAMPLES=False
  --env AIRFLOW__LOGGING__REMOTE_LOGGING=False
)

docker inspect --format '{{range .Config.Env}}{{println .}}{{end}}' "$image" \
  | grep -qx "RP_IMAGE_CLOUD=${cloud}"

docker network create "$network" >/dev/null
docker run -d --name "$database" --network "$network" \
  --env POSTGRES_USER=airflow \
  --env POSTGRES_PASSWORD=airflow-smoke \
  --env POSTGRES_DB=airflow \
  postgres:16@sha256:f1c3376c26f2609ab9f29f71f824103fe2fcd8ee0346485cb6122a4f93df6f94 >/dev/null
wait_for PostgreSQL docker exec "$database" pg_isready -U airflow -d airflow

docker run --rm --network "$network" \
  "${common_env[@]}" "$image" migration >/dev/null

docker run -d --name "$scheduler" --network "$network" \
  "${common_env[@]}" "$image" scheduler >/dev/null
if ! wait_for scheduler docker exec "$scheduler" sh -c \
  'airflow jobs check --job-type SchedulerJob --hostname "$(hostname)"'; then
  docker logs "$scheduler" >&2
  exit 1
fi

docker run -d --name "$api" --network "$network" \
  --network-alias api-server \
  "${common_env[@]}" "$image" api-server >/dev/null
if ! wait_for "Airflow API" docker exec "$api" \
  curl -fsS http://127.0.0.1:8080/api/v2/monitor/health; then
  docker logs "$api" >&2
  exit 1
fi

# Observe the real scheduler heartbeat and queue using read-only metadata SQL,
# plus the private API health endpoint. Metrics never require market-data access.
docker run --rm --network "$network" \
  "${common_env[@]}" "$image" python -m jobs.common.platform_probe --once >/dev/null

# Optional destructive drills target ONLY the disposable containers created above.
if [[ $failure_drills == --failure-drills ]]; then
  probe_control() {
    docker run --rm --network "$network" "${common_env[@]}" "$image" \
      python -m jobs.common.platform_probe --once >/dev/null
  }
  control_is_down() { ! probe_control; }
  drill_start=$SECONDS
  docker kill "$scheduler" >/dev/null
  wait_for "negative control probe after scheduler loss" control_is_down
  docker start "$scheduler" >/dev/null
  wait_for "scheduler recovery" probe_control
  echo "JARVIS_FAILURE_DRILL={\"scenario\":\"control_process_loss\",\"passed\":true,\"elapsed_seconds\":$((SECONDS-drill_start))}"

  drill_start=$SECONDS
  # Quiesce both metadata writers before taking the logical recovery point.
  docker stop "$scheduler" "$api" >/dev/null
  docker exec "$database" psql -U airflow -d airflow -v ON_ERROR_STOP=1 -c \
    "CREATE TABLE jarvis_drill_ack (id integer PRIMARY KEY); INSERT INTO jarvis_drill_ack VALUES (1)" >/dev/null
  docker exec "$database" pg_dump -U airflow -d airflow -Fc -f /tmp/jarvis-drill.dump
  docker stop "$database" >/dev/null
  outage_probe=$(docker run --rm --network "$network" "${common_env[@]}" "$image" \
    python -m jobs.common.platform_probe --once || true)
  if ! printf '%s\n' "$outage_probe" | grep -Eq '"metric":"collector_up","value":0,.*"component":"airflow"'; then
    echo "metadata outage did not produce explicit unknown/failed database evidence" >&2
    exit 1
  fi
  docker start "$database" >/dev/null
  wait_for "restarted PostgreSQL" docker exec "$database" pg_isready -U airflow -d airflow
  # Deliberately remove and restore only this synthetic smoke database.
  docker exec "$database" dropdb -U airflow airflow
  docker exec "$database" createdb -U airflow airflow
  docker exec "$database" pg_restore -U airflow -d airflow --exit-on-error /tmp/jarvis-drill.dump
  marker=$(docker exec "$database" psql -U airflow -d airflow -Atc "SELECT count(*) FROM jarvis_drill_ack WHERE id=1")
  [[ $marker == 1 ]]
  docker start "$scheduler" "$api" >/dev/null
  wait_for "restored metadata and functioning control" probe_control
  docker exec "$scheduler" airflow db check >/dev/null
  echo "JARVIS_FAILURE_DRILL={\"scenario\":\"metadata_logical_restore\",\"passed\":true,\"acknowledged_markers_recovered\":1,\"elapsed_seconds\":$((SECONDS-drill_start))}"
fi

docker run -d --name "$notebook" --network "$network" "$image" jupyter >/dev/null
if ! wait_for Jupyter docker exec "$notebook" \
  curl -fsS http://127.0.0.1:8888/api/status; then
  docker logs "$notebook" >&2
  exit 1
fi

# Verify the synthetic readiness parser against real private Jupyter status.
docker exec "$notebook" python -c '
from jobs.common.canaries import notebook_ready
assert notebook_ready(8888), "synthetic notebook status check failed"
'

# The disposable gate creates its own token inside private tmpfs. No provider
# credentials or secret-service permissions are needed for image qualification.
docker run -d --name "$marimo" --network "$network" \
  --read-only --cpus 2 --memory 4g --pids-limit 256 \
  --cap-drop ALL --security-opt no-new-privileges:true \
  --tmpfs /tmp:rw,nosuid,nodev,size=256m,mode=1777 \
  --tmpfs /run/marimo:rw,nosuid,nodev,size=64k,mode=0700,uid=50000,gid=50000 \
  --volume /data/notebooks \
  --env RP_MARIMO_TOKEN_FILE=/run/marimo/token \
  --env HOME=/tmp/marimo-home --entrypoint /bin/bash "$image" -ec \
  'python -c '\''from pathlib import Path; import secrets; p=Path("/run/marimo/token"); p.write_text(secrets.token_urlsafe(32)); p.chmod(0o600)'\''; exec /usr/bin/tini -- /usr/local/bin/entrypoint.sh marimo' >/dev/null
wait_for "authenticated Marimo" docker exec "$marimo" python -m ctl.marimo_runtime probe
[[ $(docker inspect --format '{{.Image}}' "$notebook") == \
   $(docker inspect --format '{{.Image}}' "$marimo") ]]

# Exercise the real polling role with an empty sealed SQLite source and state.
# Fixture files are copied into the image in the same way as the source package.
docker run -d --name "$feed" --network "$network" \
  --env RP_ENV=dev \
  --entrypoint python "$image" -c \
  'from jobs.common.data_access.fixture import smoke; smoke()' >/dev/null
if ! wait_for "database feed checkpoint" docker exec "$feed" python -c '
import sqlite3
with sqlite3.connect("file:/data/feed-state/state.sqlite?mode=ro", uri=True) as db:
    assert db.execute("SELECT sequence FROM feed_checkpoint WHERE consumer=?", ("infrastructure_fixture",)).fetchone() == (0,)
'; then
  docker logs "$feed" >&2
  exit 1
fi

docker run --rm "$image" job pull_ohlcv --help >/dev/null
profile=$(docker image inspect --format '{{index .Config.Labels "org.qtrpartners.runtime-profile"}}' "$image")
[[ -n "$profile" && "$profile" != '<no value>' ]] || profile=core
if [[ "$profile" == gpu ]]; then
  # Ordinary CPU promotion must reject a GPU image; native GPU has its own gate.
  if probe_output=$(docker run --rm --env RP_CLOUD="$cloud" --env RP_RUNTIME_PROFILE=gpu \
    --env RP_SCRATCH_URI=/tmp/jarvis-release-probe "$image" release-probe \
    --release-id "smoke-${cloud}" --expected-cloud "$cloud" 2>&1); then
    echo "GPU image incorrectly passed the ordinary CPU release probe" >&2
    exit 1
  fi
  printf '%s\n' "$probe_output" | grep -q 'managed-compute qualification'
else
  docker run --rm \
    --env RP_CLOUD="$cloud" --env RP_RUNTIME_PROFILE="$profile" \
    --env RP_SCRATCH_URI=/tmp/jarvis-release-probe \
    "$image" release-probe --release-id "smoke-${cloud}" \
    --expected-cloud "$cloud" | grep -q '^JARVIS_RELEASE_PROBE='
fi

echo "all Jarvis roles passed for ${cloud}"
