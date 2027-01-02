# Required research delivery plan

Owner amendment — December 28, 2026: [both mandatory five-day pilots withdrawn](pilot-requirement-removal-2026-12-28.md).
JPR-030 and DASH-006 require technical qualification and explicit owner acceptance,
with no mandatory duration or dated observation calendar. Earlier pilot scheduling
references below are historical; cleanup, retention and technical targets remain.

Status: mandatory scope, implementation in progress; updated 2027-01-02. The
[production plan](../PRODUCTION_PLAN.md) is the delivery authority. This document
maps research items 1–19 to P8 acceptance and the eight flexible research additions
(items 20–27) to P11 / TEAM-001–008. TEAM-001's first slice is in progress;
TEAM-002 is implemented locally pending review/deployed qualification;
TEAM-003 is in progress; TEAM-004–008 remain required and planned;
see the [team research delivery plan](team-research-project-plan.md).
P11 capabilities are independently usable for individual, segregated or joint
work. Their technical verification does not impose a team acceptance scenario,
research sequence, required study record or method-review process.
Existing P5.8 functionality retains its local completion status; mandatory scope
does not itself establish a new implementation, cloud receipt or production gate.

## Complete scope and acceptance

The platform maintainer coordinates delivery. Owners below are accountable roles;
record named implementers and reviewers before each work item begins. Each row
requires source/image/configuration identity and an acceptance evidence reference.

| Section 12 item | Work item / owner | Remaining deliverable and acceptance |
|---|---|---|
| 1. Reproducible notebooks | REX-008 / research | Reuse P5.8 Jupytext/hygiene/clean-kernel checks. Qualify maintained notebooks in the native cloud workflow; add format-specific Marimo validation under REX-001. |
| 2. Run manifests | REX-008 / runtime | Reuse schema-v1 manifests; verify every source, lock, image, database snapshot, parameter and result reference resolves after workspace replacement. |
| 3. Project template | REX-008 / research | Reuse `ctl research init`; include Jupyter and native Marimo templates and require a fresh project to pass the declared CI path. |
| 4. Notebook-to-batch | REX-008 / runtime | Qualify submit/status/log/cancel/result in native cloud; terminate the client, reconnect and recover the durable run/manifest. Reuse the same run record in IDE-002. |
| 5. Dataset catalog | REX-002 / data | Extend P5.8 discovery with searchable ownership, schema, licensing, quality, freshness and immutable snapshot identity; resolve a report/experiment back to its approved database source. GCP staging service/component engineering is [qualified](tracking-lineage-acceptance-2026-12-26.md); integrated P8/production acceptance remains separate. |
| 6. Point-in-time safeguards | REX-008 / data + model owner | JPR-023 is [implemented and synthetic-fixture qualified](point-in-time-qualification-2026-12-26.md): immutable corrections, source-owned session/timezone semantics, explicit actions and historical universes; future-data, survivorship, tampering and cross-environment rejection pass with SQLite/native PostgreSQL, both notebooks and detached batch. Bind real source-owner approvals and repeat integrated provider acceptance under P8.8. |
| 7. Shared-storage operations | REX-008 / operations | Finish native AWS JPR-017 AMI/EFS sharing, allow/deny, alarm and restore proof; qualify equivalent provider storage and missing-mount denial. A shared working filesystem does not replace database inputs or individual access boundaries. |
| 8. Experiment tracking | REX-002 / platform + research | Operate authenticated MLflow with a separate metadata database, artifact storage, environment policy and retention. Restore an experiment plus its artifacts and verify the result/input/run identities. GCP staging service/component engineering is [qualified](tracking-lineage-acceptance-2026-12-26.md); integrated P8/production acceptance remains separate. |
| 9. Automatic lineage | REX-002 / runtime + data | Emit OpenLineage from Airflow and the harness and connect source → dataset → run → result/report/experiment. During sink failure, preserve bounded durable delivery/reconciliation without invalidating publication; verify replay has no duplicate logical edges. GCP staging service/component engineering is [qualified](tracking-lineage-acceptance-2026-12-26.md); integrated P8/production acceptance remains separate. |
| 10. Controlled profiles | REX-003 / runtime | Publish locked `core`, `quant`, `ml`, `gpu` variants from one versioned image recipe/lock contract, identified by accepted digests. Record driver/hardware compatibility, ownership and support windows; reproduce designated results in each relevant profile. [GCP staging engineering qualified](research-profiles-qualification-2026-12-27.md) for all four; expanded provider/integrated acceptance remains REX-008. |
| 11. Interactive resources | REX-003 / platform | Qualify CPU, high-memory and at least one accelerator class in each provider's declared implementation. Enforce native resource sizing, shared admission, per-user cost attribution, idle shutdown and absolute TTL; reject unqualified requests. [GCP staging engineering qualified](research-profiles-qualification-2026-12-27.md) on CPU/high-memory/L4 with retained charges and cleanup; AWS/Azure native expansion remains REX-008, GPU v1 rejects them. |
| 12. Research observability | REX-004 / operations | [GCP staging component engineering qualified](research-governance-qualification-2026-12-27.md): native scoped status/use and corrected lifetime-priced cost evidence, **0.6071% against the unchanged 10% gate**. Original failed counter comparisons remain retained and unqualified; no missing units are inferred. Unknown/stale states remain explicit. Provider invoices and expanded native/integrated acceptance remain separate. |
| 13. Data guardrails | REX-004 / security + data | [Native GCP synthetic access/recovery checks pass](research-governance-qualification-2026-12-27.md): distinct cloud/SQL identities, classified queries/exports, exact approvals, native read-only grants, denied identities/environments/bulk, real IAM negatives, revocation/session termination and 36-record row-free audit restore. REX-004 component engineering is complete; production/source-owner acceptance remains separate. |
| 14. Executable reports | REX-005 / research | [Native PostgreSQL component qualified](research-publication-qualification-2026-12-27.md): configurable immutable HTML/PDF, required author/independent reviewer/time/code/image/runtime/run/snapshot provenance, approved downloads and byte-identical workspace-loss recovery. Owner rollout and integrated provider acceptance remain separate. |
| 15. Result caching | REX-005 / runtime + data | [Native component qualified](research-publication-qualification-2026-12-27.md): deterministic keys, hit/miss/refresh/conflict/concurrency, real correction invalidation, source tampering/current access, explicit bypass and nondeterminism. Source revalidation and canonical numeric cache access use approved databases. |
| 16. Retention | REX-005 / operations + data | [Native component qualified](research-publication-qualification-2026-12-27.md): owner-approved scratch/active/published/regulated policies, native expiry, legal holds and reference closure, revoked access, independently verified restore before purge, stale review-backup denial and minimized tombstones. Production periods/backup operations require owner decisions. |
| 17. Per-user tenancy | REX-006 / workspace + security | [Managed Linux component qualified](research-tenancy-qualification-2026-12-27.md): real individual logins and kernels, separate native UIDs/SQL identities/home/scratch, native quotas, peer denial, explicit source grants, revocation, restart/idle/TTL and verified source recovery. Both PostgreSQL versions pass 36 cases; the full suite passes 1,072. Production cloud IAM/storage rollout and integrated acceptance remain REX-008. |
| 18. Real-time collaboration | REX-007 / workspace + research | [Managed Linux component qualified](research-collaboration-qualification-2026-12-27.md): two individually authenticated browser clients edit one maintained CRDT notebook, reconcile offline edits, retain authoritative immutable source, revoke a connected collaborator and restore into a new generation with stale-client denial. Shared rooms are edit-only; recovered source executes in a private kernel. PostgreSQL 16/17 each pass 26 cases; full suite passes 1,098. Production/provider integration remains REX-008. |
| 19. Live Marimo dashboards | REX-009 / workspace + research + security/data + operations | Required, in progress: deliver [DASH-001–006](marimo-dashboard-project-plan.md). Merged PR #156 implements native publication/release/group/gateway/data control after explicitly approved prerequisite #154; its 46/46 premerge checks and five fixed-host/private-TLS ten-viewer batches pass; [approved deployment and recovery qualification](dashboard-gcp-qualification-2026-12-28.md) retain passed human integration/provider recovery, approved #157 CI correction and passing full observer qualification, with normal CI/release, remaining technical/client/provider and owner gates still required; [retained proof and open gates](research-integrated-acceptance-status-2026-12-27.md) separate that scope from service acceptance. Reviewed immutable `marimo run` apps require stable authenticated HTTPS URLs, direct-user/group grants, current membership and revocation, approved read-only disclosure, isolated viewer state, bounded quotas/costs, update/unpublish/rollback and host-loss recovery. Require technical staging qualification, explicit owner acceptance and REX-008 native provider acceptance; both mandatory five-day pilots were withdrawn on December 28. |
| 20. Unified project hub/search | TEAM-001 / platform + product | In progress: [opt-in hub](project-hub.md) adds persisted metadata/grants, dataset/personal checkpoint search, own workspace state/latest checkpoint/notebook handoff, exact dashboard releases/native viewer, shared-notebook snapshots/inert source opening, retained source commits, reviewed run/report references with exact HTML/PDF, explicitly registered completed-run manifests, installed setup context and bounded cross-Hub discovery. Next: source review and deployed login/proxy/supported-client/full backup-restore qualification on the user's existing development/staging Hub (URL/access pending). Native authority, confidentiality and explicit unavailability remain required. |
| 21. Research lifecycle | TEAM-002 / research + platform | Implemented locally: [optional versioned records](research-records.md) with question/hypothesis/protocol/findings/decisions, configurable typed fields (including assumptions), templates/statuses, immutable history, conflict/idempotency protection, native current project/record/source checks and exact evidence. Hub/API/CLI and complete study restore are locally verified; source review and deployed qualification remain. No study required for notebook/run use. |
| 22. Agent-harness connection | TEAM-003 / agent/workspace + security/data | In progress: [synthetic inspection slice](agent-connection.md), selected Codex 0.180.0 / stdio adapter 1.0.0, exact workspace/source/evidence and expiring grants with local revocation/disclosure verification. [Revision-checked editing](agent-editing.md) adds exact human approval, conditional saves, checkpoint/receipt retention and fenced recovery. [Bounded dedicated-kernel execution](agent-kernel.md) adds exact human approval, current source/authority checks, output-free receipts and scoped cancellation. [Durable-run submission](agent-runs.md) adds exact requests, pinned GCP profiles, current input/disclosure checks and non-replaying provider readback with synthetic qualification. [Scoped repository/draft-PR integration](agent-repository.md) adds exact source-only exports, current native/GitHub rights, fixed operation branches and human-only non-replaying readback. The reference sequence is implemented locally with synthetic fixtures; deployed client qualification and independent operating approval remain. Selected Mos proposal requirements now belong here. |
| 23. Artifact discussions/review | TEAM-004 / research + product | Required, planned: attributed comments, annotations, mentions, review requests and resolutions bound to exact artifact versions. Test stale anchors, malicious content, forbidden/private attachments and revoked-user reads; discussion resolution never supplies method or publication approval. |
| 24. Self-service team/access lifecycle | TEAM-005 / identity/security + operations | Required, planned: accountable access-request routing, approved directory/group reconciliation, onboarding/offboarding and ownership transfer over existing native grants. Test stale/outage/duplicate/expired grants, removal during use and queued delivery, owner departure and denial of self-approval/privilege expansion. |
| 25. Research document library | TEAM-006 / research knowledge + data/security | Required, planned: authorized uploads/connected sources, immutable original/extraction versions, search and resolvable citations. Test malformed/scanned document handling, size/work limits, unauthorized originals/snippets/derived indexes/agent retrieval and citation recovery after restore. No source licensing or market-data-input bypass. |
| 26. Research subscriptions | TEAM-007 / product + operations | Required, planned: opt-in in-app inbox and approved delivery adapters for run/review/correction/stale-finding/dashboard events. Current scope at enqueue and delivery, deduplication, bounded retry/replay, unsubscribe and retention pass; revoked recipients receive no protected content. Infrastructure paging deferrals remain unchanged. |
| 27. Optional methodology/review tools | TEAM-008 / research + platform | Required capability, planned: support optional versioned protocols, baselines, metrics, sensitivity/comparison evidence and review decisions linked to evidence. Teams choose timing, fields and review policies; verify version/reference integrity and optional use. No team method-acceptance gate; missing metadata remains explicit. |
| Marimo alongside Jupyter | REX-001 / runtime + workspace | Deliver all JPR-024–030 gates from the [Marimo plan](marimo-project-plan.md), including frozen provider images, authenticated browser interaction, shared-code correctness, supervision, release/rollback and saved-source replacement/restore. |

## Dependency order

1. Complete the remaining data-source, identity, network, backup and operating
   foundations from P5/P6. Existing P7 engineering may proceed in parallel under
   the current provider maturity rules.
2. Start the Marimo runtime qualification and tracking/catalog/lineage work using
   existing P5.8 fixtures and manifests. Reuse dataset contracts and resource
   admission. P8 alone adds no direct vendor or market-file input path. The required
   [P13 connector and ingestion plan](connectors-ingestion-project-plan.md) separately
   qualifies direct vendor API/SDK/bulk/stream and warehouse inputs with the same
   entitlement, dataset, point-in-time, lineage and resource controls. Its shared
   SaaS layer and named warehouse adapters are additional completion gates;
   existing P8 evidence does not qualify them.
3. Qualify image/resource profiles and extend governance/report/cache/retention
   controls. Qualify an accelerator backend explicitly because existing CPU batch
   support does not establish GPU compatibility.
4. Build individual identity/storage provisioning once for REX-006 and IDE-004.
   Qualify isolated notebook sessions before enabling collaboration or exposing
   additional browser IDE backends. REX-009 reuses that identity/isolation plus
   REX-001/003/004/005 runtime, admission, governance and publication contracts;
   it does not depend on completed REX-007 or P9. Qualify its separate run-mode
   gateway, group authority, data policy and viewer isolation before rollout.
5. Run the integrated research acceptance workflow in GCP, then qualify AWS and
   Azure independently, including the dashboard publish/view/revoke/recovery journey.
   REX-008 exit depends on REX-009 despite its later number. Update the provider
   capability matrix with actual receipts.
6. Start TEAM-001's thin project/reference/authority API and TEAM-002 lifecycle
   with existing qualified fixtures. Prioritize TEAM-003's scoped harness/broker
   connection, while TEAM-004/005 add review and access lifecycle. Deliver the
   library and optional method tools, integrating event producers independently.
   P11 foundations may proceed alongside P8–P10; technical integrations reuse
   their qualified editor/run/client controls. This is an engineering sequence,
   not a required order of use by researchers.

P8 is a logical workstream; numbering does not require all AWS/Azure base parity
to finish before GCP research implementation. P9 consumes the same identity,
workspace, image, database and durable-run contracts. Its browser gateway adds
session/HTTP/WebSocket controls; notebook browser access alone is insufficient.
P11 expands the product workflow over those controls. Its new metadata/search,
agent and self-service surfaces require their own authority/fault tests; existing
P8/P9 component receipts cannot substitute for P11 technical verification.

## Runtime and deployment rules

The shared-image rule means one pinned runtime artifact for a chosen provider and
profile across notebook, batch, CLI and IDE roles. Profile variants must be built
from the same controlled recipe/release family; a GPU profile cannot silently
change an already accepted CPU deployment or install dependencies at startup.
Tracking and lineage services may require their own separately pinned service
images and metadata databases; they do not become alternative job interpreters.

Per-user tenancy and collaboration are mandatory. The old single-user Marimo
pilot is an incremental implementation step, with no shared-host tenancy claim.
Live dashboard publication is also mandatory and remains a separate REX-009
service: a private editor URL, source-sharing grant or immutable report cannot
establish dashboard view authority. The stable URL contains no bearer grant;
current individual/group access and approved app data disclosure are both required.
Build-time inclusion and eventual live qualification are required even where
deployment flags keep a service disabled until its rollout gate passes.

P11 is also mandatory for full team-platform completion. A project hub or agent
connection uses current native object grants and approved disclosures, not an
alternate permission system. Rebuildable indexes/caches and delivery queues must
respect revocation. Versioned studies, discussions, documents and method reviews
reuse existing provenance/retention; the complete agent/GitHub connection remains
planned until its actual supported adapter matrix passes.

## Integrated exit scenario

A new research project starts from the maintained template. Two individually
authenticated users collaborate on an authorized Jupyter document; the same pure
functions run in Jupyter, Marimo and batch. Approved database snapshots, calendar/
correction semantics, code/profile digests and parameters identify the input plan.
Track the run in MLflow, connect its OpenLineage graph, expose its status/cost,
publish HTML/PDF, and demonstrate deterministic cache reuse and correction bypass.

Publish the reviewed native Marimo app at its stable URL, approve one direct-user
and one group audience grant and stop the author's private workspace. Two
authorized viewers change widgets independently; an ungranted third user is
denied. Show actual input revision/freshness, remove a group member during live
use, verify denial/connection closure and confirm the other viewer continues.
Update the app without silently changing an existing session, roll back under
current grants, replace the app host/restore its registry and verify the same URL
and exact retained release. Unpublish denies access and releases owned resources.

Destroy the submitting workspace, restore saved source, recover the durable run,
and reproduce the designated values and provenance. Exercise expiry, a denied
dataset/export, collaborator revocation, tracking/lineage interruption and retained
artifact recovery. Native resource checks include CPU, high-memory and accelerator
profiles. Complete provider-specific acceptance and the required operating review;
isolated component receipts do not substitute for this integrated scenario.

P11 has no additional team acceptance scenario. Its eight capabilities remain
required deliverables, with independent technical checks for permissions,
revocation, version/reference integrity and recovery across exposed integrations.
Users may omit studies, protocols, reviews and subscriptions while using
notebooks, IDEs, runs and dashboards. See the
[flexible capability plan](team-research-project-plan.md).

P12 / UX-001–012 adds the required cross-cutting
[usability/efficiency workstream](usability-efficiency-project-plan.md), including
[AF-001–006](airflow-research-integration-project-plan.md) for optional development
scheduling and the Airflow console/hub section. Reuse existing P8–P11 contracts
and native evidence once; qualify changed interfaces and supported boundaries.
These do not renumber items 1–27 or impose a required team research sequence.

The dashboard addition is estimated at 120–200 incremental engineering hours.
Already completed P5.8 implementation, shared foundations, base provider parity
and expanded provider qualification are not charged twice. The production table
explicitly retains its earlier planning baseline rather than claiming a fresh
estimate of components completed since December 24. The
[IDE survey](ide-integration-project-plan.md) records earlier unmerged
Mos/GitHub-broker proposals. The selected connection/broker requirements are now
required as TEAM-003; other older proposal scope is not adopted. P11 adds
600–1,010 incremental engineering hours (720–1,220 with rounded 20% allowance),
with shared P8–P10 foundations counted once. Neither this addition nor the old
table is a refreshed estimate of all project work remaining.
