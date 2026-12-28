# REX-008 integrated acceptance

Owner amendment — December 28, 2026: [both mandatory five-day pilots withdrawn](pilot-requirement-removal-2026-12-28.md).
JPR-030 and DASH-006 require technical qualification and explicit owner acceptance,
with no mandatory duration or dated observation calendar. Earlier pilot scheduling
references below are historical; cleanup, retention and technical targets remain.

Status: in progress; no integrated or provider acceptance claimed.
Authority: P8.8 and the [required research delivery plan](required-research-delivery-plan.md).
Implementation: Codex under Joshua Myers's task authorization, 2026-12-27.
Baseline: PR #154 at `ac67ff476803ae92e5f91294a2182754878fb412`, stacked
on main's dashboard requirement. PR #154 is not merged at this checkpoint.

Use the production project template's agentic verification, threat model,
telemetry review and PostgreSQL readiness guides. The goal is an actual joined
research journey, with matching identities across systems and after loss of the
submitting workspace. Component tests alone cannot close this milestone.

## Scope and blocking rubric

| Gate | Required evidence |
|---|---|
| Project/notebooks/batch | Fresh generated project, both maintained notebook formats and independent worker execute the same function against approved database pins; code/lock/input/parameter/result identities agree |
| Catalog/tracking/lineage | Exact run manifest resolves through catalog, named MLflow run retains matching manifest/metrics/input IDs, real durable lineage survives a sink outage and replays without duplicate edges |
| Publication/cache/retention | Independent exact review, immutable HTML/PDF, cache hit and explicit bypass, correction invalidation, original pin reproducibility, legal hold and independently verified recovery |
| Tenancy/collaboration | Two real individually authenticated users, authorized shared document, reconnect/revoke and source recovery under provider-native identity/storage/network controls |
| Native resources | CPU/high-memory/accelerator lifecycles, locked qualified images, idle/TTL, native grants, unchanged retained charges and cleanup in each declared provider |
| Storage | AWS baked AMI/EFS multi-host allow/deny, alarm delivery and independent restore; equivalent provider storage/missing-mount/recovery evidence |
| Dashboard prerequisite | REX-009 DASH-001–006, including real direct/group viewers, source-policy and membership revoke, update/rollback/host recovery, technical staging qualification and named owner acceptance without a mandatory duration |
| Final acceptance | GCP first, then independent AWS and Azure native acceptance; real source/model owner approvals and required operating records; update provider maturity only with accountable acceptance |

## Trust and evidence

Trust protected schema owners, accepted images and deployment controllers. Treat
browser traffic, notebook/source inputs, requests, restored records and receipt
files as untrusted. The database remains the native authority for grants, immutable
publications, concurrency and retention. Neither an agent's report nor a Boolean
in a receipt supplies owner approval or proves a provider event happened.

Fixture evidence contains controlled counts, hashes, scope, failures and cleanup.
Do not retain rows, arbitrary notebook output, credentials, unrestricted logs or
personal browser state. Development runs must say `native_postgresql_local`, never
cloud/provider acceptance. Do not infer missing measurements or successful pilot
days. Frozen JPR-030 pilot images/configuration, existing hosts and original grants,
charges and acceptance records remain unchanged.

## Budget and stopping rules

The user corrected the new authorization to **USD 25 total**, superseding USD 425.
This is one combined ceiling across GCP, AWS, Azure, failures and cleanup; prior
REX-003 authorization does not add another allowance. No paid resource has been
started for this task. Keep at least USD 5 available for cleanup; perform costed,
reviewable planning before any paid run and stop if a conservative remaining upper
bound cannot fit. Existing estate costs are not silently described as free.

Use at most three evidence-changing correction passes per coherent slice before
reassessing scope or authority. Stop on cross-user disclosure, ambiguous grant
ownership, stale-source resurrection, recovery mismatch, unbounded resources or
unsupported billing assumptions. Human review and source/security/operations
acceptance are separate from the implementer's tests. No merge, production
promotion, prerequisite waiver or provider-maturity change is authorized by an
engineering receipt.

## Readiness checkpoint — 2026-12-27

- GCP `qtr-jarvis-stage`: read-only access succeeds; existing control, feed,
  notebook and tracking VMs and three SQL instances are present. They are not
  task-owned disposable resources.
- AWS `jarvis-stage-operator` and `jarvis-stage`: browser-assisted CLI renewal
  completed and native STS readbacks succeeded. Original hosts remain stopped;
  human operator authentication does not qualify runtime workload identity.
- Azure: scoped CLI renewal completed and actual ARM readbacks succeeded with
  security defaults unchanged. Native expanded workloads remain unqualified.
- Joshua Myers owns synthetic research/security/data/operations review and
  approved DASH-001's design and numeric targets in ADR 0004. On December 28,
  he approved December 28–31, 2026 and January 4, 2027 for the separate dashboard
  pilot. Full regional cost upper bounds and exact deployment qualification
  remain pending before launch.
- REX-009 has a partial native release/gateway/data implementation. The
  two-viewer Linux slice passes at `1552d41`; full lifecycle/load/recovery and
  remaining integration/client/provider evidence and owner acceptance remain blocking. The current
  [checkpoint](research-integrated-acceptance-status-2026-12-27.md) separates proof
  by source/image revision and lists remaining gates.
- The owner withdrew both mandatory five-day pilots on December 28. JPR-030 and
  DASH-006 retain their separate technical qualification and owner decisions;
  neither depends on dated observations or a replacement minimum duration.

Before paid provider qualification, qualify a joined synthetic
PostgreSQL journey through real maintained functions, isolated notebook interpreters,
independent worker, catalog, authenticated lineage HTTP/SQL, publication/cache and
workspace-loss reproduction. Retain that narrower result honestly. Build no new
credential, market-file, vendor API or alternate runtime path to bypass a gate.

## Engineering reassessment

The initial three passes found and corrected the generated native notebook's
sample-specific assertions, an incorrect test expectation about the precedence of
permanent retention versus a legal hold, and a receipt field named `files` rather
than the actual `source_files`. The third pass reached and passed the full joined
journey through workspace/output loss and recomputation, then failed while writing
that aggregate receipt. One bounded follow-up verifies that receipt correction;
no application threshold or authorization rule is weakened.

The browser-assisted CLI renewal completed afterward: AWS STS and Azure ARM
readbacks now succeed. Both AWS profile checks identify the configured human
operator; runtime workload identities are not accepted from that fact. Existing
AWS control/notebook/feed hosts remain stopped. Azure has its existing private
network, registry, storage, vault and managed job environment. These inventories
are readiness observations, not native expanded research acceptance.

Joshua Myers subsequently accepted the research/security/data/operations review
assignments and the synthetic design and numeric targets in the
[dashboard boundary ADR](adr/0004-live-dashboard-boundaries.md). Those approvals
do not supply actual measurements, pilot observations, real source disclosure or
final provider acceptance. Both the earlier frozen-image run-mode prototype and
the narrower two-human Hub gateway slice pass; full dashboard service acceptance
remains open.
