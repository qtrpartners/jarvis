# Jarvis efficiency, speed and security survey

Reviewed 2027-01-01 against freshly fetched `origin/main`
`3e26d6b8e77abf7ffded6d59c04c6fe9a3177580`. This is a survey and prioritized
implementation proposal, not an amendment to mandatory scope or a production
security attestation. Findings describe that revision, not deployed state.

Delivery amendment 2027-01-01: the project owner has adopted all 14 findings as
required, planned work in the [companion delivery plan](efficiency-security-project-plan.md)
under P12 / ES-01–07 and P14 / SS-01–07. That document defines current scope,
owners, dependencies and technical acceptance; the survey below retains its
original baseline and measurement limits. The delivery branch also integrates
the earlier P13 connector/ingestion, PERF-001–009 and optional Tailscale plans,
reconciling their shared scope without changing surveyed-main history.

The best next investments are to remove avoidable database sorting, bound the
entire data-read lifecycle, reduce validation memory, finish moving blocking
authority operations off the Hub event loop, and tighten security coverage and
runtime policy consistently. Measure each affected path before assigning a speedup
or cost-saving target. No production timing, exploitability or current CVE count
is established here.

## Baseline and existing coverage

Reviewed data access/validation, research evaluation/cache, dashboard and workspace
controllers, secret resolution, Docker/Compose, scheduling and release workflows.
Also reconciled the existing [P12 usability plan](usability-efficiency-project-plan.md),
the separate [PERF-001–009 draft at `ee5bed1`](https://github.com/qtrpartners/jarvis/blob/ee5bed1/docs/performance-efficiency-project-plan.md)
and the owner's [P13 connector/ingestion amendment at `16c2543`](https://github.com/qtrpartners/jarvis/blob/16c2543/docs/connectors-ingestion-project-plan.md).
The latter two commits are not ancestors of surveyed main. Their requirements
are relevant proposed scope; they are not evidence of implementation on main.

Retain the optimizations already present: projected/filtered queries, PostgreSQL
server-side cursors, operation-scoped connection reuse with reset/cleanup,
persistent dashboard query workers, reused dashboard HTTP transport, batched Hub
permission projection, and explicit dataset/checkpoint/publication contracts.
Existing controls include digest-pinned images, non-root default runtime, source
and dependency identity checks, private credentials, read-only source databases,
native current-grant checks and isolated managed workspaces/viewers. The proposals
below extend these controls; they must preserve their semantics.

Priority P1 means the first engineering batch or a gate before enabling the
affected feature. P2 follows that batch or requires a measured design decision.
These are work priorities, not CVSS ratings. "Measured" means a small offline
synthetic probe; "code" means a directly observed implementation fact; "planned"
means a design requirement for a feature not yet delivered.

## Prioritized opportunities

| ID | Priority / evidence | Opportunity | Expected benefit and qualification |
|---|---|---|---|
| ES-01 | P1 / measured | Specialize database ordering for proven non-null keys; qualify matching indexes | Avoid unnecessary sort work; compare actual plans, rows/bytes and p50/p95 latency while preserving null order, collation and stable keys |
| ES-02 | P1 / measured + code | Bound validation memory and stream eligible research consumers | Reduce retained Python objects and peak memory; preserve all uniqueness, checksum and completeness guarantees |
| ES-03 | P1 / measured | Enforce one deadline across authentication, connection, query and cleanup | Prevent successful reads that exceed the caller's apparent budget; verify failures at every lifecycle stage |
| ES-04 | P1 / code | Move remaining synchronous registry work off the Hub loop and reduce repeated lookups | Improve concurrent responsiveness and resistance to slow-database pressure; retain fresh authority and mutation ordering |
| ES-05 | P2 / code | Reuse bounded SDK transports and explicitly budget secret retrieval | Reduce repeated client/auth setup and secret-service pressure; retain fresh secret/version checks and revocation |
| ES-06 | P2 / code | Add an explicit, governed validated-input reuse path | Make cache hits and repeated widget preparation cheaper where immutable input proofs permit it; never reuse access decisions |
| ES-07 | P2 / code | Target profile CI fan-out, persistent build caches and duplicate test work | Shorten feedback and reduce runner use; preserve affected checks and full release qualification |
| SS-01 | P1 / code | Retain complete vulnerability inventory and rescan deployed digests | Cover unfixed/lower-severity risk and new advisories without rebuilding; enforce existing deadlines and exceptions |
| SS-02 | P1 / code | Enforce authenticated Hub metadata database transport | Reject unsafe PostgreSQL URL settings instead of validating only the URL scheme |
| SS-03 | P2 / code | Select deterministic production cloud credentials | Avoid accidental environment/developer credential fallback and unnecessary credential-chain probing |
| SS-04 | P1 / code | Apply a consistent hardening and resource baseline to legacy roles | Reduce writable surface and resource exhaustion exposure; independently qualify each role's required mounts/capabilities |
| SS-05 | P1 / code | Reject oversized bodies before parsing and bound authority-request concurrency | Reduce CPU/memory/queue pressure on the shared control service without relaxing revocation checks |
| SS-06 | P2 / code, conditional impact | Make firewall reconciliation atomic and test interrupted cleanup | Keep deny rules effective through failures; validate a lifecycle risk rather than assume a demonstrated live bypass |
| SS-07 | P1 before enablement / planned | Extend P13 with explicit outbound-request and credential boundaries | Safely support SaaS, vendor downloads and warehouses with bounded transport, scopes and extraction |

## Efficiency and speed findings

### ES-01 — Remove avoidable sorts without changing ordering semantics

[Query compilation](../jobs/common/data_access/client.py#L138) prepends an
`IS NULL` expression for every order column, including columns declared non-null.
A 50,000-row SQLite fixture with an integer primary key produced
`USE TEMP B-TREE FOR ORDER BY`; the equivalent non-null-key control query did not.
This is an observed plan difference, not a measured production speedup or proof
that PostgreSQL chooses the same plan.

Compile a simpler order for a key whose non-null property is enforced and verified
at the source, or qualify an expression index matching the existing semantics.
Do not trust configuration alone to skip validation. Test ascending/descending,
nullable columns, collations, ties and duplicate-key rejection. Add representative
PostgreSQL plans separately; SQLite timestamp normalization functions and string
collations also need compatible physical indexes before assuming pushdown is cheap.
This is a concrete implementation slice for PERF-003/009, not a new query engine.

### ES-02 — Streaming must include validation and the consumer

[Batch conversion](../jobs/common/data_access/client.py#L264) constructs Python
records and normalizes each cell. [Contract validation](../jobs/common/data_access/contracts.py#L215)
retains a Python set for each uniqueness constraint, rebuilds the comparison
operator mapping inside the row/rule loop, and serializes canonical JSON per row
for its content digest. [Convenience reads](../jobs/common/data_access/client.py#L581)
collect all batches; [window reads](../jobs/common/data_access/client.py#L734)
retain all daily tables. The [research context](../jobs/common/research/runner.py#L265)
materializes pinned inputs before running the research function.

The validator probe retained 10,000 key entries at 10,000 rows and 50,000 at
50,000 rows, with about 1.47 MB and 6.80 MB of traced retained allocations
respectively. This excludes database/Arrow/RSS memory and is one uniqueness key,
not a general memory forecast. A batched cursor therefore does not establish
constant-memory end-to-end execution.

Precompile invariant validation work and benchmark Arrow/vectorized bounds,
comparisons and membership checks. For a unique key matching validated sort order,
adjacent-key checking can replace a full set; other keys require a bounded spill,
source-backed proof or another exact check. Never substitute a probabilistic check
that can miss duplicates. Introduce compatible streaming research operations and
byte/memory limits for variable-width data; preserve explicit materialized APIs
where algorithms need them. Keep checksum protocol bytes identical or version the
protocol with migration/replay tests. PERF-002 covers streaming; this survey adds
the validator's retained-key and per-row costs as specific work items.

### ES-03 — Budget the whole read lifecycle

[Connection acquisition](../jobs/common/data_access/client.py#L395), including
source approval, credential retrieval and connection retries, happens before the
[scan timer starts](../jobs/common/data_access/client.py#L185). Secret resolver
calls also have no explicit application deadline. A synthetic 150 ms connection
delay returned a completed read after 152.527 ms despite a 20 ms query timeout;
reported scan time was only 0.291 ms. This demonstrates the current timer boundary.
It does not demonstrate a slow production provider.

Define whether the public limit is a query-only or end-to-end budget and expose
both if necessary. Start an absolute deadline before authority/credential work,
pass remaining time through SDK retries, connect, SQL/fetch and cancellation, and
reserve bounded cleanup time. Validate secret-service stall, DNS/TLS/connect stall,
retries and early consumer exit. A coroutine cancellation alone does not stop a
blocking worker/SDK call. This improves both predictable latency and availability.

### ES-04 — Finish removing blocking authority work from the Hub loop

The dashboard's [native authorization helper](../jobs/common/dashboard/hub.py#L496)
already runs via `asyncio.to_thread`. However, [workspace handlers](../jobs/common/workspaces/hub.py#L254)
still open synchronous registries and execute SQL within async handlers;
[actor/viewer checks](../jobs/common/dashboard/hub.py#L143) also perform synchronous
authority work on paths used by the async dashboard handlers. A registry entry
opens state and verifies native protections. Some handler scopes span an `await`.
Slow database/secret operations can delay unrelated Hub requests.

Extract bounded registry operations into worker functions that create/use/close
their connections within one thread, or qualify an async adapter. Batch repeated
facts within the same authorized operation; do not cache permissions across
requests. Keep JupyterHub ORM objects on their owning thread and preserve checks
after awaited startup/mutation. Add slow-authority concurrent-request tests and
measure event-loop lag, queue depth, p95 response and connection count. Tornado
documents [offloading blocking calls](https://www.tornadoweb.org/en/stable/guide/coroutines.html#calling-blocking-functions).

### ES-05 — Reuse transports, with fresh authority and bounded retries

[Cloud secret resolvers](../jobs/common/cloud.py#L116) create a GCP Secret Manager
client, AWS Secrets Manager client, or Azure credential/Key Vault client for each
call. [Database credentials](../jobs/common/data_access/adapters.py#L49) are resolved
for new scans before scoped connection selection. Even within a reused database
operation, credential retrieval can remain repeated work.

Measure client creations, secret RPCs, handshake time and retries per operation.
Reuse appropriately scoped, thread/process-safe SDK transports and close them
deterministically; pass explicit deadline/retry policies. Keep secret values fresh
under the current per-scan contract. Any future value cache needs a separately
approved version/expiry/rotation/revocation design, not a global TTL chosen merely
for speed. Reuse the existing operation-scoped PostgreSQL mechanism rather than
adding an unrestricted credential-bearing pool.

### ES-06 — Make the cost of a cache hit explicit

[Evaluation](../jobs/common/research/runner.py#L286) reads and validates all pinned
input partitions before [result-cache lookup](../jobs/common/research/runner.py#L356).
Thus the current cache saves computation, not necessarily database transfer or
validation. Dashboard [query evaluation](../jobs/common/dashboard/runtime.py#L190)
explicitly bypasses the result cache, so parameter changes can repeat preparation.
These are conservative correctness choices, not permission bugs.

Instrument preparation, validation, lookup and compute separately. Consider
reusing immutable validated batches or exact-version preparation within a scoped
worker, with fresh grants, policy/source/runtime/input identity and deletion/hold
checks every time. A metadata-only fast path is permissible only if a trusted
immutable source/publication proof preserves existing validation guarantees;
otherwise continue rereading. Coordinate debounce/supersession and duplicate-work
coalescing with PERF-006. Do not imply a cache hit authorizes stale inputs or
cross-user reuse.

### ES-07 — Reduce CI work at the build and test graph

The [profile workflow](../.github/workflows/research-profiles.yml#L1) runs on every
PR and includes ten provider/profile image cells using plain `docker build`
without an external cache. Dockerfile dependency layers have local cache mounts;
they do not persist by themselves between fresh hosted runners. Publication
workflows already use external caches, so the gap is not all builds. The
[profile contract tests](../.github/workflows/research-profiles.yml#L31) and
[database conformance job](../.github/workflows/ci.yml#L125) also both run
`tests/test_research`.

Implement UX-011's conservative dependency classifier, keep required check names
reporting explicit skip reasons, and use provider/profile/architecture/lock/trust
scoped caches. Measure whether exporting dependency layers versus package cache
mounts is worthwhile; [Docker documents](https://docs.docker.com/build/ci/github-actions/cache/)
that cache mounts need additional handling for GitHub cache reuse. Preserve PR/
publication trust separation and digest/provenance checks. Deduplicate only tests
whose environment/coverage is actually equivalent; maintain full release and
scheduled compatibility runs. Track feedback time and runner minutes, not just
the speed of one cached job.

## Security strengthening findings

### SS-01 — Separate complete risk inventory from the merge gate

The [maintenance publication scan](../.github/workflows/maintenance-publication.yml#L131)
and other inspected publication scans request only HIGH/CRITICAL findings with
`ignore-unfixed: true`. That is consistent with the policy's fixed-severity merge
gate, but the retained report cannot establish an inventory of unfixed or lower-
severity issues. Trivy confirms that [this filter omits unfixed findings](https://trivy.dev/docs/latest/configuration/filtering/).
The reviewed workflow directory has no scheduled complete deployed-digest rescan.
The centralized external validation workflow was not audited in this survey.

Retain an all-severity, fixed-and-unfixed inventory separately from the blocking
decision; scan deployed digests/SBOMs against fresh advisory data on a declared
cadence and before promotion when evidence is stale. Associate findings with exact
image/service/lock identity and existing owner/deadline/exception policy. Automate
exception expiry and secret-finding validation in evidence consumers as well as
scanner exit status. Scanner reports and packages need coverage/freshness metadata;
unknown or failed scans must not be described as clean. No live advisory scan or
current vulnerability count was obtained here.

### SS-02 — Validate Hub metadata TLS independently of source-reader TLS

[Hub configuration](../jobs/common/workspaces/hub.py#L447) requires a PostgreSQL
URL in deployed environments but checks only its prefix before assigning it to
JupyterHub. It does not require `sslmode=verify-full` or a configured trust root.
This differs from the [data adapter's enforced TLS](../jobs/common/data_access/adapters.py#L174).
The code therefore permits a configuration lacking authenticated remote DB
transport; actual deployment settings were not inspected.

Parse and validate the metadata connection contract, reject disabling/downgrading
options for remote production endpoints, and require hostname/certificate
validation or an explicitly qualified authenticated local proxy/socket path.
Test wrong host/CA, absent TLS, parameter overrides, secret rotation and connection
errors without logging the URL/password. Include Hub metadata in the deployment
doctor and identity recovery runbook.

### SS-03 — Make production credential choice deterministic

The [Azure secret loader](../jobs/common/cloud.py#L145) uses `DefaultAzureCredential`
without restricting its chain in production. Supplying a managed-identity client
ID selects that identity when its chain entry is used; it does not by itself
remove environment/developer credential entries. This is a hardening gap against
the attached-identity intent, not evidence that a wrong identity is currently used.

Select an explicit managed or workload-identity credential for deployed roles,
keep developer chains for local development, and test that a missing approved
identity fails even if unrelated credentials are present. This follows Microsoft's
[production identity guidance](https://learn.microsoft.com/en-us/azure/developer/python/sdk/authentication-azure-hosted-apps).
Apply equivalent no-developer-fallback checks to GCP/AWS deployment environments;
retain supported workload federation where required by P13.

### SS-04 — Bring legacy roles up to the managed-runtime baseline

[Managed workspaces](../jobs/common/workspaces/hub.py#L170) and
[Marimo](../compose/notebook.marimo.yml#L54) declare read-only root filesystems,
capability restrictions, no-new-privileges, process limits and bounded writable
mounts. The [base Jupyter service](../compose/notebook.yml#L9) lacks those explicit
limits; the [feed service](../compose/feed.yml#L29) has a memory cap but lacks the
same hardening fields. Both still inherit the image's non-root user; neither is
claimed to be privileged or publicly exposed by this finding.

Declare and test a minimum policy for every supported role, including control
services where feasible: capability drop, privilege escalation prevention,
read-only root, writable scratch/log/run mounts, CPU/memory/swap/PID bounds, and
seccomp/AppArmor policy on supported hosts. Qualify notebook persistence, Airflow
logs, feed checkpoint recovery and native tooling before enablement. Keep Docker
socket and privileged host operations in trusted controllers; assess a narrow
broker interface as a later blast-radius reduction. Docker describes the
[daemon trust boundary](https://docs.docker.com/engine/security/); rootless operation
needs qualification against the current UID/mount/network design rather than a
configuration toggle.

### SS-05 — Put input and work budgets before expensive processing

[Workspace mutation handlers](../jobs/common/workspaces/hub.py#L275) call JSON
parsing before applying their 8 KiB limit; the dashboard start/stop handler has a
similar order. Jupyter viewer servers have explicit body caps, but the inspected
Hub configuration does not establish equivalent small management-route ingress
limits. Session/start quotas exist; explicit per-principal management/authority
request rate limits and bounded worker queues were not found in these paths.
Ingress proxy limits and live exposure were not inspected.

Reject by byte length/content type before decoding, set compatible proxy/server
body/header/timeout limits, and bound concurrent authority work by principal,
project and service. Use overload responses and bounded queues; do not let an
unbounded executor queue replace event-loop blocking. Preserve active permission
revalidation and avoid starving revoke/stop requests. Test oversized/malformed and
slow-body requests through the real proxy and direct authorized backend route.
Tornado exposes the relevant [HTTP server limits](https://www.tornadoweb.org/en/stable/httpserver.html).

### SS-06 — Preserve deny rules during firewall reconciliation

[Network setup](../jobs/common/workspaces/network.py#L60) flushes a controller chain
and appends allow rules before adding its final DROP through separate commands.
It validates ownership/IPv6 constraints, and normal preparation happens before
starting the new container. Those facts reduce exposure. However, incremental
updates/interruption can leave a partial chain; the network helper itself does
not reject an existing network merely because containers are attached.

Build a replacement chain with deny behavior in place and atomically switch the
controlled jumps, or qualify an equivalent transactional firewall update. Retain
deny coverage on command failure, controller restart and cleanup races. Inject
failures at every command and test a still-running fixture container with the
actual supported Docker/firewall backend. This is a conditional lifecycle risk
identified in code; no live packet escape or normal-path exploit was tested.

### SS-07 — Design P13 transport policy before opening new egress

Current [workspace endpoints](../jobs/common/workspaces/models.py#L30) bind explicit
IPv4 addresses/ports, reject link-local metadata destinations and disable DNS
fallback. SaaS and vendor/warehouse APIs need different transport behavior:
rotating DNS, redirects, OAuth callbacks and sometimes signed download URLs.
The P13 plan is not implemented, so these are pre-enablement requirements.

Add approved endpoint/tenant/account policy, redirect-hop and resolved-address
validation, cross-origin credential stripping, explicit proxy policy, TLS
verification, response/decompression byte ceilings and bounded streaming. Keep
OAuth state/PKCE/refresh/revoke and service-specific scopes; outbound write/message
authority remains separate from ingestion. Qualify metadata/private-address denial
without breaking approved private warehouse endpoints, whose access needs an
explicit scoped exception/profile. Warehouse reads need read-only roles, scan/
warehouse/egress budgets, cancellation, snapshot identity and staging cleanup.
SaaS data and OAuth secrets must not share a trust boundary with arbitrary research
Python or agent text. Existing AST source guards explicitly are not a sandbox.

## Delivery order and plan reconciliation

First take ES-01/03/04 and SS-01/02/04/05 as small, independently reviewable work:
ordering fixtures, end-to-end budgets, Hub blocking/queue reduction, complete scan
inventory, metadata transport and a tested role/request baseline. Establish
PERF-009 stage/latency/memory/cost measurements as each slice lands; do not wait
for a full telemetry platform before fixing a demonstrated boundary.

Then address ES-02/05/06/07 and SS-03/06 with validation equivalence, auth/rotation,
native lifecycle and release tests. ES-07 has direct UX-011 coverage, ES-01 maps to
PERF-003, ES-02 to PERF-002, and ES-06 to UX-010/PERF-006. Keep PERF-001's
nonblocking remote-job waiting high in the existing queue: GCP/AWS dispatch still
sets `deferrable=False`, but this was already identified in the performance draft
and is not a new survey discovery. Do not add general warm capacity or another
distributed platform before measurements justify the isolation and operating cost.

Carry SS-07 and the shared deadline/validation/budget work into P13 before enabling
SaaS/vendor/warehouse connections. Reconcile older database-only statements in the
PERF draft with the owner's P13 amendment when those branches integrate. Reuse
existing dataset, source, permission, resource and publication authorities once.

Also refresh [SECURITY.md's deployment boundary](../SECURITY.md#deployment-boundary):
its statement that Jarvis has no multi-user authorization is stale relative to
the implemented managed Hub/workspace/dashboard paths. Document the supported
legacy tunnel model and managed multi-user model separately, with their respective
qualification limits. Historical reviews and receipts keep their original scope.

## Verification, measurements and limits

The [probe script](evidence/research/efficiency-security-2027-01-01/probes.py) and
[JSON results](evidence/research/efficiency-security-2027-01-01/results.json) retain
the exact baseline/lock identity, synthetic query plan, injected connection-delay
observation and validator allocation observations. Python 3.12.14 ran on macOS
arm64 using the existing `jarvis-packaged-start` development virtual environment.
That environment was reused without installing packages or rebuilding a release;
these are local mechanism checks, not frozen-image/provider qualification.

| Check | Result |
|---|---|
| SQLite conformance and contract tests, `-k sqlite` | 53 passed; 2 PostgreSQL-specific transaction/auth cases skipped; 64 deselected |
| Cache-key, workspace CLI and checkpoint/archive tests | 37 passed |
| Offline probes | Completed; no cloud/service access or real market/user data |
| Probe script lint | Passed |

Validator traced allocation observations cover eight columns, one uniqueness
constraint and two comparisons. Tracemalloc adds overhead: the recorded 0.794 s
and 3.836 s durations at 10k/50k rows are not throughput benchmarks. Query-plan
controls demonstrate sort selection, not elapsed-time savings. Focused tests
establish only the exercised baseline behavior; they do not verify a proposed
fix. No production load, TLS endpoint, cloud IAM, live firewall, secret rotation,
new vendor/warehouse or current vulnerability scan was performed. Required native
provider/client/source checks remain future implementation acceptance.
