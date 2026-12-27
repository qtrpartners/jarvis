# Platform metric export

P6.2 adds structured metric events to the job/consumer paths, a read-only Airflow
observer, host/container health observations, GCP log-based descriptors and a
native capacity/quota query inventory. This is implemented and qualified locally;
the updated image, host AMI and Terraform configuration have not been deployed.
The [P6.3 dashboards and alert policies](dashboards-alerts.md) are implemented locally.
Critical paging selection and live delivery tests are deferred at the user's request.

The versioned source is
[`platform-metrics.v1.json`](../jobs/common/platform-metrics.v1.json). The installed
stdlib emitter writes one JSON object per observation to stdout. Cloud Run Jobs
capture that stream natively. On GCP VMs, the baked Ops Agent reads Docker JSON
logs, unwraps the application JSON, keeps `platform.metric` events, and forwards
them to Cloud Logging. A host timer writes the same event format to a private,
rotated local log. No market rows, SQL strings, credentials or notebook contents
are exported through this path.

## Metric contract

Every event includes schema version, a UTC `timestamp`, metric name, numeric value,
environment, cloud and a bounded `dimensions` object. Values must be finite and
nonnegative; binary health/availability observations are bounded to zero/one. Counter events always carry one occurrence; cumulative checkpoints,
counts and observed ages use sampled measurements. The emitter rejects undeclared
metrics/dimensions and reports only a generic `metric_export_errors` occurrence.
A failed telemetry write cannot fail a business transaction or job.

Dimensions come from the checked-in catalog: known jobs, states, resource classes,
DAG families, consumer streams, roles and service names. Unregistered job/DAG/service
names use `other`; resource classes use `unknown`. Run IDs, source paths, dates,
symbols, users, project names, SQL, image digests and exception text are not metric
labels. Original operational logs and governed database receipts retain the exact
identities needed for incident investigation. Review a catalog change for both
cardinality and cost before deployment.

| Signals | Exported observations | Producer |
| --- | --- | --- |
| Job state/duration | `job_attempts`, `job_duration_seconds` | Harness start and exactly one in-process terminal outcome, including rejection/failure |
| Admission/limits | `resource_attempts` | Admission, supervisor completion, timeout/cancellation and policy rejection |
| Object publication | `publication_events`, `publication_bytes` | Validated whole-output publication; cached verification is a distinct state; marker-write failures are reported |
| Database consumer | Connection state, committed checkpoint, frontier, backlog, frontier age, event age, poll duration and detected gaps | Real source poll and atomic state-commit path |
| Publication lag | `feed_lag_available`, `feed_publication_lag_seconds`, `feed_pending_age_seconds` | Explicit source availability timestamps; missing/unsafe clocks remain unobservable |
| Airflow scheduler/queue | Heartbeat age, queued task count and oldest queue age | Fixed read-only aggregate SQL against Airflow metadata |
| Control availability | `control_probe_seconds`, `control_up` | Metadata/scheduler observation plus private API health |
| Collector coverage | `collector_up` by component | Successful or failed actual observation; absence is unknown |
| Host/container health | `host_role_up`, `container_running`, `container_health_available`, `container_up` | Immutable-host timer and existing Compose supervisor |
| Native infrastructure | Cloud SQL CPU/memory/disk utilization and PostgreSQL connections; VM CPU/memory per role; Cloud Run allocation usage, limits and exceeded signals | Cloud Monitoring native/agent series, scoped in Terraform output |

The harness emits publication success after input/output checks and marker writes.
A retry that verifies a previous result emits `cached`, not a new publication.
Failed validation or an exception cannot emit a successful terminal job outcome.
Supervisor observations cover workers that time out before the harness finishes;
a SIGKILL/OOM that prevents final instrumentation still requires native provider
execution state and container-health evidence. Missing terminal metrics cannot be
interpreted as success.

These are **attempt/observation counters**, not deduplicated scheduled obligations
or incident episodes. A restarted consumer can rediscover a gap. Retries create
new attempts. Log delivery can duplicate records or arrive late. Use original
receipts and declared timetable slots when constructing the P6.1 numerator and
denominator; summing metric counters alone does not establish an SLO. Checkpoint
integers remain exact in JSON/database state, but histogram numeric representations
can lose precision for very large sequences and cannot authorize recovery.

## Database availability and lag

Existing source mappings remain compatible when the optional
`availability_time_column` is absent; the earlier checkpoint fingerprint is
preserved. In that case, publication and pending ages are omitted and
`feed_lag_available=0`. The existing event-age/frontier-age counters are useful
diagnostics but cannot substitute for publication-to-checkpoint latency.

To enable this measurement, add a source-owned, non-null timestamp column to the
approved database change-log mapping and name it in `RP_INCREMENTAL_CONFIG`:

```json
{"availability_time_column": "available_at"}
```

This is a field of the existing complete profile, not a standalone profile. The
source owner must define it as the UTC time that the immutable sequence became
available through the approved connection. It must be stable and ordered by log
sequence; do not alias trade/event time unless the source contract establishes
that they are the same instant. Approving the additional column changes mapping/
consumer identity and requires the existing reviewed checkpoint migration/replay
procedure. Do not edit a durable fingerprint to suppress that gate.

For each batch, publication lag is the maximum source-availability-to-durable-commit
duration; pending age measures the next unapplied sequence. The additional pending
read happens **before** applying the batch, so a missing sealed sequence cannot
produce a new committed checkpoint followed by a failed observation. A caught-up
idle consumer with valid source clocks reports zero lag. Missing timestamps or
future source/clock observations never turn into a healthy zero. Out-of-contract
timestamps still require source-owner correction; metrics do not repair them.

`RP_METRICS_CONSUMER=primary` is the default approved stream. The empty sealed
infrastructure fixture is explicitly `infrastructure_fixture` and cannot qualify
market-consumer SLOs. Multiple real consumers require distinct reviewed catalog
streams, configuration and matching P6.1 scope. Never use aggregated `other` as
proof that each individual stream is healthy. Inputs remain on database plugins;
the observer does not query a market vendor or a market file.

## Airflow and host collection

The control Compose project adds a bounded `metrics` service from the same image
and identity as the control plane. It observes once per minute and uses its
existing secret-reference backend for metadata connectivity. Aggregate SQL is
fixed, excludes task/run identifiers and groups unregistered DAGs into `other`.
PostgreSQL transactions are explicitly read-only with statement/lock timeouts;
the dedicated connection has a three-second connection bound. No new metadata
table or market-data grant is required.

`control_up=1` requires a current running scheduler heartbeat, valid queue metadata,
and a successful private `/api/v2/monitor/health` response with healthy metadata and
scheduler status, all within five seconds of the probe. The heartbeat bound is
60 seconds. A successful HTTP status alone is insufficient. Missing scheduler
rows, missing enqueue times, future/naive timestamps or SQL failure emit collector
failure and omit queue/age samples rather than inventing an empty queue.
The queue age starts at task enqueue time; it is not a substitute for total
scheduled release-to-publication time.

The GCP host image bakes a stdlib-only observer, a systemd service/timer, the exact
same catalog/emitter, Ops Agent parsing configuration and log rotation. It reads
only configured role layouts, invokes the existing health command with a timeout,
and exports bounded health fields. It does not export Docker commands, environment
files, container IDs, host paths or raw health responses. Notebook containers
receive no Docker socket. Roles without a deployment layout produce no invented
observations. A stopped on-demand notebook is observable but does not become a
control-plane outage.

`container_running=1` is only process liveness. If no health check exists,
`container_health_available=0` and `container_up` is absent. The existing supervisor
may accept such a running service; the metric contract does not call its
application health verified. Host loss or a stopped timer/agent produces missing
observations, never a synthetic healthy value.

Host observations use a root-owned mode-0700 log directory and mode-0600 files,
with daily/10 MiB rotation and seven retained local rotations. The Ops Agent tails
the active log using its persistent offsets. VM system metrics retain the existing
default Ops Agent pipeline. Review Cloud Logging retention/access and metric
cardinality/cost independently; local rotation is not central evidence retention.

## GCP descriptors and native sources

`terraform/gcp/metrics.tf` provisions one descriptor per catalog metric. The filter
requires the correct environment, version, name, nonnegative value and known
dimension values, on GCE or Cloud Run Job resources. Counters are DELTA/INT64;
duration and gauge observations are DELTA/DISTRIBUTION with explicit buckets.
**Log-based metrics do not support instantaneous gauges.** Use histogram count,
mean and bucket distributions as sampled evidence; there is no promised latest
gauge or exact per-minute state reconstruction. Keep zero/one health samples and
coverage together when building P6.3 views.

This matches [Cloud Logging distribution semantics](https://docs.cloud.google.com/logging/docs/logs-based-metrics/distribution-metrics).
Parsing and collection follow the
[Ops Agent configuration contract](https://docs.cloud.google.com/monitoring/agent/ops-agent/configuration).
The deployer gains Logging Config Writer to manage these descriptors; runtime
workloads retain their existing telemetry writer permissions and receive no new
market-data permissions. Provisioning descriptors is not evidence of log ingestion.

Each live GCP root exposes `platform_metrics`, containing descriptor names and
resource-scoped native filters. Cloud SQL capacity metrics target the metadata
instance; they do not describe the upstream market database. VM CPU/memory filters
identify each managed role separately. Native
[Cloud SQL metrics](https://docs.cloud.google.com/monitoring/api/metrics_gcp_c)
and [quota metrics](https://docs.cloud.google.com/monitoring/api/metrics_gcp_p_z)
have their own collection/visibility delays.

Cloud Run allocation usage, limits and exceeded signals are scoped to
`run.googleapis.com` and the environment region. Keep `quota_metric`, `limit_name`
and location aligned when comparing usage/limit. Limit samples can be daily, so
the inventory permits a two-day lookback for them, rather than inventing a fresh
limit. Not every quota is exported by every service/region. Missing quota usage or
limits must stay unavailable, and the operator must reconcile the actual
[Cloud Run regional quota inventory](https://docs.cloud.google.com/run/quotas)
before qualification. Jarvis's own resource-admission budget is a different limit.

## Delivery verification and rollout

After reviewed image/host replacement and Terraform application, export only the
dedicated non-secret output and verify selected expected active series:

```sh
terraform -chdir=terraform/live/gcp/stage output -json platform_metrics > /tmp/platform-metrics.json
python -m scripts.verify_platform_metrics --contract /tmp/platform-metrics.json \
  --require collector_up --require control_up --require scheduler_heartbeat_age_seconds \
  --require sql_cpu --require sql_memory --require sql_disk --require sql_connections \
  --require vm_cpu_control --require vm_memory_control \
  --require run_quota_usage --require run_quota_limit
```

The read-only verifier uses the GCP Monitoring SDK with an operator's attached or
short-lived Monitoring Viewer identity. No new telemetry-reader grant is added to
application jobs. It bounds query windows, page size, inspected series and request
timeout, and prints only metric names, sample/series counts and timestamps. An API
success with no points, stale/future observations, truncation or query failure is
not successful delivery. Explicit required names must exist in the inventory;
unavailable required series return exit 2. Zero-occurrence counters need not exist
until exercised; do not require gap/failure counters before a controlled drill.

The agent explicitly parses the event timestamp (UTC RFC 3339 with fractional
seconds), so a delayed VM log is not assigned a new observation time. Keep ingestion
lag and missing coverage visible; old buffered samples cannot prove current health.

The result is **delivery verification**, not service health or production SLO
compliance. A delivered `control_up=0` observation proves telemetry works while
the service is unhealthy. Native per-VM validation is separate for each role;
qualify feed and an intentionally started notebook as appropriate. Keep absent
on-demand services distinct from lost observations for required active services.

Before production qualification, demonstrate healthy and failing job outcomes,
marker-write failure, idle/lagged/disconnected/gapped consumer states, SQL/API
failure, a stopped container/host collector, and expected native capacity/quota
samples. Confirm the updated host image starts the Ops Agent with the baked
configuration; a syntax-valid Packer template alone does not prove a booted agent.
Retain the environment, release/host image, policy/catalog revision, observation
window, safe query identity, coverage and limitations in approved operational
evidence. Existing infrastructure-only acceptance does not qualify the new
market-data measurements.

AWS/Azure emit the same bounded application events to stdout, but GCP is the
implemented managed metric/host transport. Native AWS/Azure metric sinks, host
agents and capacity/quota mappings remain provider-parity work. This does not
change their production-readiness labels or claim cross-cloud ingestion.

Local validation includes real SQLite/PostgreSQL consumer tests, job success/cache/
failure and publication ordering, privacy/cardinality rejection, real metadata
aggregates and unknown handling, typed Monitoring requests and missing-series
checks, GCP mock descriptors/inventory, Packer validation, and a full Docker smoke
with the real Airflow metadata/API observer. Live cloud ingestion, updated host
boot, delivery verification and the Phase 6 30-day review remain deployment gates.

Final local checks: **520 tests passed, 3 skipped** with disposable PostgreSQL;
**21 GCP identity/metric mock runs passed**. Repository lint, scoped/CI type checks,
Packer validation, ownership/shell checks and exact wheel resource checks passed.
The real Airflow/consumer Docker smoke passed. These results do not establish live
cloud ingestion, notification delivery or production SLO compliance.

## Research observations (REX-004)

The [research observability CLI](research-governance.md) combines scoped native
receipts and typed operations observations. Managed sessions emit bounded CPU/peak
memory and per-measure availability signals; exact identities remain in protected
operational records. Missing GPU/cgroup readings are unavailable, never zero
utilization. Observed consumption, retained admission charges and allocation-priced
estimates have separate meanings; no metric counter is a billing or refund authority.
