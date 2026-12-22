# Failure drills

P6.6 provides a repeatable **local synthetic** failure exercise and an explicit
live qualification matrix. The runner creates its own loopback PostgreSQL server,
uses temporary fixture databases and Airflow containers, injects faults, validates
recovery and removes its resources. It never accepts a production database, cloud
project, source profile or market-data input. The report cannot authorize a
production deployment or establish an operating SLO.

## Run locally

Use the frozen GCP/development environment and a prebuilt GCP Jarvis image
containing P6.4 or later, with working migration/scheduler/API/Jupyter roles:

```sh
uv sync --frozen --extra dev --extra gcp
uv run --frozen python -m scripts.exercise_failure_drills \
  --directory recovery-evidence/p66-UNIQUE-RUN \
  --image LOCAL_GCP_IMAGE
```

The directory must not exist. The runner refuses production/governed sessions and
remote Docker endpoints/contexts, inspects the local image before work, creates a
mode-0700 evidence directory and uses unique names for its disposable resources.
The Docker daemon must be local through a Unix socket. Docker, PostgreSQL image
availability, the GCP runtime image and the repository's Python dependencies are
prerequisites; normal image preparation may require registry access. Tests run
serially against the owned `jarvis_test` database with fixed synthetic credentials.
Do not run these fixtures concurrently against a shared test server.

No supplied market/source configuration is forwarded. The runner removes `RP_*`,
`AIRFLOW_*` and prior `JARVIS_TEST_*` settings from child environments; tests use
fresh local fixture profiles. It neither sends a notification nor invokes the
cloud recovery runner. It stores only aggregate operational outcomes in
`report.json`, removes temporary JUnit files, and excludes raw tool/driver output,
market rows and credentials. This report is not a sampling/evaluation artifact.
On failure it exits nonzero and records the failed stage when reporting remains
possible. Never relabel a partial/skipped exercise as a pass.

## Local exercise matrix

| Scenario | Actual fault and acceptance |
| --- | --- |
| `consumer_precommit_kill` | Real SIGKILL at the checkpoint transaction fault point on SQLite/PostgreSQL; no partial records/checkpoint, then one successful application |
| `consumer_postcommit_kill` | Real SIGKILL after durable commit but before acknowledgement; checkpoint/record survive, restart applies zero duplicate changes |
| `consumer_ack_loss` | Commit completes and acknowledgement raises; durable state remains consistent and retry applies no duplicate |
| `malformed_database_result` | Physical result conflicts with declared schema; no checkpoint advancement and failed-range quarantine receipt |
| `database_permission_revoked` | Real PostgreSQL SELECT grant is revoked from a restricted reader, reads fail without advancing state, then an owner grant restores continuity |
| `database_unavailable` | Real connection refusal at a bound non-listening loopback endpoint; no checkpoint progress, normal approved source resumes afterward |
| `batch_timeout_descendants` | Real process group exceeds its deadline; supervisor returns 124 and child/descendant processes are dead or awaiting OS reaping |
| `batch_cancel` | Real SIGTERM to the supervisor; supervised work terminates and reports cancellation |
| `control_process_loss` | Kill the disposable Airflow scheduler, observe the private composite control probe fail, restart and require fresh healthy scheduler/API/metadata evidence |
| `metadata_logical_restore` | Quiesce scheduler/API, write an acknowledged synthetic marker, take a PostgreSQL logical backup, stop the database and observe failed metadata telemetry, restart, remove/recreate only the disposable database and restore, then verify marker, Airflow DB and composite control health |

The two container scenarios are an opt-in mode of
`scripts/smoke-image.sh IMAGE gcp --failure-drills`; ordinary smoke runs keep their
normal behavior. The shell script names only containers it creates and cleans
them on exit; the runner additionally removes/checks its exact owned container
and network names. Abrupt machine/daemon loss can still require manual cleanup
of those exact names. Do not use broad Docker prune or remove unrelated fixtures.
A cleanup failure prevents a passing report. Review anonymous containers/volumes
if the operating system kills the entire process tree before its cleanup runs.

Native-only permission/connectivity tests skip their SQLite variant, but the
runner requires a successful PostgreSQL test for each incremental scenario.
Successful unit collection alone is insufficient. Each test command is bounded
to 90 seconds; the container exercise is bounded to ten minutes, with shorter
readiness and API budgets internally. The logical restore deliberately destroys
only the newly created smoke database after quiescing its writers. These faults
must never be redirected to an existing database or host.

## Evidence and interpretation

A passing report contains all ten scenarios, elapsed wall time, successful native
case counts, verified fixture cleanup, the exact local image ID, the source base
commit and hashes of qualified source files. File hashes identify a locally
modified candidate even when its final documentation/evidence commit follows the
run. Compare them with the reviewed files before reusing evidence. Image IDs are
Docker configuration identities, not registry manifest digests; do not compare
them interchangeably. Keep private failed-run diagnostics in the incident store
and reproduce the named failed scenario on a new fixture when needed.

The retained [local result](evidence/failure-drills/local.json) records functional
exercise outcomes only. The synthetic acknowledged marker is not an inventory
of production publications; its recovery proves neither production metadata RPO
nor zero acknowledged market/publication loss. Process loss is not whole-node
loss, PostgreSQL logical restore is not managed HA/PITR, and database GRANT/REVOKE
is not cloud IAM revocation. Local refusal does not test all DNS/TLS/private
endpoint failure modes. Report those scopes separately.

## Live qualification matrix

The incident owner uses [operational runbooks](operational-runbooks.md) and a
private [incident record](incident-record.md). Before a live drill, name the
operator, reviewer, source/data owner and recovery owner; review exact targets,
blast radius, retained history/backups, stop conditions, timing and cleanup.
Use staging fixtures with no production writers. Preserve current checkpoints,
images/configuration, schema and affected source/object identities. Production
fault injection is not authorized by this document or the local runner.

| Live scenario still required | Procedure and evidence |
| --- | --- |
| Managed-source consumer crash at both commit boundaries | Repeat native-source/retention and durable-state exercises using a staging consumer; validate checkpoint/receipt continuity and resumption without losing acknowledged events |
| Whole control VM loss/replacement | [Host images](host-images.md), [supervision](service-supervision.md), [control recovery](operational-runbooks.md#scheduler-or-control-down): lose/replace the staging control VM, reconcile remote executions and validate functioning scheduling, logs and durable state |
| Managed Cloud SQL failover | [Cloud SQL](cloud-sql.md) and [metadata outage](operational-runbooks.md#metadata-database-unavailable): use an approved staging topology that actually supports HA, validate private reconnection and scheduling without duplicate dispatch; ZONAL staging is not an HA failover proof |
| Managed backup/PITR and service cutover | [Recovery drills](recovery-drills.md), [metadata restore](operational-runbooks.md#metadata-restore): retain component evidence separately from incident-to-cutover time, actual acknowledged-loss RPO and schema/key/secret validation |
| Provider batch timeout/cancellation | Confirm actual provider terminal state, descendant/resource cleanup, admission reconciliation and no orphaned billable work under the production-shaped staging job definition |
| Malformed source publication/range | Stage source-owner-controlled schema/manifest faults and verify no publication/checkpoint advances, private quarantine is retained and reviewed repair succeeds |
| Revoked cloud IAM | Revoke one reviewed staging workload grant (scratch object or dedicated canary test secret/log view), prove denial and failed/unknown telemetry, restore the exact grant through reviewed infrastructure, and verify both intended access and prohibited cross-role denial |
| Unavailable dependency | Exercise real private database/network/TLS/secret/audit/logging dependency outages in approved staging scope; prove fail-closed input/audit/publication behavior and bounded recovery without vendor/file fallback |
| Artifact/state/notebook restoration | Run all isolated [quarterly recovery components](recovery-drills.md) and validate the complete restore acceptance for each path in [runbooks](operational-runbooks.md); one synthetic object/marker cannot prove complete acknowledged inventory recovery |
| Alert receipt and acknowledgement | Deferred at the user's request. Follow [P6.3 routing qualification](dashboards-alerts.md) when separately authorized; retain actual receipt/acknowledgement and escalation timestamps, never infer delivery from logs/configuration |

GCP's existing recovery automation is restricted to dev/stage and does not perform
production cutover. The earlier recovery records remain historical evidence for
their named image/configuration; they do not qualify these new database-consumer
paths. Do not remove environment guards or broaden recovery IAM to run a drill.
AWS/Azure native fault/restore/IAM/alert exercises remain provider-parity work.

## Acceptance and follow-up

Measure actual UTC detection, acknowledgement, service loss, recovery, cutover and
cleanup times against [P6.1](service-objectives.md), preserving individual misses
and unknowns. Local component timings do not start or stop a production recovery
clock. A failure at its deadline remains a failed event after eventual recovery.
Record rollback/abort decisions and every temporary access/resource disposition.
Retain evidence for at least 90 days and longer where the release/recovery policy
requires. [P6.7 operating cadence](operating-cadence.md) tracks remaining live qualification,
ownership and incidents through the private gate register and review deadlines.
Local green is not Phase 6 production acceptance.
