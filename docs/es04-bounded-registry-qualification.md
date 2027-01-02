# ES-04 bounded Hub registry operations

Status: source implementation and native local qualification; protected candidate
CI remains the integration gate. This slice supplies SS-05's bounded execution
foundation. Production recovery, deployment, per-principal admission and the
remaining SS-05 ingress/body limits retain their separate gates.

Accountable maintainer/source reviewer: `joshuamyers22`, under the existing
solo-owner source integration convention and explicit ES-04 task instruction.
Implementation and automated verification: Codex. Production/release acceptance
remains with the existing named owners. The production project template's
latency/resource-budget, controlled-evidence, stop-condition and rollback guidance
is applied here; local synthetic results are not production SLOs.

## Outcome and ownership

Workspace handlers, dashboard actor/viewer lookups, collaboration authorization,
reconciliation and OIDC subject lookup previously performed native registry work
on the Hub event loop. Several handlers retained a registry across awaited
startup, shutdown, snapshots or filesystem restoration. Existing `to_thread`
calls used the shared executor's unbounded submission queue.

These paths now submit complete synchronous native operations to dedicated bounded
workers. Each operation creates, uses, rolls back and closes its own connections
on the same worker thread. Registry access rejects a different thread before
touching or closing the connection. Trace/deadline context propagates; an existing
native connection pool from the submitting thread is explicitly excluded.

Only plain arguments, native records and validated configuration/document models
cross that boundary. Hub `User`, spawner and SQLAlchemy session objects stay on
the Hub thread. Native synchronization collects current records in workers;
the Hub thread applies a batched, atomic ORM projection. Workspace status batches
identity/policy, sessions and latest checkpoint into one registry connection.
OIDC resolves the original case-sensitive subject in a worker and validates the
same native issuer/subject before accepting its canonical username.

The fixed ES-03 deadline covers native authority/credential/connect/SQL work in
each admitted operation, including its time awaiting an executor thread. An
expired operation cannot start a late mutation. An intermediate successful
registry close is ordinary work; it does not consume the entire operation's final
cleanup reserve. Registry failure/cancellation cleanup uses that fixed reserve.
The [ES-03 driver/SDK qualification and limits](es03-read-deadline-qualification.md)
continue to apply, including supported libpq and noninteractive authentication.

## Capacity and cancellation contract

| Lane | Default admitted operations / threads | Default caller/native budget | Configuration ceilings |
|---|---:|---:|---|
| Authority reads and authentication | 20 / 4 | 5 seconds | `registry_workers`: 1–16; `registry_queue_limit`: 0–64; `registry_timeout_seconds`: 0.1–30 |
| Control: revoke, cancellation, stop/cleanup | 2 | 30 seconds | `registry_control_workers`: 1–4; `registry_mutation_timeout_seconds`: 1–120 |
| Lifecycle: preparation, checkpoint, restore, release work | 4 | 120 seconds | `registry_lifecycle_workers`: 1–8; `registry_lifecycle_timeout_seconds`: 5–3600 |

All fields are optional in `HubConfig`; old configurations retain these bounded
defaults. The published [Hub schema](../schemas/workspace-hub.v1.json) matches the
strict runtime model. Limits apply per Hub process. There are at most ten worker
threads and 26 admitted operations by default, and 28 threads / 92 admitted
operations at the configuration ceilings. Authority permits sixteen waiting
operations to absorb browser authorization bursts. Control and lifecycle have no
additional waiting capacity. The absolute deadline starts at admission, including
queue time; cancelled or expired queued operations never execute their callback.
The executor's total queued/running work cannot exceed its lane's admission count.
Admission overflow fails immediately with 503; there is no unbounded waiter or
submission queue. Setting `registry_queue_limit` to zero disables burst waiting.
Control admission remains separate from slow authority reads. Actual database
locks, upstream SDK capacity and transport health can still reject or delay a
control operation within its bound; this is not a per-principal fairness claim.

Timeout or request cancellation signals the native deadline and discards a late
response. Admission remains occupied until the real worker exits. The awaiting
request cannot release capacity while a driver still owns a connection. Unknown
native cleanup quarantines the slot rather than reporting it idle; snapshots
distinguish admitted, running, queued, rejected and unresolved counts. Shutdown
stops reconciliation callbacks and admission, then gives already admitted work a
fixed five-second drain grace before signalling remaining work. This preserves
healthy native reconciliation across Hub restart: cancelling it immediately can
trigger its fail-closed container removal. Stalled work still receives native
cancellation after the grace; unknown cleanup remains quarantined.
Reconfiguration requires a drained pool;
unresolved slots require investigation and worker restart.

Python threads are not forcibly killed. Qualified native DB/credential calls use
the actual ES-03 bounds, including owned SDK processes. Longer lifecycle methods
retain their existing bounded transport, local filesystem/quota and reconciliation
contracts. Cancellation cannot undo an already committed mutation or instantly
preempt arbitrary filesystem/native code. Its slot remains held, and following
authority/commit boundaries reject expired work. A 503 or lost response to a
mutation is unresolved: inspect current state and its request/version identity,
then reconcile; do not assume rollback or blindly replay it. Arbitrary callbacks,
unreliable remote filesystems and OS/kernel hangs are outside qualification.

## Fresh authority, generations and mutation order

Hub identity/scope helpers are local checks; every native data or mutation helper
also checks the live individual/native authority. No grant, secret or permission
cache is introduced. SQL-owned grants, protected RLS tables, exact native identity
bindings, source validation/checksums, UID/storage boundaries and existing request
body validation remain in force. Async results do not carry an ORM object or an
open transaction back to the loop.

Dashboard startup retains one cold-start deadline through supervised stop/spawn
and final current-session/release checks. Current Hub scopes and spawner/session
generation are checked after awaits. Status rejects a changed release/version
instead of combining old metadata with newer readiness. Candidate cancellation
retains the individual issuer/binding check as well as SQL-owned management grants.

Workspace stop captures the original native session IDs. A newly admitted
replacement after an awaited Hub stop is rejected as a conflict and never retired
by the stale request. Spawner cleanup also guards its captured generation before
native work and before maintained Docker cleanup. Native locks continue to order
checkpoint, stop, admission and recovery across controllers.

Workspace recovery holds its admission lock and connection entirely inside one
worker through trusted filesystem restoration. Collaboration recovery instead
uses explicit phases: validate/capture source and commit the native restoring
generation; close that registry; await supervised Hub shutdown; then reopen in a
worker, acquire the document lock, recheck the live owner/issuer, generation,
restoring state and absence of active sessions, restore files and finish natively.
Revocation, cancellation or stale completion leaves the generation unready for
recovery. An older completion cannot overwrite a newer restore generation.

## Verification and evidence

Local qualification uses Python 3.12.14 on Darwin arm64, the frozen dependency
lock, disposable loopback PostgreSQL and synthetic authority/data only. Open
TEAM-001 PRs were surveyed; their route-wiring changes are independent of these
existing Hub handler bodies. No production host/source account was accessed.

[Controlled local observations](evidence/research/es04-bounded-registry-2027-01-01/local.json)
retain exact runtime/test/lock hashes and all 43 passed final fault cases on
PostgreSQL 16.16, with no skipped cells. In this run, two 300 ms worker operations
completed together in 311 ms while heartbeat p95 was 6.3 ms. Real PostgreSQL
authority stalls retained heartbeat p95 of 6.4 ms and used exactly two native
connections for two status requests, each created/used/closed on its own thread.
The warm real-ORM projection used 14 SELECTs for both 20 and 40 rooms, including
maintained ORM health/eager-loading work; it did not grow per room. These are
synthetic observations, not production speedup or latency-distribution claims.

- `tests/test_host/test_registry_execution.py`: real thread overlap and loop
  heartbeat measurements; fixed admission/queue bounds; cancellation and late
  values; queued-expiry mutation rejection; native cancellation; unresolved
  cleanup quarantine; context/pool isolation and independent control admission.
  A twenty-request authorization burst uses four threads and sixteen queue slots;
  the twenty-first request is rejected. Both cancelled and expired queued work
  retain their slot until drained and cannot start a late mutation.
  Shutdown tests cover healthy reconciliation draining before cancellation and a
  stalled operation receiving cancellation after a finite grace.
  The actual collaboration reconciler also proves immediate cancellation enters
  its fail-closed removal path while orderly draining preserves existing servers.
  Existing host CI repeats this on both Linux architectures, both macOS hosts and
  Windows. A 300 ms native stall must leave heartbeat p95 below 150 ms and maximum
  below 250 ms; these are synthetic regression ceilings, not production targets.
- `tests/test_workspaces/test_execution.py`: real PostgreSQL delayed/locked
  authority, exact create/use/close thread ownership, one batched connection per
  status request, loop responsiveness, cancellation/cleanup recovery, reserved
  control revocation, intermediate-close budget and replacement-session safety.
- `tests/test_collaboration/test_execution.py`: real native grant revocation,
  restore generation ordering, stale completion, cancellation and recovery.
  File operations use controlled doubles for these fault boundaries; existing
  privileged Linux Hub/browser tests qualify actual UID/filesystem restoration.
- `tests/test_collaboration/test_hub_execution.py` and existing dashboard
  projection tests: real Hub ORM ownership, batched warm room projection, current
  membership changes, narrow access scopes and atomic privilege-drift rejection.
- `tests/test_dashboard/test_execution.py`, existing startup/reopening and scope
  tests: post-await scope/release checks and retained native individual authority.
  Existing PostgreSQL 16/17 and native Linux browser workflows remain required.

Install with `uv sync --frozen --extra dev --extra gcp --extra workspace`. Set
`JARVIS_TEST_POSTGRES_PORT` to a task-owned disposable `jarvis_test` fixture using
the existing synthetic test credentials, then run:

```sh
uv run --frozen pytest -q tests/test_host/test_registry_execution.py
uv run --frozen pytest -q tests/test_workspaces tests/test_collaboration tests/test_dashboard \
  --ignore=tests/test_workspaces/test_linux.py \
  --ignore=tests/test_collaboration/test_linux.py \
  --ignore=tests/test_dashboard/test_linux.py \
  -o junit_family=legacy --junitxml=.runtime/es04-registry/native-tests.xml
```

An unset port skips PostgreSQL cells and cannot qualify native authority. Do not
overlap test commands on the same synthetic database: existing fixtures create
shared source tables. Local observations retain exact runtime/test/lock hashes;
candidate CI binds supported native/OS results to the committed head. Retained
workspace/collaboration authority and host JUnit artifacts include these cases.
Existing protected check names and validation/permission assertions are retained.

## Operating response, stop conditions and rollback

Monitor lane admission/rejections, unresolved capacity, native operation latency,
loop lag and failed reconciliation. Sustained 503s require inspecting authority
health and bounded capacity; raising worker counts can worsen DB/SDK pressure.
Drain unresolved workers, verify owned resources and reconcile pending native
claims/generations before resuming. Do not recycle an unknown slot, clear a
restoring barrier or broaden grants to recover availability.

Block integration on loop-owned native SQL, cross-thread connection/ORM use,
unbounded submissions, capacity released before worker exit, stale successful
routes/completions, failed permission/validation behavior or an affected native
matrix failure. No production performance claim follows from synthetic timing.

Rollback through reviewed source/release controls to main
`5c4dcf4e161ee45faf9f51323885d8e89ed7df13`. Remove any explicit `registry_*` worker
settings before using that revision's strict Hub config parser. There is no
database/schema/checksum/grant migration. Native restoring/starting states retain
their existing recovery/reconciliation procedures; do not discard checkpoints,
leases or accounting. This restores the prior known loop-blocking behavior, so
affected service enablement must be reassessed. No deployment is performed by
this source change. Task-owned local fixtures are removed after verification.
