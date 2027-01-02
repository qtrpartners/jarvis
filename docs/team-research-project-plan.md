# Integrated team research delivery plan

Status: required; TEAM-001/002 scoped source merged in PR #203 (2027-01-02),
with deployed qualification pending; TEAM-003 in progress;
TEAM-004–008 planned.
The [first project-hub slice](project-hub.md) adds an opt-in persisted project
registry, authenticated read-only Hub/API, native dataset/personal checkpoint
search and CLI. The [run/report extension](team001-run-report-verification.md)
adds completed runs represented by retained published reports, exact related
references and verified HTML/PDF opening with native publication rights.
The [workspace extension](team001-workspace-verification.md) adds the current
user's private workspace, recorded session state, latest checkpoint availability
and guarded handoff to the existing notebook entrypoint.
The [dashboard extension](team001-dashboard-verification.md) adds exact active
release/deployment references, approved disclosure and guarded native viewer
opening with fresh native audience/data checks and session-specific runtime paths.
The [document/source extension](team001-document-source-verification.md) adds
native shared-notebook snapshots/inert source opening and retained source commit
references with exact verified run/report context.
The [installed context extension](team001-context-verification.md) reuses approved
setup targets and saved logins for project commands and bounded per-Hub discovery.
The [completed-run extension](team001-run-history-verification.md) adds explicit
verified manifest registration, native retained history and exact related reports
without requiring report publication. [Deployed qualification](team001-staging-qualification.md)
is next on the selected existing development/staging Hub; URL/test access are pending.
TEAM-001 deployed qualification remains in progress. The scoped implementation
is merged in [PR #203](https://github.com/qtrpartners/jarvis/pull/203).
The original plan was added 2026-12-29.
The [versioned research records](research-records.md) implement TEAM-002's optional
Hub/API/CLI lifecycle: immutable revisions and schema versions, optimistic edits,
private/selective/project sharing, native current permissions, exact guarded
evidence links and publication-compatible retention/complete study recovery.
See the [local verification record](team002-verification.md). Source merged in
PR #203; matching staging/client/full-environment recovery checks remain operating gates;
TEAM-001 qualification is not a prerequisite for local TEAM-002 development.
The [agent inspection slice](agent-connection.md) implements an opt-in synthetic-only
Codex 0.180.0 / stdio adapter 1.0.0 connection with exact retained source/evidence,
expiring grants and current native permission/disclosure checks. Its [verification
record](team003-verification.md) bounds inspection results. The [editing slice](agent-editing.md)
adds exact human approval, conditional source saves, retained checkpoints/receipts
and non-replaying recovery. [Bounded kernel execution](agent-kernel.md) adds
separate exact human approval for one designated dedicated synthetic kernel,
current source/authority checks, output-free receipts and scoped cancellation.
[Durable-run submission](agent-runs.md) adds exact approved requests, native
input/disclosure checks, pinned explicit GCP profiles, non-replaying provider
submission and human-only exact execution readback. Its provider qualification is
synthetic only. The [scoped repository broker](agent-repository.md) adds exact
source-only exports, protected App/repository/path scope, separate human approval,
new operation branches and draft PRs, with no replay of uncertain effects.
The reference capability sequence is implemented locally; live provider,
supported-client and deployed operating qualification remain.
Authority: P11 / TEAM-001–008 and section 12 items 20–27 of the
[production plan](../PRODUCTION_PLAN.md), mapped in the
[research delivery matrix](required-research-delivery-plan.md).
Baseline: main at `b27290f1f72a8fc8d67265fe7f82706b4f1682e2`.

The platform/product maintainer coordinates delivery. Research owns the study
workflow and methodology; identity/security and data owners accept authority and
disclosure; operations accepts lifecycle, capacity and recovery. Assign named
implementers and reviewers before each milestone. Existing notebook, dashboard,
provider and production acceptance records retain their stated scope. The
[five-day pilot withdrawal](pilot-requirement-removal-2026-12-28.md) remains in
force; this plan introduces no replacement duration or observation calendar.

## Outcome and scope

Design for individual, segregated and joint work. Users can adopt each capability
independently through the UI, API or supported agent tools. There is no prescribed
team journey, minimum participant count, research sequence or team acceptance
gate. Questions, protocols, discussions and method reviews are optional tools;
using notebooks, IDEs, runs or dashboards does not require creating these records.
Teams may configure their own templates, statuses and review policies. Keep
authorization, data integrity and operational safeguards at the platform boundary.

A team member can discover a project, understand its research question, obtain
approved access, inspect the evidence, reproduce a finding and continue the work.
The same project context connects notebooks, IDEs, an approved agent harness,
Git/GitHub, governed data, runs, documents, reports and dashboards. The user can
tell which environment, source/input version and permissions apply at every step.

Existing P8 supplies reproducible computation, manifests, catalog/lineage,
tracking, publications, tenancy and collaboration. P9 supplies environment/run
contracts and editor access; P10 qualifies clients and platforms. P11 adds the
project/research product workflow over these authorities. A new console cannot
replace their grants or establish their operating acceptance by displaying them.

Initial scope includes a web/API project hub, versioned study records, one
qualified reference agent harness plus documented adapters, artifact discussions,
controlled self-service access, an authorized document library, in-app research
notifications and versioned methodology reviews. Choose actual client/protocol,
identity-provider and document-processing versions in implementation ADRs.
Additional delivery channels/harnesses require their own supported matrix.

Reusable SaaS connectors and direct vendor/warehouse ingestion are required in
the separate [P13 connector and ingestion plan](connectors-ingestion-project-plan.md),
added 2027-01-01. P11 reuses its connection/authentication/runtime infrastructure
for TEAM-003/006/007 while retaining each feature's action and disclosure authority.
P13 does not require completion of the hub UI before backend ingestion delivery.

A replacement issue tracker or Git host, unrestricted web crawling,
autonomous production promotion, hostile-code hosting,
and redesign of domain models are outside this scope. Reuse the selected
primitives first; a separate search/vector/workflow platform needs a measured
capacity or capability justification. No external message, paid resource,
account provisioning or model-data disclosure is authorized by this plan edit.

## Common project and authority contract

Use a stable project ID with owner/backup owner, team, environment boundaries,
approved repository, policies and resource budget. Reuse existing native project,
principal and environment bindings. Register immutable references to source
commits, notebook/checkpoint versions, dataset publications, run/MLflow/lineage
IDs, report/dashboard releases, document versions and methodology reviews.
Display unresolved, stale and unavailable references explicitly rather than
inventing a completed run or substituting a current dataset.

The original system remains authoritative for each referenced object. A hub index
is a rebuildable projection, not an alternate data or permission store. Define
versioned API schemas and expected-version/idempotency contracts for mutations;
frontends and agent adapters use the same reviewed control API. Search must check
current object authority at query and open/download time. Restricted titles,
snippets, counts, autocomplete, citations, exports and cached previews must not
leak through an unfiltered index. Revocation invalidates derived access; downloaded
copies cannot be recalled. Cross-environment links open the appropriate fixed
origin/profile, never reuse a live kernel or credential across environments.

Study records can link questions, hypotheses, assumptions, protocols and evidence
as needed. Offer configurable fields, lifecycle states and templates, with optional
examples such as draft, in review, accepted, inconclusive and archived. Support
negative results and limitations without requiring a particular conclusion or
review sequence. Preserve version history and evidence references; expose stale
references after source corrections. Method-review decisions are recorded only
when requested under a team's chosen policy. Source code, signatures, grants,
experiment metrics and methodological conclusions remain distinct facts.

Apply existing native identities, least-privilege database roles, publication
retention/holds and owner-approved export/disclosure rules. Document content,
annotations and search metadata need explicit classifications and retention too.
No document/model workflow bypasses approved source entitlements and governed
dataset publication. The P13 scope amendment permits direct vendor and warehouse
ingestion only through its qualified connector paths; current database-only code
and existing acceptance remain unchanged until those paths qualify.
Treat retrieved documents, comments and tool responses as untrusted content;
they cannot grant permissions, change governance or authorize tool execution.

## Planned capabilities and dependencies

TEAM-001/002 scoped source is **merged**, with deployed acceptance pending.
TEAM-001 operating qualification and TEAM-003 are **in progress**;
TEAM-004–008 remain **planned**.
The [verification record](team001-project-hub-verification.md) bounds the first
slice and its evidence. Estimates are incremental person-hours for
implementation, technical verification and documentation;
they are not observed durations or committed dates.

| ID / technical prerequisites | Accountable owner and deliverable | Hours |
|---|---|---:|
| TEAM-001 / existing P8 object/identity APIs; P9 environment/run contract for editor launch | In progress — platform/product: registry, guarded hub/API/CLI, dataset/personal checkpoint references, own workspace state/checkpoint/notebook handoff, exact dashboard releases/native viewer, shared-notebook snapshots/inert source opening, retained source commits, reviewed runs/reports with exact HTML/PDF, explicitly registered completed-run manifests, installed setup context and bounded cross-Hub discovery. Remaining: source review and deployed login/proxy/supported-client/full backup-restore qualification on the user's existing development/staging Hub (URL/access pending). | 100–160 |
| TEAM-002 / TEAM-001 project/reference contract, REX-005 provenance/retention | Implemented locally: [optional versioned research records](research-records.md), configurable fields/templates/statuses, exact evidence, current permissions, conflict/idempotency protection and complete study restore. Source review/deployed acceptance pending; estimate is original scope, not remaining hours. | 60–100 |
| TEAM-003 / TEAM-001 context; REX-006 identity, P9 run/editor contracts | In progress — agent/workspace + security: [inspection](agent-connection.md), [revision-checked editing](agent-editing.md), [bounded kernel execution](agent-kernel.md), [durable submission](agent-runs.md) and [scoped repository/draft-PR broker](agent-repository.md) implemented locally with synthetic-only reference policies; source CI/review and live/deployed qualification remain; study records are optional context | 120–200 |
| TEAM-004 / TEAM-001 object references and existing artifact APIs | Research/product: optional version-bound comments, annotations, mentions, review requests and resolution on artifacts; no study record required | 60–100 |
| TEAM-005 / TEAM-001; REX-006 and P9 identity/resource controls | Identity/security + operations: controlled project onboarding, access-request routing, approved directory/group synchronization, offboarding and ownership transfer | 80–140 |
| TEAM-006 / TEAM-001; REX-004/005 data/disclosure/retention controls | Research knowledge + data/security: authorized document/paper/note library, versioned extraction, search and citations, usable independently of studies or reviews | 80–140 |
| TEAM-007 / existing audit and enabled event producers | Product/operations: opt-in subscriptions, in-app inbox, bounded delivery outbox and configurable approved channel adapters; integrate each producer independently | 40–70 |
| TEAM-008 / versioned evidence/run references; TEAM-002/004 integration where used | Research/method owner: optional versioned evaluation protocols, baselines, sensitivity/comparison records and configurable method-review tools | 60–100 |

### Delivery sequence

Start with a thin TEAM-001 project/identity/reference API and TEAM-002 record.
Use an existing approved synthetic notebook/run/report to demonstrate the hub;
do not build every frontend before proving authority and reference integrity.
Then qualify TEAM-003's external harness connection while TEAM-004/005 extend
review and membership. TEAM-006 and TEAM-008 can proceed after their contracts;
TEAM-007 integrates each available event producer independently. These are
engineering dependencies, not a required order of use by researchers.

The first three capabilities are the initial product priority, not an exemption
for the remaining five. P11 foundations may start alongside P8–P10; final release
cannot claim full team-platform completion before their dependencies pass.
Preserve JPR, REX, DASH, IDE and XPL IDs and their historical evidence scope.

The next TEAM-001 slices, after the owned-workspace milestone, are:

1. Dashboard release references with current viewer and data-disclosure checks.
2. Document and repository references.
3. Installed `jarvis setup` context integration.
4. Broader run history and cross-Hub discovery.
5. Deployed login/proxy, supported-client and backup/restore qualification.

## Agent connection boundary

TEAM-003 promotes the selected notebook-authoring and scoped GitHub-broker
requirements from the [Mos/IDE survey](ide-integration-project-plan.md) into required
Jarvis scope. It does not adopt that entire older draft or claim any Mos-side
implementation. Before work begins, name the reference harness/client, its owner,
version, local/remote placement and any cross-repository deliverables. Ship a
versioned adapter contract and qualification matrix; harness-specific setup must
not be an undocumented operator workaround.

The connection binds a human principal, project, environment, workspace/session,
source revision, runtime/profile and expiring capability set. Separate inspect,
edit, interactive execute, durable-run and repository/PR actions. Tokens are
delivered through approved private files/brokers; workspaces inherit no unrelated
GitHub, model-provider or cloud credential. Add explicit lifecycle status,
reconnect/refresh, revoke and diagnostics, without credentials or unrestricted
notebook output in operational logs.

Jupyter and Marimo adapters may target their selected live session but do not
share interpreter memory. Human/agent saves require observed revision checks,
conflict reporting and recovery. IDE integration uses the same project context
and source contract, not another untracked checkout. An agent may propose a Git
branch/PR only in its allowed repository; approvals, merge, release and cloud
promotion remain separate authority. Production retains P9's inspection and
registered-approved-run restrictions.

Choose an approved model endpoint and permitted source/output disclosure before
granting an agent data access. Sending a query result or document to a model is
a disclosure action, including through prompts, tool outputs or memory plugins.
Qualify model egress, bounded tool/compute budgets, untrusted-content handling
and safe cancellation with synthetic data first. No implicit conversation-memory
ingestion, broad credential forwarding or automatic model-side training is part
of linking the environment.

## Technical verification

Verify capabilities independently and at their API/adapter boundaries. Cover
individual use, selectively shared resources and joint use without requiring a
specific participant count or end-to-end team script. Check that users can omit
study records, reviews and subscriptions while using notebooks, IDEs and runs.
Configuration changes must preserve existing records and version references.

Verify current object permissions, revocation, conflict handling, document/citation
integrity, bounded queues/retries and backup/index recovery. Exercise expired or
wrong-scope agent credentials, malformed documents, unsafe annotations, directory
outages and notification replay. Restore must preserve current grants, version
history and delivery idempotency. These are technical platform checks, not
requirements for a team's research process or approval of its conclusions.

Use existing P8–P10 fixtures where applicable and qualify changed client/provider
surfaces directly. First integration target is GCP; AWS/Azure capability claims
require the relevant native controls. Shared provider/tenancy/IDE implementation
remains counted once.

## Threat, operations and verification contract

| Failure or abuse | Required prevention/detection/response evidence |
|---|---|
| Search, comments or notifications disclose a revoked object | Current per-object authority on all derived surfaces, index/cache/outbox invalidation, native deny tests and bounded revocation telemetry |
| Agent spoofs project/user or uses content as instructions | Bound capabilities and trusted context, input/revision validation, untrusted-content fixtures, repository/production negatives and independently enforced tool budgets |
| Self-service request or directory sync grants excessive access | Owner-controlled approvals, stable issuer/subject/group mapping, least-privilege native provisioning, reconciliation and stale/outage denial |
| Evidence/protocol changes silently overwrite history | Immutable versions, expected-version updates, preserved evidence links and explicit supersession/staleness; review rules apply only where configured |
| Document processing or event/index workers exhaust resources | File/page/size/parser/queue limits, isolated processing, cancellation/deadlines, admission/backpressure, retained failure status and measured cleanup |
| Backup replay revives access or duplicate messages | Current-authority reconciliation before serving, retained generations/idempotency, held publication closure, controlled index rebuild and delivery replay tests |

Before extended implementation, record objective/invariants, blocking rubric,
fixture/source identity, maximum iteration/time/compute spend and rollback point.
Each correction pass must add evidence. Stop immediately on unauthorized disclosure,
privilege expansion, source/evidence loss, ambiguous destructive action or unresolved
cleanup. Reassess after three evidence-changing passes or one engineering day;
do not relax a gate to pass. Use task-owned synthetic native fixtures and applicable
frozen lint/type/test/image gates, then controlled staging and named owner review.

Telemetry records stable project/object/version/actor IDs, operations, outcomes,
safe error codes and timings. Do not put source bodies, query rows, documents,
comments, prompts/transcripts or unrestricted tool responses into operational
telemetry or sampling artifacts. Store authorized product content only under its
approved classification/retention contract. Study/evaluation metadata is declared
by its owner; never infer missing labels, splits or probabilities. Any access to
protected evaluation stores needs its applicable explicitly authorized workflow.

Set numeric budgets before qualification for search/index freshness, active
revocation, project/API latency, document limits, notification delay/retries,
capacity/cost, availability and RPO/RTO. Measure each against a declared fixture
and load window; missing observations remain unknown. Require deployment and
rollback runbooks, current support matrices and accountable operations ownership.
An unavailable hub/index must not corrupt an existing durable run/publication.
Rollback disables new mutations/admission while preserving retained records and
restores compatible service/schema projections under current authority.

## Open decisions, estimates and guidance

| Decision | Owner / deadline |
|---|---|
| Project/study reference schemas, API/SSO integration, authoritative metadata versus rebuildable index | Platform/product + security / TEAM-001 foundation exit |
| Configurable study fields/statuses, optional method-review templates and extension API | Research/platform owner / TEAM-002/008 design; teams choose their own use and policies |
| Reference harness, adapters/transport, model-data policy, broker authority and cross-repo ownership | Agent/workspace + security/data / before TEAM-003 implementation |
| Directory/group authority, supported sync protocol, request delegation and ownership-transfer rules | Identity/security + operations / before TEAM-005 implementation |
| Authorized document sources, parser/OCR versions, citation anchors, retention and optional semantic retrieval | Research knowledge + data/security / before TEAM-006 implementation |
| Event schemas, opt-in delivery channels, disclosure minimization and numeric delivery/recovery budgets | Product + operations/security / before TEAM-007 implementation |

TEAM-001–008 sum to **600–1,010 incremental engineering hours**, or approximately
**720–1,220** with a rounded 20% planning allowance. This assumes one qualified
reference harness and directory integration, a bounded document-processing path,
in-app notifications plus a selected channel adapter, and reuse of P8–P10 native
identity/runtime/provider foundations. Bespoke additional harnesses, source
acquisition, domain-model redesign and external research systems need separate
estimation. Re-estimate after the initial schema/identity/agent ADRs. These are
planning ranges, not a refreshed estimate of all Jarvis work remaining; do not
add them to the stale historical P0–P10 table and call that a current total.

The production-project-template guidance at
`c5b331b82355a6dca150f0b1730e9f0cd6133361` informs this plan's outcome/constraints,
small reversible slices, [threat model](https://github.com/joshuamyers22/production-project-template/blob/c5b331b82355a6dca150f0b1730e9f0cd6133361/templates/THREAT_MODEL.md),
[verification rubric](https://github.com/joshuamyers22/production-project-template/blob/c5b331b82355a6dca150f0b1730e9f0cd6133361/templates/AGENTIC_VERIFICATION_LOOP.md)
and [release readiness](https://github.com/joshuamyers22/production-project-template/blob/c5b331b82355a6dca150f0b1730e9f0cd6133361/checklists/RELEASE_READINESS.md).
Existing Jarvis release, governance and recovery policy remains authoritative.
