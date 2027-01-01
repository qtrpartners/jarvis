# Airflow integration with research, terminal and console

Status: required, planned; added 2027-01-01. Authority: P12 / UX-003/004, with
AF-001–006 as delivery subitems. The [production plan](../PRODUCTION_PLAN.md) and
[usability/efficiency plan](usability-efficiency-project-plan.md) own completion.
Reuse existing Airflow, workspace, research-run, identity, lineage and publication
contracts. This plan does not claim a local scheduler launcher, notebook-scheduling
adapter or console Airflow tab is implemented.

## Outcome and scope

A researcher can optionally enable development scheduling, select an approved
script or supported notebook-derived project, validate and run it, then inspect
its schedule, inputs, status, logs and results from the terminal or project page.
The console/hub includes an Airflow section and access to the full authorized
Airflow UI. Notebook/IDE/terminal use does not require Airflow, a study record,
method review or a prescribed team workflow. Ordinary startup stays lightweight.

Existing DAGs already dispatch jobs and verify their outputs. For example,
[`daily_pnl`](../dags/daily_pnl.py) uses [`dispatch`/`verify`](../dags/_common.py)
and the [control service](../compose/control.yml) defines scheduler/API/DAG
processor services. It expects configured metadata, secrets and provider targets;
it is not an advertised one-command local development stack. Reuse these controls
without assuming the currently configured cloud dispatchers provide local execution.

Platform/runtime owns the integration; developer experience owns development
startup and scheduling forms/commands; web/product owns console/hub presentation;
research/data owns input and result semantics; identity/security and operations
own access, lifecycle and recovery. Assign named implementers/reviewers before
each slice. Reference the selected locked Airflow 3 runtime, client/auth adapter
and exposed provider/OS matrix in implementation ADRs.

## Deliverables and technical verification

All rows are required and planned. Users choose whether to enable these tools.

| ID / dependencies | Accountable owner and deliverable | Technical evidence |
|---|---|---|
| AF-001 / UX-001/002/006, current Airflow/runtime and native container support | Developer experience + runtime: optional local development Airflow profile, owned metadata DB/migration, scheduler, DAG processor and API/UI; managed readiness, URL, stop/restart | A clean supported development account enables the profile and runs a synthetic script/research example without cloud credentials or a cloud batch call. Ordinary `jarvis` does not start Airflow. Missing prerequisites, ports, interrupted migration/start, unavailable DB, stop/restart and cleanup leave explicit status and preserve declared work; no shared/prod service is mutated. |
| AF-002 / AF-001 or authorized existing dev control plane, IDE-002 and research run contracts | Research/runtime + product: schedule from an approved project/script or qualified notebook runner; versioned schedule/parameter/resource configuration and paused-by-default registration | A selected versioned script/shared notebook function can run manually and on its declared schedule using the same runtime/source/input identities. Parameters are schema-checked, secrets stay in approved projections and runtime output verification is retained. Advertised direct Jupyter/Marimo formats pass their actual execution/artifact tests; an editor or notebook fixture is not scheduling evidence. |
| AF-003 / AF-002, source-owned time/calendar semantics | Developer experience + research: validation, dependency/parameter checks, schedule/timezone preview and local test before enablement | Show logical date/data interval and upcoming runs; reject invalid/ambiguous schedules, unsupported formats, unknown resources or unauthorized inputs before mutation. Dry run does not submit work or expose secrets. Manual local execution, retry, bounded timeout and output verification pass; enablement and historical catch-up remain explicit. |
| AF-004 / AF-002, existing dataset publication, lineage and quality contracts | Research/data + runtime: data/upstream readiness and authorized event/dependency scheduling | Show missing/stale/failed/ready inputs with permitted source links. Use approved publication/quality metadata, not unbounded data reads in DAG parsing. Duplicate/out-of-order events and retries cannot create duplicate logical work; exact input pins survive retries. Corrections produce explicit stale/current state without rewriting accepted results or silently resubmitting paid work. |
| AF-005 / IDE-005, TEAM-001 context/search, UX-004 and supported Airflow UI/API/auth adapter | Web/product + identity/security: Airflow section in console/hub, environment/project-scoped DAG/run/task/log/result views and native-UI access | Current identity/project/environment access applies to every list/detail/log/action/link. Native UI opens the mapped protected origin and scoped DAG/run; direct-route, copied-link, revoked-user, cross-project/environment, forged-header and backend-bypass tests pass. Qualified trigger/pause/retry/cancel controls enforce both native rights and Jarvis approved-run policy. No bearer token in URLs/browser storage; unavailability is visible. |
| AF-006 / AF-002–005, existing signed-image/source/promotion, admission and recovery controls | Release engineering + runtime/operations: reviewed dev/stage/prod schedule promotion, bounded execution/backfill/retry and rollback/recovery | Promote exact reviewed DAG/project/source/runtime/parameter/data/resource identities. Production denies arbitrary code, shell, unknown DAGs or unapproved parameter overrides. Schedules default paused/no historical catch-up; concurrency, retries, admission/cost and cancellation stay bounded. Restore/rollback retains run/input lineage and current grants without reactivating revoked access or replaying work twice. |

## Development and research workflow options

AF-001 is an optional service profile behind the installed startup flow; its exact
command spelling is selected with UX-001. Do not advertise an unimplemented
`jarvis` flag as available. The profile owns disposable development control-plane
resources and persistent development metadata/work separately from production.
Generate reviewed non-secret configuration, guide supported local authentication,
perform only owned dev migrations and show readiness/progress plus the UI URL.
Remote-only researchers can use an authorized existing development scheduler
without local Docker or local Airflow installation.

Keep scheduling configuration with the project through an optional versioned
file/form/API: target environment, reviewed entry point/format, parameter schema,
schedule/timezone, input dependencies, resource class, concurrency/retry/timeout,
owner and paused/enabled state. Use one schedule contract across CLI and console.
Registration may generate a reviewed DAG/adapter, but it must not evaluate arbitrary
configuration as code or let a researcher edit production DAG files directly.

Prefer the shared versioned Python function already used by notebooks and scripts
for scheduled research. A direct notebook runner is supported only after its exact
format, kernel/runtime, parameter, source-validation, timeout, cancellation and
artifact contracts are qualified. Notebook-local execution, preview, manual
durable runs and scheduled runs remain separate explicit actions over the same
declared source/data context; creating a notebook never enables a schedule.

Airflow coordinates lightweight dispatch and output verification; heavy computation
stays in the approved worker/batch environment. A local adapter must execute the
supported owned development runtime and synthetic fixtures rather than silently
selecting Cloud Run, AWS Batch or Azure. Scheduler/task success alone is not proof
of a valid research result. Retain the native run manifest, exact input/source/
runtime identities, output verification, lineage and durable result references.

New schedules are paused until enabled. Preview time zones, logical run dates,
business/calendar dependencies and catch-up effects before activation. Backfills
show the requested date range, task count and declared resource/cost bounds and
require an explicit authorized action. Retries retain the same approved input pins
and idempotency identity; an unresolved provider submission must be reconciled.
Corrected data can mark results stale or request an authorized new run, not alter
old evidence. Notifications use the existing opt-in research event/audience rules.

## Airflow in the console and project hub

Provide an Airflow navigation entry/environment overview and a project-specific
scheduling panel. Show permitted DAGs, paused/enabled state, next scheduled runs,
data/upstream readiness, recent DAG/task attempts, safe failure reasons and links
to logs, research run IDs, source/input versions and retained results. Keep
Airflow DAG run/task IDs linked to the native research/batch attempt rather than
requiring the user to reconcile different identifiers manually.

The full native UI is available through an environment-fixed authenticated HTTPS
route. Discover the endpoint from trusted configuration; generate supported
DAG/run deep links server-side for the pinned Airflow UI version. Authenticate
through the approved SSO/adapter and enforce current native DAG permissions plus
Jarvis project/environment policy. Console login does not itself grant Airflow
access. Keep provider/state administration and arbitrary secret/connection editing
outside the researcher's surface. An unavailable or unconfigured scheduler must
show explicit status rather than a misleading successful link.

Where selected and qualified, TS-001–006's
[optional Tailscale backend](tailscale-access-project-plan.md) supplies private
tailnet/Serve access to this console/native-UI route. Keep native DAG permissions
and Jarvis environment/action policy separate from network reachability; no
Funnel/public route or transport identity may bypass those controls. Include
active HTTP/WebSocket reconnect/revocation in the supported adapter's qualification.

Where console controls use Airflow APIs, use the supported pinned API contract
and scoped identity/capabilities; recheck authority for each action. Shared
controller credentials must not turn the console into an unrestricted proxy.
Verify gateway redirects, base paths, assets, logs, cookies, CSRF/origin handling,
session expiry/revocation and direct backend denial. Preserve clickjacking/frame
protections; an embedded native UI is optional and needs its own authentication/
browser qualification. The basic integration is a working panel plus protected
native-UI access, not a requirement to frame a separate app.

Expose trigger/pause/retry/cancel controls only where both native rights and
the Jarvis schedule/run policy permit them. Production research access is
inspection plus explicitly approved registered-run actions; native UI access
must not bypass source/image/parameter approvals or enable arbitrary production
execution. If the pinned native UI cannot enforce those restrictions, expose a
read-only native profile and route approved actions through the qualified control
API. Privileged operator interfaces retain separate explicit authority.

## Delivery order, decisions and operating limits

[PERF-001–009](performance-efficiency-project-plan.md) extends AF with a qualified
non-blocking remote wait/trigger lifecycle, bounded sweeps and stage-level timing
and regression evidence. Reuse current dispatch/admission/output verification;
do not merely flip a provider flag or relax remote concurrency limits. Preserve
native attempts, timeout/cancel/retry, current authority and durable results when
the scheduler or trigger/monitor restarts. Adapter support remains planned until
qualified against the locked provider/runtime.

Start AF-001 with a synthetic local fixture and AF-002/003's minimal script/shared
research adapter. Add AF-004 readiness integration and AF-005's console panel/native
UI using the same context/contracts, then qualify AF-006 promotion and recovery.
The terminal/local path does not wait for a complete project hub. Native Airflow
deployment, provider controls and existing operations evidence are reused rather
than charged twice or relabelled as this new interface's qualification.

Decide the supported local metadata/auth/storage topology, schedule schema and
notebook formats, data-event adapter, API/native-UI/SSO integration and DAG/run
permission mapping before their implementation slices. Set measured startup,
readiness, event lag, API/query, concurrency, retention and recovery budgets before
claiming support. Evidence uses the declared locked runtime, native supported
client/provider boundary and current-grant negative/fault cases. Missing native
cells or timings remain unknown; no numerical speedup or timeline is invented.

Operations owns start/stop, retention, version compatibility, diagnosis, safe
cleanup, upgrade/rollback and restore runbooks. Restore must not re-enable paused
or revoked schedules unexpectedly, resurrect access, lose retained run references
or duplicate work. Rollback preserves the last accepted schedule/runtime and
current policies; keep known-good source/artifacts independently of a dev volume.

AF-001–006 is required capability delivery within UX-003/004, not a required
research process. No minimum team size, study/method-review gate or new pilot
duration is introduced. Incremental effort must be re-estimated after the local
topology and auth/adapter decisions; it is not a fresh remaining-project forecast.
