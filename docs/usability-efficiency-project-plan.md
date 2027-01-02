# Jarvis usability and efficiency delivery plan

Status: required, planned; added 2027-01-01. Authority: P12 / UX-001–012 in the
[production plan](../PRODUCTION_PLAN.md). Source survey reviewed main baseline
`930e523` plus the terminal startup/launcher changes at `75c9b5c` in PR #175.
The findings below become delivery requirements through the ownership and technical
verification table. Interface examples remain proposals unless explicitly identified
as implemented. No finding is fixed or qualified merely by adding it to this plan.

Scope amendment 2027-01-01: the required
[efficiency/security delivery plan](efficiency-security-project-plan.md) adds
P12 / ES-01–07 and P14 / SS-01–07 from the further source survey. ES-01/02/06
extend UX-010 with concrete query-ordering, bounded-validation/streaming and
governed preparation-reuse work; ES-03/04/05 add total read budgets, bounded Hub
authority work and scoped SDK lifecycle; ES-07 concretizes UX-011's CI work.
P14 supplies scan, metadata TLS, production identity, role/request/firewall and
external-transport hardening. Use its per-item ownership and acceptance rows,
count shared work once, and keep all new capabilities planned until qualified.

The largest opportunity is to reduce the infrastructure details a researcher
must remember: environment configuration, tokens, image digests, receipt paths,
tunnels, operation IDs and recovery steps. Most recommendations can reuse the
existing authorization, workspace, run, publication and retention controls.

Scope: setup, CLI, environment selection, notebooks/IDEs, research execution,
dashboard publishing, recovery, documentation and CI. Evidence comes from code
and documentation inspection, the local launcher's live verification, and an
isolated legacy-shell exit-status reproduction. This was not a production load
test or a benchmark across providers. Potential speedups remain unmeasured.

## Priorities

| ID | Priority | Improvement | Existing plan coverage |
|---|---|---|---|
| UX-001 | High | Install once; start a development environment with `jarvis`; select dev/stage/prod explicitly | Required by the terminal startup plan, IDE-001/003/004 and XPL-002/003/006. Current local launcher is only an interim development shortcut. |
| UX-002 | High | Guided setup/login and discoverable project/environment/data profiles | Context and self-service foundations are planned under IDE-001 and TEAM-005; a consistent end-user onboarding flow still needs delivery. |
| UX-003 | High | Open Jupyter, Marimo or an IDE without manual tunnels or token handling | First managed Hub JupyterLab/Marimo slice implemented; local notebook/IDE adapters and AF-001 remain separate. See the notebook-opening verification record. |
| UX-004 | High | Find, watch, cancel, reopen and reproduce runs by short ID or project | Run primitives exist; P9's shared run contract and TEAM-001's hub/search are planned. Receipt-path bookkeeping remains exposed. |
| UX-005 | High | Guided dashboard preparation/publication with automatic operation bookkeeping | DASH publication controls exist. A simpler author-facing workflow can wrap them without replacing existing release/access rules. |
| UX-006 | High | User-focused diagnostics and actionable failure recovery | XPL-002 plans diagnostics. Current doctor commands serve different layers and do not provide one coherent startup diagnosis. |
| UX-007 | High / quick fix | Correct exit codes, consistent human/machine output, useful errors and optional shell completion | Some pieces are planned; a concrete legacy shell exit-code issue and generic error messages remain. |
| UX-008 | Medium / quick fix | One golden onboarding path and one source for tool versions | Documentation and examples are scattered; version drift is confirmed. The local launcher reduces one part of the setup burden. |
| UX-009 | High | Pull a qualified release image and make warm startup/reconnect cheap | Required by the new production terminal plan. The local prototype builds an image on first use and starts a fresh process per session. |
| UX-010 | Medium; measure first | Reduce repeated validation I/O and make safe result reuse visible | REX-005 supplies result caching. Profiling and better presentation/default selection are distinct remaining opportunities. |
| UX-011 | Medium | Shorten developer feedback with dependency-aware CI and shared build caches | Existing CI is extensive. The reviewed profile workflow runs its full image matrix on every PR without path filtering. |
| UX-012 | Medium | Make save/checkpoint/reconnect and source synchronization understandable | Workspace checkpoints/recovery exist; P9, TEAM-001 and TEAM-003 plan integration. The local prototype persists files but does not resume live process memory. |

## Findings and concrete changes

### UX-001 — Finish the installed entry point

Implementation update (2027-01-01): the first installed startup slice provides
`jarvis`/`ctl start`, explicit safe context selection, owned local development
and existing Hub start/reconnect/stop, production metadata inspection, and
human/JSON output. See [Installed terminal startup](terminal-start.md) and
[its verification record](packaged-start-verification.md). Remaining client,
release-distribution and complete native/provider qualification requirements
below are not closed by the first slice.

The local `./jarvis` launcher is useful today, but a user-local symlink still
depends on a source checkout. It is fixed to development, a local Docker context,
the core/GCP runtime and a persistent Docker volume. It does not implement the
future managed `dev`/`stage`/`prod` selector or remote workspace startup.

Deliver the already-required packaged command first. A bare `jarvis` should
start the configured development target; explicit environment selection must
resolve the correct account, source/runtime, data grants and access policy.
Production remains an inspection surface. Users should not need to learn Docker,
Terraform or role-specific operator commands to begin ordinary research.

Evidence: [local launcher](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/jarvis#L69),
[production terminal requirements](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/docs/terminal-start-project-plan.md#required-production-release-command--added-2027-01-01).

### UX-002 — Replace manual configuration with guided discovery

Implementation update (2027-01-01): startup includes target-bundle setup,
private per-user/project defaults, repository project hints, explicit target
selection and validated private Hub-token login. It requires no operator `.env`
or infrastructure-admin access. Automated identity discovery/renewal and OS
keychain integration remain separate required work; the first slice uses the
existing supported Hub API-token authentication contract.

Managed workspace requests currently require an `RP_WORKSPACE_URL` and a private
`RP_WORKSPACE_TOKEN_FILE`. Declarative operator configuration requires applied
Terraform outputs, a rendered file and a pointer in `.env`. These are reasonable
operator boundaries, but they are cumbersome as a researcher's onboarding path.

Provide setup/login that discovers authorized projects/environments and approved
data profiles, stores non-secret preferences and manages credential renewal.
Keep Terraform/state and secret provisioning with operators; an ordinary user
should select an authorized profile rather than obtain infrastructure-admin
permissions. Offer an offline synthetic example that completes a real analysis.

Evidence: [workspace request setup](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/ctl/workspace.py#L20),
[configuration selection](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/docs/declarative-configuration.md#L71),
[current local database example](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/docs/getting-started.md#L65).

### UX-003 — Manage notebook/editor connections

The notebook guide instructs users to create an SSH tunnel, choose loopback
ports, open the editor URL and obtain the Marimo login token. The managed
`workspace open` command prints a Jupyter URL, rather than starting an integrated
client flow. Similar context should work across the terminal, notebook and IDE.

Deliver the planned client-open option with automatic endpoint discovery,
connection readiness, managed tunnels where needed and supported sign-in. Provide
`--no-browser`/URL output for headless users. Preserve current access checks and
avoid credentials in URLs. Show reconnect/expiry state and the selected environment.

First bounded slice: installed `jarvis --open jupyter|marimo` and the shared
`ctl start` interface reuse the selected managed Hub workspace, check owned-client
readiness and open a credential-free Hub sign-in route. `--no-browser`/`--json`
support headless use. Production editors and unsupported local targets fail
before creation; dry-run/diagnostics do not trigger lazy apps. See
[usage](terminal-start.md#open-a-managed-notebook) and
[verification](notebook-opening-verification.md). Local notebook gateways,
additional IDE adapters and AF-001's optional development Airflow remain open
and independently deliverable. This does not close the complete UX-003 matrix.

Evidence: [notebook access instructions](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/docs/notebook-workflows.md#L49),
[managed workspace open](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/ctl/workspace.py#L83).

### UX-004 — Replace receipt-path bookkeeping with a run view

The research CLI exposes status, logs and cancellation through local receipt
paths. A user must retain and repeatedly type `.research/runs/RUN_ID.json`.
Results can also be recovered from durable manifests, which is a useful
foundation for a project-centric history.

Add a permission-aware run list, short IDs, a current-project selector, a combined
watch view and links to results/reproduction. Persist the association to durable
manifests so a new device can recover it. Keep explicit confirmation/targeting
for cancellation; do not guess a run when several are active. Consolidate generic
job runs, research runs and managed-compute status behind a consistent front end
while retaining their actual backend semantics.

Evidence: [receipt-based commands](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/ctl/research/cli.py#L262),
[durable recovery guide](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/docs/research-workflow.md#L112).

### UX-005 — Simplify dashboard authoring without weakening publication controls

Authors currently supply a manifest, configuration and retention policy, then
carry release/review IDs, expected versions and fresh 32-character operation IDs
through publication/update/rollback. The caller is instructed to retain the
operation ID and reconcile after a lost response. That bookkeeping can be managed
by the client while preserving the existing review and idempotency contract.

Provide an author-facing prepare/preview/publish flow that validates configuration,
generates and persists operation IDs before network I/O, fetches the current
version, shows audience/data scope and returns the stable URL. A reconnect should
resume the same operation. A version conflict must remain explicit, not be hidden
by a new automatically generated request. Retain applicable publication review;
do not add a mandatory team research workflow.

Evidence: [current owner workflow](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/docs/dashboard-release-management.md#L10),
[publish interface](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/ctl/dashboard.py#L59).

### UX-006 — Diagnose the user's failing layer

Implementation update (2027-01-01): `ctl start --doctor` checks the selected local
or remote startup layer, with typed safe codes/repair hints and human/JSON output.
Administrative doctor interfaces remain unchanged. Additional native/backend
quota/storage failure qualification remains required.

The top-level doctor loads operator configuration and checks cloud hosts, release
evidence, logs and database compatibility. Workspace doctor retrieves workspace
status. Neither is a single local/remote startup diagnosis covering the user's
installed CLI, Docker when needed, login, project permissions, storage and
supported client. A request denied/unresolved is reported generically.

Add one user-facing diagnostic entry point with focused local/remote checks,
clear reasons and the next repair command. Separate expired login, denied
permission, stopped Docker, unavailable endpoint, missing storage and full quota.
Redact and scope all diagnostics. Show the failing stage and operation ID; keep
infrastructure-admin diagnostics available separately.

Evidence: [operator doctor](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/ctl/commands/release.py#L219),
[workspace errors and doctor](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/ctl/workspace.py#L57).

### UX-007 — Fix failure signaling and smooth CLI behavior

Implementation update (2027-01-01): the independent controller slice now
propagates child/signal/interrupt failures, checks selected local generated
configuration and projects its allowlisted runtime settings into a private
temporary file. Opt-in completion and failure/output contracts are documented in
[Controller CLI behavior](controller-cli.md). See the
[verification record](ux007-ux008-verification.md) for checks and qualification
limits. The installed startup facade now supplies a human/JSON contract under
the bounded UX-001 slice.

Original survey finding: in an isolated invocation of the real legacy shell
handler, a mocked
child exit status of 42 produced a CLI exit status of 0. `ctl shell` calls `sh`
with `check=False` and discards the return value; the logs handler follows the
same pattern by inspection. The new local launcher preserves child status.

Propagate actual exit codes in the legacy commands and test this behavior.
Also review local shell configuration forwarding: it resolves merged configuration
for image selection but passes only the root `.env` to Docker, even when that
file contains just a generated-configuration pointer. Validate and project the
intended runtime settings through the existing approved configuration contract.

Provide readable output in the new user-facing facade, explicit `--json` for
automation, consistent help and opt-in shell completion. Preserve existing
machine interfaces; the controller currently disables completion explicitly.

Evidence: [legacy local shell](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/ctl/commands/shell.py#L27),
[logs handler](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/ctl/commands/logs.py#L41),
[subprocess helper](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/ctl/commands/_util.py#L142),
[completion configuration](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/ctl/main.py#L18).

### UX-008 — Separate user onboarding from contributor/operator setup

Implementation update (2027-01-01): the README routes users, contributors and
operators to distinct paths. [Getting started](getting-started.md) runs a complete
synthetic preview with saved output and overwrite protection. The reviewed
[toolchain source](../config/toolchain.toml) generates the version table, Docker
references and applicable workflow pins; native CI checks consistency and
executes the example source, and the CPU image matrix runs it without network
access. See the [verification record](ux007-ux008-verification.md) for observed
results; adding CI coverage does not itself qualify every runner.

Original survey finding: the README and getting-started guide included a full GCP
development extra,
lint/type checks and the full test suite near the onboarding path. The contributor
guide and build-environment document specified uv 0.12.5, while the Dockerfile
and research-profile workflow used uv 0.13.4. This version inconsistency was confirmed;
it did not by itself establish a dependency-resolution failure.

Offer three clearly separate paths: use Jarvis, contribute to Jarvis, operate
Jarvis. Keep one tested end-user path from installation to a successful synthetic
result. Generate tool-version references from one reviewed source, and label
implemented versus planned commands consistently. Ensure code snippets are
exercised with their required inputs, not only checked for Markdown formatting.

Evidence: [README setup](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/README.md#L72),
[documented tool baseline](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/docs/build-environment.md#L7),
[actual image tool](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/docker/Dockerfile#L6).

### UX-009 — Optimize first use and warm reconnect

The local convenience command builds the full controlled provider/core runtime
when its image is missing. That is appropriate for a development prototype but
makes first use dependent on a local build and package/image downloads. It opens
a new container session each time; retained files are not retained Python memory.

The released command should pull a compatible approved image by digest, cache it,
show progress and reuse compatible managed workspaces. Keep refresh explicit and
retain rollback. Measure setup, first start and warm reconnect separately before
considering a new image family or changing the one-image architecture.

Evidence: [local build/start behavior](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/jarvis#L72),
[existing runtime recipe](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/docker/Dockerfile#L8).

### UX-010 — Profile repeated reads and expose result reuse

The non-temporal preparation path pins each input by reading its partition.
Evaluation reads the retained partition again. Cache lookup occurs after input
reads and validation; it therefore avoids computation on a hit but not all input
I/O. The research CLI defaults cache mode to off. These are observed code paths,
not evidence that validation is unnecessary or that it dominates every workload.

Measure bytes read, query/validation time, compute time and cache-hit latency.
Investigate trusted publication-metadata reuse, bounded streaming/chunking and
appropriate database pushdown while preserving current grants, exact snapshots,
point-in-time rules and worker validation. Make deterministic cache eligibility,
hit/miss reasons and opt-in project defaults visible. Never reuse results across
changed source/input/runtime identities or treat a cache hit as a data permission.

Evidence: [input pinning](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/jobs/common/research/runner.py#L140),
[evaluation reads](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/jobs/common/research/runner.py#L286),
[cache lookup order](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/jobs/common/research/runner.py#L356),
[cache mode default](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/ctl/research/cli.py#L231).

### UX-011 — Reduce repeated CI work with conservative dependency selection

The research-profile workflow triggers on every PR and builds nine CPU
provider/profile combinations plus one GCP GPU image. Other workflows build/test
the base/provider images again. The startup PR has 50 checks. This creates a long
feedback path even for narrowly scoped changes.

First measure queue/build/test time and cache effectiveness. Introduce a trusted
change classifier and explicit dependency map so docs-only changes can run focused
link/example/schema checks, while Dockerfile, lock, shared runtime, authorization
and workflow changes retain the required affected matrices. Share cache/artifacts
only under compatible source/image/trust identities. Keep full release and
scheduled qualification; do not replace required checks with unconditional skips.

Evidence: [profile triggers and matrix](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/.github/workflows/research-profiles.yml#L1),
[profile builds](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/.github/workflows/research-profiles.yml#L38).

### UX-012 — Explain and simplify work continuity

Managed workspace APIs expose checkpoint/recover operations, while the notebook
guide asks users to manage Git synchronization explicitly. The local convenience
volume preserves files only. Users need a clear answer to what survives shell
exit, workspace shutdown, client disconnection and machine replacement.

Show saved/checkpointed/committed state, offer explicit checkpoint/recovery and
reconnect actions, and connect the authorized repository through the planned
scoped Git/agent boundary. Detect divergent source rather than silently overwriting
it. Make notebook/IDE/terminal context and result references consistent. Keep
automatic backup separate from Git synchronization, and do not promise survival
of unsaved buffers or live interpreter state.

Evidence: [workspace checkpoint/recover](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/ctl/workspace.py#L99),
[cross-machine notebook guidance](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/docs/notebooks.md#L26),
[planned hub and harness integration](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/docs/team-research-project-plan.md#L96).

## Suggested delivery order and measurements

1. Fix failure signaling and documentation drift; provide a complete synthetic
   first-use example and consistent human-readable diagnostics.
2. Deliver the packaged startup command, setup/login/environment discovery and
   managed notebook/editor opening using the existing IDE/XPL requirements.
3. Add run history/watch/reproduction and guided dashboard operation bookkeeping,
   connected through the project hub's permission-aware references.
4. Use measured startup, input-I/O, cache and CI timings to choose efficiency work.

Track time and manual steps to first successful local and remote result, warm
reconnect time, failed-start recovery rate, number of manual tokens/paths/IDs users
must handle, cache hit/miss reason and latency, bytes read per run, and CI
queue/build/test duration. Establish baselines before setting numerical targets.
Implementation order is not a required research process; all tools remain usable
independently for individual, segregated and joint work.


## Development Airflow and scheduling — UX-003/004 amendment

The [Airflow research integration plan](airflow-research-integration-project-plan.md)
defines AF-001–006 for optional development startup, scheduling from a project,
preflight/local tests, data-readiness dependencies, an Airflow console/hub section
with protected native-UI access, and reviewed dev/stage/prod promotion. These are
required capabilities for optional use, not a prescribed research process.

Provide an optional development Airflow profile alongside the ordinary terminal
startup flow. Enabling it starts the supported local metadata database, explicit
development migrations, scheduler, DAG processor and API/UI, checks readiness
and presents the loopback UI URL. Manage only owned development services and
storage. Default terminal startup does not start the scheduler or require cloud
credentials, production secret infrastructure or a production control-plane login.
Remote development uses the authorized existing control plane where configured.

Offer guided creation and manual triggering/scheduling of supported script and
notebook-derived research jobs using the existing dispatch/run/verify contracts.
The first local example must use approved synthetic inputs and succeed without
calling a cloud batch service. Reuse the notebook's shared versioned Python logic;
for any advertised direct notebook runner, explicitly qualify its Jupyter/Marimo
format, parameters, execution isolation, timeout and artifact contract. Do not
claim that a notebook editor or nbclient test supplies a scheduler integration.

Validate schedules/time zones, logical run dates, source/runtime/input identities,
output verification, retries, cancellation, concurrency and idempotency. Default
to paused schedules/no historical catch-up until enabled explicitly. Present run
status, logs and results through UX-004. Stop/restart cleans up only owned dev
services and preserves declared work. Production DAG changes keep their existing
review, immutable-release and access boundaries.

Evidence: [existing script DAG](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/dags/daily_pnl.py),
[dispatch/verify contract](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/dags/_common.py),
[current Airflow service definition](https://github.com/qtrpartners/jarvis/blob/75c9b5c8d28db9deec2b74ead94156dc102ec607/compose/control.yml).

## Delivery ownership, dependencies and technical verification

The [Tailscale access plan](tailscale-access-project-plan.md), TS-001–006, is an
optional supported backend within UX-001/002/003/006/009/012, IDE-004/005 and the
existing XPL/TEAM identity/lifecycle controls. It adds explicit transport selection,
private tailnet/Serve routing, scoped connection diagnostics and measured native
reconnect/revocation/recovery. Network membership does not supply project/data/app
rights; Funnel is excluded from private research access. No user must adopt
Tailscale to use another qualified access path. Support remains planned until
its declared native boundaries pass; these subitems do not renumber UX-001–012.

[PERF-001–009](performance-efficiency-project-plan.md) adds the nine concrete
performance deliverables to UX-009/010/011 and the existing Airflow/research
contracts: non-blocking waits, end-to-end streaming, query/index tuning, reusable
intermediates, parameter sweeps, request coalescing, placement/sizing, bounded
warm execution and stage-level regression budgets. Existing primitives remain
credited once. Establish PERF-009 baselines before claiming gains; numerical
correctness, current permissions, exact source/input/runtime identities and
accounting/recovery cannot be weakened for speed. Work remains planned, not measured.

All UX work items are required and planned. Existing JPR/REX/DASH/IDE/XPL/TEAM
implementation remains credited once; UX work integrates or improves those
features rather than starting alternate identity, workspace or publication systems.
Platform/product coordinates the workstream. Assign named implementers and
technical reviewers before each slice. Phase numbers are not a required serial
implementation order or a prescribed order of use by researchers.

| ID | Accountable owner / dependencies | Required deliverable and technical evidence |
|---|---|---|
| UX-001 | Developer experience + workspace / IDE-001/003/004, XPL-002/003/006 | Deliver the installed production `jarvis`/explicit `ctl start` interface and dev/stage/prod selection defined in the terminal plan. Verify installation and start outside the source tree, unambiguous safe defaults, current grants, correct environment/runtime, reconnect and the production inspection boundary. The local Bash prototype does not close this item. |
| UX-002 | Identity/security + developer experience / UX-001 context, TEAM-005, native data grants | Guided setup/login/profile discovery and credential renewal using authorized sources. Verify new/expired/revoked identities, denied/ambiguous project access, headless mode, private credential storage and an offline synthetic example. Ordinary researchers need no Terraform-state or infrastructure-admin access. |
| UX-003 | Workspace/runtime + developer experience / IDE-003/005, XPL-006, existing Airflow/run contracts | Managed Jupyter/Marimo/IDE opening and an optional development Airflow profile with a supported local script/research scheduling path. Verify readiness, supported clients and declared formats, loopback/gateway access, sign-in, reconnect, ports, shutdown and the development scheduling amendment. No credentials in shared URLs; terminal-only use remains available. |
| UX-004 | Research/runtime + product / IDE-002, existing durable run receipts/manifests, TEAM-001 | Permission-aware run list/watch/status/log/cancel/result/reproduce by project and stable/short ID. Verify bounded queries, ambiguous-ID denial, durable recovery on another client, lost-submission reconciliation, explicit cancellation and consistent native job/research/scheduler identity. Never blindly resubmit an unresolved provider operation. |
| UX-005 | Research publication + product / DASH-002–005, current review/audience/data controls | Guided dashboard prepare/preview/publish/update/rollback with persisted operation IDs, discovered current versions and stable URL output. Verify retry after lost response, stale-version conflict, current exact review and audience, denied users, rollback and unpublish. Preserve backend idempotency and required publication authority. |
| UX-006 | Developer experience + operations / XPL-002, workspace/run native diagnostics | One user-facing local/remote diagnosis with scoped failure codes and concrete next steps. Verify missing/stopped Docker, expired login, missing mount/image, wrong target, denied grant, full quota and unavailable endpoint. Diagnostics are read-only by default, redacted and distinct from administrative repair actions. |
| UX-007 | CLI/platform / current controller and private configuration helpers | Fix legacy shell/log child exit propagation; verify approved runtime configuration projection for local shell. Add consistent help, safe errors, human output, explicit structured output and optional completion in the user facade without silently breaking existing machine interfaces. Test nonzero child status, Ctrl+C, malformed input, redaction, stale/generated configuration and shell argument boundaries. |
| UX-008 | Developer experience + documentation/release / UX-001/002, reviewed toolchain/lock | Publish distinct user/contributor/operator paths, one tested synthetic first-result example and one reviewed source for documented tool versions. Verify copied examples on the supported native matrix and enforce consistency between docs, installers, Docker and applicable workflows. Keep actual implementation, qualification and planned commands distinguishable. |
| UX-009 | Runtime/release + workspace operations / signed image/profile release and IDE/XPL lifecycle | Pull/verify compatible immutable release images, cache locally and resume compatible managed workspaces with progress and explicit refresh/rollback. Measure first setup, first start, warm reconnect and failure cleanup separately. Verify offline/cache miss, wrong image/platform, source changes and interrupted pull/creation without silent fallback or lost saved work. |
| UX-010 | Research/data performance owner / REX-005 cache, native contracts and point-in-time controls | Instrument input bytes/read/query/validation/compute time and cache eligibility/hit/miss reason. Record representative baselines and an explicit decision on measured bottlenecks, then implement justified bounded I/O/result-reuse improvements. Verify exact input/source/runtime identity, current grants, correction/revocation and cache-vs-uncached equivalence. Do not weaken mandatory validation or promise unmeasured speedups. |
| UX-011 | Release engineering / trusted workflow/dependency inventory and current required checks | Measure CI queue/build/test/cache cost; implement a reviewed conservative change/dependency classifier and compatible shared caches/artifacts. Verify docs-only, shared-runtime, lock, Docker, workflow and authorization-change cases, and retain complete required release/scheduled qualification. Skips must not masquerade as native evidence or let an affected change bypass a required check. |
| UX-012 | Workspace/source + operations / native checkpoint/recovery, P9, TEAM-001/003 | Expose saved/checkpointed/committed state and explicit reconnect/checkpoint/recovery/source-sync actions across terminal/notebook/IDE. Verify shutdown/replacement and cross-device recovery, current grants, conflicts, retained run references and ownership. Do not overwrite divergent source, copy another user's credentials or promise unsaved/live-memory survival. |

### Priority and dependency sequence

Begin with the UX-007 failure/configuration issues and UX-008 documentation
consistency, then UX-001/002/006 setup/context/diagnostics and UX-003 client/local
scheduling integration. UX-004/005/012 build on existing run/publication/source
contracts. UX-009 can share packaging/image/lifecycle work. Start measurements
for UX-010/011 early; apply measured changes after their authority and dependency
contracts are reviewed. Hub frontend completion and full expanded provider parity
are not prerequisites for shipping a qualified terminal-first development slice.

### Verification, operation and scope

Use independent native capability/API/client tests and fault fixtures, not a
mandatory end-to-end team research script. Missing runners or observations remain
unknown. Qualify each exposed OS/provider boundary through the existing support
matrices. New generic diagnostics/hub UX must preserve the underlying current
object grants, immutable evidence, approved model-data disclosure, independent
release authority and production restrictions. Studies, protocols, method reviews
and subscriptions remain optional tools; no team acceptance gate or pilot duration
is added.

Approve numeric budgets before claiming startup/reconnect/CI or data-path
improvements, using declared hardware, image/source identity, data/load windows
and versioned fixtures. Record timings, safe error codes and stable operation
IDs without logging credentials, raw data, documents or unrestricted user output.
Preserve current retention and explicitly authorized evaluation-metadata workflows;
do not infer missing labels, splits, probabilities or source identities.

Each implementation slice records the objective/invariants, blocking technical
rubric, fixture identity, maximum iteration/time/compute spend and rollback point.
Stop on unauthorized disclosure, privilege expansion, data/source loss or unsafe
cleanup. Reassess after three evidence-changing correction passes or one engineering
day; do not weaken a check to declare success. Rollback disables the new facade
or admission path while preserving compatible existing commands, current grants,
retained work and durable operation histories. Duplicate/replayed operations must
remain idempotent after recovery.

No aggregate remaining-effort or delivery-date estimate is established here.
Re-estimate incremental UX work after interface/authentication, local Airflow and
performance/CI dependency spikes. Count existing IDE/XPL/TEAM/DASH/REX foundations
once; do not add unpriced UX work to stale historical planning totals and present
the result as a current forecast. No cloud provisioning, paid execution or external
messaging is authorized by adding these requirements.

The production-project-template guidance at
`c5b331b82355a6dca150f0b1730e9f0cd6133361` informs the objective/constraints,
small delivery slices, threat/authority boundaries, bounded verification and
release-readiness requirements. Existing Jarvis release and recovery policy
remains authoritative. P12 completion requires the declared UX deliverables,
measured efficiency decisions and supported-boundary technical evidence; local
prototype success or old component receipts alone cannot close it.
