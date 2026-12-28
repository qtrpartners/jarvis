# REX-008 preparation checkpoint — 2026-12-27

Status: **incomplete**. No provider maturity, integrated acceptance, dashboard
pilot day or final owner approval is established by this checkpoint.

The [verification plan](research-integrated-acceptance-plan.md) follows the
production project's verification-loop, threat-model, telemetry and PostgreSQL
readiness guides. The [budget envelope](research-integrated-staging-budget.md)
records the corrected USD 25 combined ceiling. Joshua Myers is the named
research/security/data/operations reviewer for synthetic staging and explicitly
approved the synthetic dashboard design and numeric targets in
[ADR 0004](adr/0004-live-dashboard-boundaries.md). Actual pilot dates and regional
cost upper bounds still require approval before launch; qualification and final
acceptance remain separate decisions.

## Delivered engineering

A joined native PostgreSQL journey now executes the generated Jupyter and Marimo
notebooks and independent research worker against the same approved synthetic
input publications. It compares results and catalog/manifest/lineage input
identities, interrupts the actual loopback lineage HTTP sink, replays into the
maintained PostgreSQL graph without duplicate edges, proves cache hit/bypass and
correction invalidation, obtains independent report review and tests peer denial
and legal hold. After deleting both project and local output tree, immutable
native database publications recover byte-identical HTML/PDF and recompute the
original pinned result despite a later source correction.

The journey found a real template defect: the generated Marimo notebook asserted
the sample SQLite fixture's exact mean/count, rejecting legitimate native data.
Those assertions now remain only in the generated synthetic tests. The notebook
uses the same maintained function as Jupyter and batch for the approved source.

The [controlled journey receipt](evidence/research/rex008-preparation-2026-12-27/joined-journey.json)
and [validation manifest](evidence/research/rex008-preparation-2026-12-27/validation.json)
record the narrower scope, hashes, counts and remaining gates. The joined case
passes; the local regression passes **1,099 tests with 17 skips**, Ruff passes and
mypy passes over 128 source files. [Native workflow 52191165659](https://github.com/qtrpartners/jarvis/actions/runs/52191165659)
passes the joined case on both PostgreSQL 16 (21.908 seconds) and 17 (28.819 seconds)
with zero skips/failures/errors. Its actual shared-image run-mode widget prototype
passes in 16.863 seconds. Two separate nonroot, read-only, CPU/memory/PID-bounded
containers require authentication, exchange actual WebSocket frames and maintain
independent widget values without an editor. No owned container remains, and the
token is absent from backend logs. The [controlled prototype receipt](evidence/research/rex008-preparation-2026-12-27/run-mode-prototype.json)
records the exact image/source/lock. This is an API/isolation prototype, not an
implemented individually authenticated shared dashboard gateway. It is skipped
on the local macOS host.

GCP inventory, renewed AWS STS and Azure ARM access were checked read-only.
Browser login alone initially left CLI sessions expired; the correct CLI flows
were completed without weakening Azure security defaults. Original AWS hosts
remain stopped. No new paid cloud resource, production migration, accepted image
change or frozen-pilot mutation was performed.

## Blocking exit gates

REX-008 explicitly depends on REX-009 despite its later number. The exact-image run-mode prototype passes. DASH-001 has owner-approved synthetic design and targets; actual shared-service
qualification remains required. DASH-002–005 now have an implementation slice
for immutable native releases/reviews, owner-controlled direct/group authority,
individually bound Hub routes and managed run-mode backends with governed pinned
queries. Local negative/native authority tests pass, but the Linux shared-service
slice is not yet qualified. Readiness-before-activation, full query/use audit qualification,
third-user/peer abuse, load/timeout/failure and independent service recovery still
require implementation or qualification.
DASH-006 requires five real working-day observations and accountable acceptance.
There are no dashboard pilot observations at this checkpoint. The separate
JPR-030 editor pilot cannot supply them.

Expanded native GCP, AWS and Azure journeys, managed accelerators, AWS baked
AMI/EFS multi-host allow/deny/alarm/restore, equivalent provider operations,
MLflow/run/result linkage after replacement and real source/model approvals
remain open. Local/CI component evidence and authenticated account inventories
cannot substitute for these gates. No missing measurement, pilot day or approval
is inferred. PR #154's collaboration prerequisite still requires human merge.

The task-owned local PostgreSQL fixture was removed at the initial checkpoint,
then recreated for the new native dashboard checks and removed again after
the clean-head regression with zero client connections. Both pre-existing
PostgreSQL containers remain running and healthy; the
[cleanup receipt](evidence/research/rex008-preparation-2026-12-27/local-cleanup-current.json)
records that narrower action. The initial evidence head is
`de11763400ce29f42ce48b4add8de9cd38860151`; its CI merge revision was
`1e170e1106017843379d14c124e671d30457c2de`. That historical proof is not evidence
for later implementation changes.

## Synthetic design implementation checkpoint

The approved design preserves the existing prohibition on shared workspace SQL
credentials: viewers receive distinct app-scoped read-only identities with exact
native binding hashes. Source/image/profile/inputs/audience/parameters/disclosure
are sealed in an immutable app release, with a separate native reviewer. Group
membership remains owner-controlled; current data-policy, user and app release
checks bind every authorized running session. Widget queries use explicit cache
bypass, immutable input pins and one bounded in-flight query per viewer.

The focused local dashboard/publication/workspace regression passed **98 tests,
2 platform skips**; Ruff and mypy over **141 source files** passed. These counts
are engineering checks, not measured shared-service acceptance. A new Linux job
must produce the source manifest using the actual frozen image before testing
the actual Hub/two-browser dashboard journey. It cannot relabel a host-only
fixture manifest as native image proof. No new cloud resource has been launched.

Joined qualification exposed concurrent Hub stop/reconciliation cleanup of the
same session. Commit `2768ac4` serializes that cleanup through a native advisory
lock and finalizes terminal state after ledger/credential cleanup. Its
[Linux tenancy workflow](https://github.com/qtrpartners/jarvis/actions/runs/52197529115)
passes, including both native PostgreSQL versions. The collaboration manual-save
entry point now uses the maintained debounced-save barrier. The fixture
acknowledges only the exact expected deliberate-offline HTTP transport dialog;
other dialogs remain fatal. The corrected
[Linux collaboration workflow](https://github.com/qtrpartners/jarvis/actions/runs/52199396534)
passes actual reconnect/snapshot/revocation/recovery and both PostgreSQL versions.
Current-head CI and human review remain required before merge.


The broader local regression passed **1,124 tests, 19 skips**. A concurrent focused
run collided with the disposable fixture's table-reset setup; it was rerun
sequentially and passed **24 dashboard/native-boundary cases**. These are local
engineering checks, not provider acceptance.

The first actual-image dashboard job passed its native source worker but failed
to reach the browser widget. That shared-service slice remains unqualified. The
next correction pass preserves a CSP form target restricted to the bound app
origin, reports only bounded HTTP/CSP/session categories, moves watchdog-marker
updates to the root controller and records native viewer/release query events
using the backend's private credential. Browser query-event forgery is denied.
The total query deadline includes authorization; native release checks reject
workspace leases broader than their exact reviewed release.


The clean `03e76b8` local regression passed **1,125 tests, 19 skips** in
284.90 seconds. Its second actual-image dashboard run still returned denied
required requests, with zero owned containers/networks/home images after cleanup.
The pinned frontend's stream contract accepts a `file` key; the initial gateway
rejected that key even when it named the exact immutable entrypoint. The third
pass validates only that exact sealed file identifier and continues rejecting
foreign files, aliases, duplicate selectors and URL tokens. Nineteen focused
negative route/origin/parameter/file-key checks pass. Native browser proof is
still required; no authorization threshold is relaxed. Bounded denial diagnostics
now fail early enough to preserve the live backend's error context for review.


After the third failed shared-service pass, the slice was reassessed before
another correction: 26 denied requests were outside the initial static route
categories, and no widget readiness was established. Inspection of the exact
installed frontend showed it awaits a successful `/health` probe before opening
the interactive session. The gateway rejected that required probe. A bounded
follow-up permits only protected GET/HEAD health reads, retaining all native
viewer/release/session checks. It also removes the Marimo editor-status route
from the viewer allowlist. This is a pinned-contract correction, not a permission
or 120-second readiness waiver. Native confirmation remains required.


The health-contract follow-up removed the 26 HTTP denials, but widget readiness
still failed. It retained zero owned containers/networks/homes. Reassessment now
narrows the unresolved gate to session negotiation/application initialization:
record WebSocket path shapes and frame/error counts without payloads, and static
boundary stage/error/status metadata without freeform request, row, token or
exception text. Authentication and route decisions remain unchanged by this
instrumentation. Twenty focused negative/sanitization checks cover this boundary;
actual browser readiness and integrated/provider acceptance remain open.


The session diagnostic observed eleven `/dashboard/ws` connections closing
without receiving frames; no payloads were retained. The next correction waits
for JupyterHub's supervised startup/proxy future: its maintained spawn call may
return early at `slow_spawn_timeout`, which is insufficient readiness for the
viewer redirect. A final current-grant check follows the full startup wait.
Two focused asynchronous cases prove no early URL and denial when a grant is
revoked during startup; all 22 targeted boundary/slow-start cases and mypy pass.
The browser fixture now matches actual URL paths rather than dashboard text in
an OAuth/pending query. Bounded upstream close-code snapshots preserve diagnosis
before idle expiry. Native confirmation still governs the service gate.


The pinned backend's `WebSocketOriginMiddleware` rejects the public browser origin
when the proxy's upstream host is loopback unless that exact public origin is
configured. Three actual maintained-middleware cases reproduce the default
rejection, accept the exact trusted app origin and reject a foreign origin.
The launcher now derives only that origin from the trusted Hub environment and
passes it explicitly to Marimo; wildcards, userinfo and query grants are rejected.
The gateway retains its independent origin/current-authority checks and the
backend still requires its private bearer token. Native wire confirmation is
still required; these focused cases do not establish provider acceptance.


[Native workflow 52207125926](https://github.com/qtrpartners/jarvis/actions/runs/52207125926)
now reaches two individually authenticated managed viewers, actual governed
pinned-input queries and independent widgets. Cold readiness is 26.814 and
27.128 seconds, within the unchanged 120-second bound; 60 WebSocket frames are
observed. The case stops at the generic-proxy denial assertion: the disabled
extension has no registered route and correctly returns 404. Its expectation is
now specifically 404; registered kernel/source/execute routes still require 403.
No successful response or permission expansion is accepted. The rest of the case,
including native query-audit forgery denial and measured live group revocation,
remains unqualified until the whole native case passes. Cleanup again leaves
zero owned containers, networks and home images.
