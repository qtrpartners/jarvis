# Integrated team research delivery plan

Status: required, planned; added 2026-12-29. This plan adds requirements, not an
implemented portal, agent connection, identity integration or production service.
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

General-purpose SaaS connectors, a replacement issue tracker or Git host,
unrestricted web crawling, autonomous production promotion, hostile-code hosting,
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

Study versions bind question, hypothesis, declared assumptions, accountable owner,
evaluation protocol and evidence links. Supported lifecycle states include draft,
in review, accepted, rejected, inconclusive, superseded and archived. Findings
include negative results, limitations and review rationale. Changing accepted
evidence creates a new version; an input correction or revoked approval can mark
a finding stale without rewriting the historical record. Source code, signatures,
grants, experiment metrics and methodological conclusions remain distinct facts.

Apply existing native identities, least-privilege database roles, publication
retention/holds and owner-approved export/disclosure rules. Document content,
annotations and search metadata need explicit classifications and retention too.
No document/model workflow bypasses the database-only market-input boundary.
Treat retrieved documents, comments and tool responses as untrusted content;
they cannot grant permissions, change governance or authorize tool execution.

## Ordered deliverables and blocking acceptance

All statuses below are **planned**. Estimates are incremental person-hours for
implementation, focused qualification, documentation and the joined P11 scenario;
they are not observed durations or committed dates.

| ID / prerequisites | Accountable owner and smallest deliverable | Blocking acceptance | Hours |
|---|---|---|---:|
| TEAM-001 / existing P8 object/identity APIs; P9 environment/run contract for editor launch | Platform/product: project registry, permission-aware project hub and cross-object search; published API schemas and supported client contract | Alice finds authorized source, data, runs, reports and dashboards from one project; Bob sees only granted objects; a third user learns no restricted title/snippet/count. Open uses the exact object version/environment. Authority outage, stale index, deletion/revoke, pagination and complete index rebuild/restore preserve those rules. All joined P11 journeys below pass before hub completion. | 100–160 |
| TEAM-002 / TEAM-001 project/reference contract, REX-005 provenance/retention | Research/platform: versioned question/hypothesis/protocol/findings/decision records and lifecycle transitions | Record accepted, negative and inconclusive findings with exact run/input/source evidence. Stale/concurrent updates fail; accepted history is immutable; source correction marks affected findings stale. A reviewer can reproduce the linked result after author workspace loss without substituting new inputs. | 60–100 |
| TEAM-003 / TEAM-001/002 context; REX-006 identity, P9 run/editor contracts | Agent/workspace + security: supported harness connection, notebook/file/execution adapters, scoped Git/GitHub broker and one qualified reference harness | An individually authorized harness selects the exact project/environment/runtime, edits reviewed development source, controls the selected Jupyter or Marimo session, runs tests/durable research and opens an allowed branch/PR. Wrong-user/kernel/project/environment/repository, expired/revoked scope, unapproved disclosure and production arbitrary-write/run requests fail. Concurrent human edits use revision checks; notebook/run disconnect and token revocation recover safely. No controller/model/GitHub secret enters notebook source, browser URLs or unrelated kernels. | 120–200 |
| TEAM-004 / TEAM-001/002, existing publication review | Research/product: version-bound artifact comments, annotations, mentions, review requests and resolution | Two users discuss a specific chart/run/report/dashboard version; each annotation retains source anchor and attribution. Updates show an explicit old-version anchor or stale link. Unauthorized mention, forged attribution, XSS/unsafe links, private attachment and revoked-user reads are denied. Closing a discussion never supplies publication or method approval. | 60–100 |
| TEAM-005 / TEAM-001; REX-006 and P9 identity/resource controls | Identity/security + operations: controlled project onboarding, access-request routing, approved directory/group synchronization, offboarding and ownership transfer | A new member requests scoped project/dataset/compute access, receives only owner-approved entitlements and can inspect request/denial status. Group removal disables applicable sessions, queued deliveries and new access within an accepted bound. Ownership/backup transfer, owner departure, stale directory data, sync outage, duplicate requests and expired grants leave recoverable explicit states without self-approval or privilege expansion. | 80–140 |
| TEAM-006 / TEAM-001; REX-004/005 data/disclosure/retention controls | Research knowledge + data/security: authorized document/paper/note library, versioned extraction, search and citations | Ingest only authorized uploads/connected sources; retain original/version/hash, extraction status and citation anchors. Find an authorized passage and resolve it to the exact original after restore. Scanned/malformed files fail explicitly; restricted originals, snippets, embeddings if used, caches and citations obey current grants. A revoked user cannot retrieve content through search, an agent or background indexing. | 80–140 |
| TEAM-007 / TEAM-002/004/005/006/008 event producers; existing audit | Product/operations: opt-in subscriptions, in-app inbox, bounded delivery outbox and configurable approved channel adapters | Run completion, review request, dataset correction, stale finding and dashboard release events reach only subscribed, currently authorized recipients. Recheck scope at enqueue and delivery; deduplicate retries, preserve causal version and handle revoked/group-changed users, outage/replay, unsubscribe, rate limits and retention. No sensitive title/body in an unauthorized external notification; research messages do not activate deferred infrastructure paging. | 40–70 |
| TEAM-008 / TEAM-002/004 and existing run/point-in-time/publication contracts | Research/method owner: versioned evaluation protocols, baselines, sensitivity/comparison records and independent method-review gates | Declare protocol/version and metrics before the designated evaluation, bind approved dataset/window/seed/runtime identities, compare baseline and sensitivity cases, and retain negative/inconclusive decisions. Protocol changes require a new version; missing input/evaluation metadata fails explicitly. Input correctness or report approval alone cannot mark a study method-accepted. A separately authorized reviewer records the decision and limitations against the exact evidence. | 60–100 |

### Delivery sequence

Start with a thin TEAM-001 project/identity/reference API and TEAM-002 record.
Use an existing approved synthetic notebook/run/report to demonstrate the hub;
do not build every frontend before proving authority and reference integrity.
Then qualify TEAM-003's external harness connection while TEAM-004/005 extend
review and membership. TEAM-006 and TEAM-008 can proceed after their contracts;
TEAM-007 integrates their emitted events. Complete the joined scenario after all
eight capabilities, P9 launch/run behavior and applicable P10 clients are qualified.

The first three capabilities are the initial product priority, not an exemption
for the remaining five. P11 foundations may start alongside P8–P10; final release
cannot claim full team-platform completion before their dependencies pass.
Preserve JPR, REX, DASH, IDE and XPL IDs and their historical evidence scope.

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

## Joined team acceptance scenario

1. Alice creates a project and question, records assumptions, declares the first
   evaluation protocol and links approved literature/data versions. An unrelated
   user cannot discover restricted metadata.
2. She opens the selected Jupyter/Marimo/IDE workspace from the hub, connects the
   approved harness under scoped authority and commits reviewed source. The
   harness runs tests and submits a durable study; closing the client preserves
   the run and its accountable identity/cost record.
3. Alice records a positive and a negative/inconclusive finding with exact
   manifests, baseline/sensitivity evidence and documented limitations. An
   independent reviewer annotates one artifact version and records a method
   decision. Report/dashboard publication still needs its own applicable review.
4. Bob discovers the project, requests approved access, receives the allowed
   dataset/compute roles and reproduces the designated finding from retained
   source/runtime/input identities. He continues on his own workspace/branch;
   no author credential or private home is copied. Run, document and dashboard
   references remain inspectable in the same project.
5. A dataset correction marks dependent current findings stale, retains original
   evidence and queues one subscribed notification. Remove Bob's group access
   before delivery; neither the message nor cached search/agent result may leak
   the protected object. A remaining authorized member continues working.
6. Revoke an agent connection, attempt an unauthorized repository/production
   operation and simulate directory/index/delivery failure. Each fails within its
   declared bound, leaves auditable status and cannot broaden authority.
7. Transfer ownership, remove the former owner, lose an owned workspace and
   restore project/study/document/comment/event metadata plus source references
   from backup. Rebuild the index under current grants. Reproduce the retained
   result; restore must not resurrect revoked access or deliver stale private mail.

Repeat the exposed flows against each declared client/provider boundary using
existing P8–P10 fixtures and operating records where applicable. Run native
authority/browser/adapter and fault tests for P11's changed surfaces rather than
claiming coverage from old component receipts. First integration target is GCP;
AWS/Azure capability claims require the relevant native controls. Shared base
provider/tenancy/IDE implementation remains counted once.

## Threat, operations and verification contract

| Failure or abuse | Required prevention/detection/response evidence |
|---|---|
| Search, comments or notifications disclose a revoked object | Current per-object authority on all derived surfaces, index/cache/outbox invalidation, native deny tests and bounded revocation telemetry |
| Agent spoofs project/user or uses content as instructions | Bound capabilities and trusted context, input/revision validation, untrusted-content fixtures, repository/production negatives and independently enforced tool budgets |
| Self-service request or directory sync grants excessive access | Owner-controlled approvals, stable issuer/subject/group mapping, least-privilege native provisioning, reconciliation and stale/outage denial |
| Evidence/protocol changes rewrite an accepted finding | Immutable versions, expected-version transitions, exact evidence linkage, separate reviewer authority and explicit supersession/staleness |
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
| Method-review rubric, accepted-state transitions, comparison/statistical requirements and reviewer independence | Research/method owner / before TEAM-002/008 implementation |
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
