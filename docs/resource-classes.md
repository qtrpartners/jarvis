# Named batch resource classes

For incident triage, ownership, stop conditions and recovery acceptance, use the
[operational runbooks](operational-runbooks.md).

P5.5 is implemented locally. The shared versioned
[catalog](../jobs/common/resource-classes.v1.json) is packaged with the runtime and
read by Terraform, DAG dispatch, `ctl run` and the in-container supervisor.
Raw sizing overrides in DAGs have been replaced by reviewed class names.

| Class | vCPU | Memory | Work deadline | Concurrent attempts per environment | Default jobs |
|---|---:|---:|---:|---:|---|
| `small` | 1 | 2 GiB | 30 minutes | 4 | OHLCV database consumption, staging probe |
| `medium` | 2 | 8 GiB | 60 minutes | 2 | P&L |
| `large-memory` | 8 | 32 GiB | 120 minutes | 1 | Historical risk |

The opt-in [managed-compute contract](research-profiles.md) adds the bounded
`gpu-l4` class for pinned GCP GPU profiles and the managed admission schema.
Legacy admission rejects accelerator work. Unknown classes and unqualified
provider/profile combinations fail rather than falling back to CPU. Approving another class requires measured
workload demand, provider/region support, native sizing and timeout tests, quota
and cost review, and a new catalog revision. Current mappings are conservative
starting allocations, not conclusions from the small synthetic benchmark.
Large-memory preserves the prior risk DAG's requested 8 CPU/32 GiB envelope;
reducing it requires representative measurements.

## Enforcement and attribution

All supported `job <module>` container executions use a parent supervisor. Before
starting job code or resolving its source credentials, it atomically reserves a
slot in a shared admission database. There is one scope per environment; use a
dedicated database for each platform/environment. Manual runs and scheduled jobs
must use the same ledger. Database outages, missing schema, class exhaustion,
aggregate exhaustion and policy drift reject execution.

The catalog limits active governed work to **8 vCPU and 32 GiB per environment**,
as well as the per-class concurrency limits. Admissions reserve maximum envelopes
of **172,800 vCPU-seconds and 691,200 GiB-seconds per UTC admission day**. Every
attempt reserves `(deadline + 30 seconds) * requested resources`; failure,
cancellation and retries retain the full daily charge. Completion releases
concurrency. These conservative reservation units are not dollars or measured
usage. A reservation spanning midnight stays charged to its admission day.
No refund occurs when a job finishes early. Preserve the ledger through restores;
deleting it resets the quota and is not a valid exhaustion recovery procedure.

The supervisor starts the job in its own process group, enforces the work deadline
with a monotonic clock, and terminates the group on timeout or cancellation.
It allows up to 30 seconds for termination before SIGKILL. Timeout exits 124;
cancellation exits 143. Descendants are stopped before releasing admission.
Interrupted supervisors leave reservations until their deadline/grace expires.
The scheduler has a further 10-minute allowance for provider startup/polling;
Cloud Run and Batch also have native deadline-plus-grace timeouts. Airflow owns
retries; each retry is a new charged attempt. Direct production harness calls
without admission context are refused.

These are controls for trusted platform job code, not a sandbox against malicious
code that forges its environment or escapes its process group. Runtime identities
must not be able to administer the admission schema or launch arbitrary resources.
Bootstrap/migration credentials should be separate from the execution writer.

`RESOURCE_ATTEMPT` logs and success metadata include resource class, policy
revision, environment, cost project, cost owner and an attempt ID. The ledger
retains the labels and full envelope even for failed attempts. Set reviewed
`RP_COST_PROJECT` and `RP_COST_OWNER` values; defaults are `jarvis` and `research`
(the scheduled service owner). Values must be lowercase provider-safe label
components. Use a reviewed owner for human-initiated workloads, not a secret or
personal email. Do not insert arbitrary labels into database configuration.

## Provider behavior

- **GCP:** distinct definitions `research-job-small`, existing `research-job`
  (medium), and `research-job-large-memory` carry the catalog's native CPU/memory,
  timeouts, one task, no native retries, and class/environment/cost labels.
  Execute overrides cannot change CPU or memory, so dispatch selects the class
  definition. `ctl deploy` updates all three definitions to the same digest and
  rolls all three back on failure. Promotion verification checks all three.
  Billing labels belong to each definition (default service owner `research`);
  per-attempt owner/project attribution is retained in the ledger and logs.
- **AWS:** Batch/Fargate gets native resource requirements, attempt timeout and
  tags at submission. The compute environment maximum is reduced from 64 to
  8 vCPU. Batch may queue attempts; Airflow's polling deadline also bounds the
  task's wait. Manual submission returns the submitted job ID as before; inspect
  Batch status/logs for its outcome.
- **Azure:** ACI gets native CPU/memory, tags, identity, private subnet and a
  non-restarting container. The in-container supervisor supplies the job deadline;
  the Airflow operator has a longer timeout and removes failed containers.
  Manual ACI creation is asynchronous; inspect its exit status and remove the
  stopped group after retaining its receipt. Existing groups must be removed
  through the normal reviewed cleanup before retrying the same manual name.
  Large groups require regional capacity approval; verify available capacity and
  AMD64 image support against the [ACI limits](https://learn.microsoft.com/en-us/azure/container-instances/container-instances-quotas).
- **Local:** `ctl run` supplies Docker CPU/memory/swap limits, labels and a bind
  mount for the private SQLite ledger directory, using the invoking host UID/GID.
  A PostgreSQL ledger is also supported. Direct Python kernel calls remain a
  development interface and do not allocate a container.

Provider allocation/startup occurs before the in-container admission check.
Rejected containers can therefore incur startup charges; the ledger limits
admitted work, not every transient provider allocation. Cloud quotas, IAM,
existing billing alerts and infrastructure budgets remain necessary. These
controls are not a hard monetary spending cap and do not cover storage, network
or database charges. Region sizing, private connectivity, TLS and secret access
must be qualified on the target provider. The dispatch API constraints are
supported by the [Cloud Run execution override documentation](https://docs.cloud.google.com/run/docs/execute/jobs?hl=en)
and [Airflow Batch operator reference](https://airflow.apache.org/docs/apache-airflow-providers-amazon/stable/_api/airflow/providers/amazon/aws/operators/batch/index.html).

## Configure and migrate

Set `RP_RESOURCE_CONFIG` to non-secret JSON containing a writable state profile:

```json
{
  "state": {
    "plugin": "postgresql",
    "host": "approved-admission-db.internal",
    "database": "jarvis_admission",
    "user": "admission_writer",
    "sslmode": "verify-full",
    "sslrootcert": "/etc/ssl/certs/admission-ca.pem",
    "secret_provider": "gcp",
    "secret_id": "admission-writer-password",
    "secret_project_id": "approved-project"
  }
}
```

The referenced secret follows the database adapter's `{"password":"..."}`
contract. Profiles cannot contain literal passwords. Mount the trusted CA and
provide the workload identity's narrowly scoped secret access. Cloud execution
and production require PostgreSQL; separate per-container SQLite files are
rejected. Local development can use this profile instead:

```json
{"state":{"plugin":"sqlite","path":"/absolute/private/directory/admission.sqlite"}}
```

With the reviewed bootstrap profile in `RP_RESOURCE_CONFIG`, initialize once:

```sh
python -m jobs.common.resources init
```

The command creates only `resource_scope`, `resource_attempt` and their index;
it does not create a database or roles. Use a runtime writer with SELECT/INSERT/UPDATE
on `resource_scope` (UPDATE is required for its row lock), SELECT/INSERT/UPDATE
on `resource_attempt`, and no DROP or
DELETE privilege. `initialize: true` is available for disposable tests only.
Back up this control state independently of market-data inputs. Keep PostgreSQL
server clocks synchronized; the ledger uses server time. SQLite uses host time
and is suitable only for a shared local host.

Migration sequence:

1. Drain scheduled and manual work. Review the class definitions, region capacity,
   IAM, private database routing, TLS and quotas. Provision/initialize the ledger.
2. Review Terraform's plan: preserve the existing medium job/state address,
   increase its memory to 8 GiB, create small/large definitions and scoped grants,
   and reduce AWS capacity where applicable. Apply through the existing release
   policy. No infrastructure apply is part of this local implementation.
3. Put `RP_RESOURCE_CONFIG` and cost ownership in the reviewed runtime group;
   render configuration and deploy the same candidate digest to every class and
   the control node. The example groups deliberately do not invent credentials,
   database endpoints or secret identifiers for your environment.
4. Exercise native sizing, success/failure, termination, shared admission from
   manual and scheduled paths, quota exhaustion, permissions and ledger restore.
   Re-enable schedules only after representative load/cost acceptance.

A catalog change pins a new full catalog digest in `resource_scope`; mixed
policies fail closed. Drain old work and review an explicit migration of that
scope's revision to the new catalog digest while retaining all attempt/charge
rows. Do not clear the ledger or change the revision during active attempts.
Rollback also needs compatible ledger policy and definitions; inspect partial
class-image updates if a deployment or rollback command itself fails.

An isolated restored ledger must reconcile acknowledged post-backup receipts
before it can qualify for resumption. `jobs.common.resource_recovery.reconcile_receipts`
accepts a verified isolated PostgreSQL connection, the exact catalog digest and
trusted terminal receipts captured after work is drained. It retains every
restored row, inserts missing full envelopes once, can finish a matching old
lease, and rejects conflicting identities, terminal statuses or policy revisions.
Transactions roll back on conflict; replay is idempotent, and totals cannot fall
below acknowledged charges. This is an administrative restore operation, not a
job-admission path or an automatic live-ledger repair. The operator must verify
the destination, receipt provenance and quiescence before calling it. Never
point work at an earlier ledger to reset quota, erase attempts or refund failure.

Manual example: `ctl run run_var --date 2026-12-20 --resource-class large-memory
--remote`. New job modules need an explicit class or a reviewed catalog mapping.
A manual class selection changes the allocation, never the class's limits.

## Benchmark and local evidence

[benchmark_resources.py](../scripts/benchmark_resources.py) runs the same synthetic
2,000-position, 48,000-mark, 60,000-history-row workload in each class. The Linux
benchmark asserts cgroup CPU and memory limits and records elapsed/CPU time,
process peak RSS, numerical result checksum, catalog/source hashes, runtime image
ID and architecture in [benchmarks](../benchmarks). All three result checksums
match. These are single-run, network-disabled ARM64 container smoke measurements
using the cached qualification image with the current jobs mounted read-only;
they exclude cloud startup, source database I/O and representative peak memory.
They do not demonstrate parallel speedup or justify production right-sizing.

Reproduce from the repository root, replacing the class, CPU and memory with a
matching catalog entry. Use an immutable built image and an empty results folder:

```sh
docker run --rm --network none --cpus 1 --memory 2g --memory-swap 2g \
  -v "$PWD/jobs:/app/jobs:ro" \
  -v "$PWD/scripts/benchmark_resources.py:/app/benchmark_resources.py:ro" \
  -v "$PWD/benchmarks:/results" --user 0 \
  -e JARVIS_BENCHMARK_IMAGE="$BENCHMARK_IMAGE_DIGEST" \
  --entrypoint /opt/venv/bin/python "$BENCHMARK_IMAGE_DIGEST" \
  /app/benchmark_resources.py --resource-class small --output /results/small.json
```

Local verification covers real SQLite/PostgreSQL contention, aggregate limits,
nonrefundable failure quota, expiry, policy drift, missing tables, process-group
termination, manual/scheduled dispatch shapes, labels and provider deadlines.
The GCP mock-provider suite includes the named-class/IAM contract. A current
entrypoint smoke test checks admission and success metadata in a constrained,
network-disabled container. Cloud load, billing attribution export, native quota
behavior and restore acceptance remain outstanding environment qualification.
P5.6 [governed analysis access](analysis-access.md) is also implemented locally;
P5.7 [backfill exercises](backfills.md) is also complete locally;
P5.8 research workflow is the next implementation item.

## Local verification record — 2026-12-20

- Frozen offline dependency check: 353 packages.
- Full Python suite with disposable PostgreSQL 17: **416 passed, 2 skipped**.
- GCP mock-provider identity/resource contract: **16 passed**; no cloud apply.
- Ruff lint, affected-file formatting, `mypy jobs ctl` (42 files), Terraform
  formatting, whitespace checks, source distribution and wheel build: passed.
- Network-disabled current-entrypoint smoke: admission and job success passed.

| Class | Synthetic kernel wall time (seconds) | Process peak RSS (MiB) |
|---|---:|---:|
| `small` | 0.325831 | 162.50 |
| `medium` | 0.290624 | 162.61 |
| `large-memory` | 0.375758 | 162.53 |

These single observations are not performance thresholds or right-sizing
recommendations. The module-only `terraform validate` command requires a caller
configuration for the existing aliased billing provider; the mock-provider test
suite supplies both provider configurations and passes. No production ledger,
infrastructure or release image was created or deployed by this change.
