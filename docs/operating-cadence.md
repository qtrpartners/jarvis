# Operating cadence

P6.7 establishes the repository operating policy, recurring UTC calendar and
review records. It does not claim that reviews have occurred, create external
calendar events/notifications, assign an unattended on-call rotation or close
Phase 6 live acceptance. Critical paging selection and live routing tests remain
deferred at the user's request. GCP is the first production provider; AWS/Azure
must qualify independently under Phase 7.

The versioned [cadence contract](../config/operations/operating-cadence.v1.json)
and [importable calendar](../config/operations/operating-cadence.ics) take effect
2026-12-22 UTC. Calendar entries are tentative review blocks with no attendees or
alarms; their end times are evidence deadlines, not permission to run a drill or
production change. Import into an approved team calendar only after assigning the
accepted operator and backup. No external calendar was modified here.

## Accountability and activation

The accountable maintainer/release manager is `joshuamyers22`, as recorded in the
[release policy](release-policy.md). Role aliases below need named responders and
accepted backups in the private roster. The maintainer arranges those assignments;
this policy does not invent delegated authority or confirm human availability.
An unassigned review is pending, never healthy/completed. Before the first weekly
review, record accepted owners/backups, evidence-store access, actual environment
scope, next review times and the open live-gate register.

The platform owner maintains the private operating ledger. Each routine has one
accepted owner even when several reviewers contribute. The data product owner
validates data/source completeness; the research owner validates reproducibility
and attribution; recovery and release owners accept their own technical gates.
Review sign-off is separate from the protected production change approval. A
single maintainer must retain the explicit delegation/reviewer requirements in
the release policy; a calendar invitation or self-authored review is no bypass.

## Fixed UTC schedule

| Routine | Deadline | First deadline | Responsible role |
| --- | --- | --- | --- |
| Daily health/coverage | Every calendar day, 18:00 UTC | 2026-12-22 18:00 UTC | platform_on_call |
| Security intake | Every Monday–Friday, 17:30 UTC; also every release and immediately on received credible critical/exploitation/exposure reports | 2026-12-22 17:30 UTC | release_owner |
| Weekly health/cost | Every Monday, 17:00 UTC | 2026-12-28 17:00 UTC | platform_owner |
| Monthly dependencies | By day 7, 17:00 UTC, each month | 2027-01-07 17:00 UTC | release_owner |
| Monthly access | By day 7, 18:00 UTC, each month | 2027-01-07 18:00 UTC | platform_owner |
| Quarterly restore/rollback review | By day 21, 18:00 UTC, in January/April/July/October | 2027-01-21 18:00 UTC | recovery_operator |
| Annual threat model/capacity | By January 31, 18:00 UTC | 2027-01-31 18:00 UTC | platform_owner |

These dates do not shift for daylight saving, weekends or holidays. Arrange
accepted cover or complete the review early with sufficiently current evidence.
A review block is not the duration reserved for a restore/rollback: plan and
execute the approved staging exercise before its review deadline. The quarterly
calendar block follows the existing staging recovery schedule on day 1 at
13:17 UTC in January/April/July/October. GitHub scheduled execution is not a
completion/delivery guarantee; the review owner checks actual run evidence.

Scheduled intervals do not replace continuous telemetry, source freshness or
incident response. Security discovery clocks start on receipt/discovery and do
not wait for the next working day, monthly queue or review block. Keep the
[existing remediation deadlines](release-policy.md#vulnerability-response-deadlines).
Dependency intake remains monthly through [Dependabot](../.github/dependabot.yml);
proposals neither approve nor deploy updates. No new scheduler or SLA bot is added.

## Evidence and records

Use the private [operating review record](operating-review-record.md), with a
separate retained record for each environment and review. The contract's
`last_completed_at: null` values are intentional: no initial review is invented.
Keep completion history in the private ledger, not by overwriting the policy's
initial dates or treating its calendar recurrence as evidence. Future deadline
calculation follows the schedule above; the first dates are bootstrap references.

Record UTC actual review time, lookback interval, environment, named accepted
owner/reviewer, policy/code/image/configuration revisions, evidence references,
missing/unknown items, budget decisions and actions with deadlines. Each week's
lookback covers the interval since the previous review without gaps or silently
excluding incidents/maintenance. The SLO scorecard still uses its independent
exact 30-day window and per-stream denominators; a weekly review is not a
seven-day replacement SLO. Review the complete scorecard daily and after changes.

Use counts, identifiers and controlled references. Do not publish market rows,
credentials, private endpoints, state contents, proprietary notebook outputs or
unbounded driver/tool logs. Operating records are not sampling/evaluation
artifacts. Retain records and failed/superseded versions for at least 90 days;
release, recovery, security, retention and legal-hold obligations may require
longer. Preserve the reason and approval for a correction; do not erase a miss.

## Daily health

Inspect all declared streams, fresh source-owned lag/checkpoint/frontier,
backlog/quarantine and consumer readiness, scheduler/private API/metadata health,
remote logs, host/SQL pressure, backup operations and scheduled canaries. Compare
actual source publication times and expected releases rather than process uptime.
Check collector/descriptor delivery and missing-series observations. Unknown
coverage remains unknown; a stopped notebook is handled under its intended use
and synthetic-warning disposition, not counted as control downtime.

Review the current per-stream scorecard and open incident/change handoffs. At
50% budget use restrict the affected path to reliability work; exhaustion,
zero-budget breach or unknown critical coverage blocks discretionary releases.
Use [operational runbooks](operational-runbooks.md) for ownership, incident clocks
and recovery. A failed daily review needs an incident/action disposition; no
polling or notification guarantee is established by a checked calendar entry.

## Security intake

Review advisories, scans, received reports and the deployed dependency/image/host
inventory each working day and release. Record actual discovery time, affected
scope, applicability review, containment, remediation deadlines and verified
production disposition in the private security record. Critical, active
exploitation and exposed credentials cannot receive deadline extensions.

Check the exact replacement artifact and deployed digest; a merged PR, suppressed
scanner finding or passing local scan is not deployed remediation. If a safe fix
cannot ship by the deadline, follow containment/service-withdrawal requirements
in [release policy](release-policy.md) and [SECURITY.md](../SECURITY.md). Escalate
when a deadline is at risk; reassignment does not reset it.

## Weekly health and cost

The platform owner obtains data/research/recovery input and records:

- All 14 [objectives](service-objectives.md), every declared stream, eligible/good/
  bad/unknown counts, fractional budgets, zero-budget misses and release decisions.
- Incidents, actual detection/acknowledgement/recovery times, overdue actions,
  unresolved user impact and accepted handoffs. Preserve individual misses.
- Actual and forecast billing, quota usage with matching limits/location labels,
  SQL/storage growth, batch/class admission and unattributed/orphaned compute.
  Budgets are alerts, not hard caps; unavailable limits are unknown headroom.
- Backup/restore and rollback readiness, source-history retention, credential
  expiry, dependency age and image/configuration drift, plus effective collection
  evidence rather than freshly rewritten timestamps.
- Scheduled [canary](synthetic-canaries.md) outcomes, missing observations, intended
  maintenance/stopped-notebook dispositions, cleanup and real log/metric delivery.
- Every open live-acceptance gate below, each with owner, next action and deadline;
  paging stays deferred rather than silently marked tested.

Assign reliability work by the next business day after a 50% consumption decision.
Do not relax targets or transfer budgets between streams. Resuming discretionary
changes requires the verified remediation, resolved unknowns, minimum 24 healthy
hours and owner-approved recovery/exception plan in the service-objective policy.
A still-exhausted rolling budget needs an explicit time-bounded exception.

## Monthly dependencies

Complete the release policy's first-seven-calendar-days review. Include Python/uv
and notebook project locks, base images, actions/reusable automation, Terraform
providers across all roots, host OS/Docker/Compose/Ops Agent and SDKs. Inventory
manual/uncovered pins and ignored major updates as well as Dependabot proposals.
Review Google-provider majors across shared/network/bootstrap/live roots together.

For each update record accepted/deferred scope, compatibility/migrations,
licenses, resource/security impact, owner, next review date and staging plan.
Stage and promote accepted updates within the month through the existing release
workflow; routine production windows remain Tuesday–Thursday 15:00–18:00 UTC.
Emergency deadlines may require earlier containment or patching under the release
policy. Never edit live host packages as a shortcut for immutable image rollout.

## Monthly access

Compare the current inventory with approved ownership and actual effective access:

- Accepted role/backup roster, joiners/leavers, service accounts and impersonation,
  protected deployment approvals, emergency access and expiring exceptions.
- Approved cloud/local database sources, reader/state/admission/audit roles,
  inherited/PUBLIC grants, source-owned secrets/TLS/CA and permitted endpoints.
  Governed analysis stays read-only with append-only audit; raw/derived inputs
  always flow from databases. Remove stale vendor/file-access fallback grants.
- Per-secret and per-storage-class grants, notebook egress/mount identity, cross-
  environment/source approvals, research attribution and temporary drill access.
- Scoped positive and negative checks using the real workload identity; a desired
  policy diff alone does not prove effective denial. Protect backup/state and
  business data boundaries while validating synthetic exceptions.

In January/April/July/October, expand this review to the verification matrix's
quarterly full GitHub team/App/PAT/deploy-key inventory, OIDC claims, emergency
access, rotation and infrastructure denial checks. Record removal/revocation
approval and actual enforcement; do not copy tokens or keys into the ledger.
The private roster must make role aliases resolvable to accepted humans. The
[identity](gcp-identity.md), [data access](gcp-data-access.md),
[analysis](analysis-access.md) and [ownership](data-ownership.md) contracts remain
resource-specific; this review grants no new permission.

## Quarterly restore and rollback

The recovery operator reviews the actual [quarterly recovery workflow](../.github/workflows/recovery-drill.yml)
results and isolated Cloud SQL PITR, object version, Terraform state and notebook
volume validation/cleanup under [recovery drills](recovery-drills.md). If the
scheduled run was absent/failed, open an incident, preserve failed evidence and
arrange an approved staging rerun. A green workflow badge is insufficient without
its exact subject, validation results and cleanup inventory.

The release owner also performs the separately approved compatible rollback
exercise between two distinct accepted immutable digests, with schema/configuration,
role/batch convergence, health, remote logs and verified output evidence. The
restore workflow does not automatically prove application rollback. Reserve the
required recovery window before execution; incompatible schema uses metadata
restore rather than forced downgrade.

Review [P6.6's native fault matrix](failure-drills.md#live-qualification-matrix)
for source/state continuity, VM loss, managed HA/PITR cutover, provider timeouts,
IAM/dependency denial and complete acknowledged-data inventory. Preserve local
functional evidence separately from live acceptance. Measure actual loss and
incident-to-service times; component clone time alone is not RPO/RTO compliance.
Missing backup/history, failed recovery or unfinished cleanup blocks closure and
triggers the [runbook](operational-runbooks.md) disposition.

## Annual threat model and capacity

The platform owner reviews the previous year's incidents, access/architecture
changes and workload history with data, research, recovery and security owners.
Update the versioned [production boundary ADR](adr/0001-production-boundaries.md)
and the reviewed threat/data-flow model: trust boundaries, market database
provenance, audit, workload/CI/GitHub identities, supply chain, secrets, storage,
network egress and break-glass paths. Record threats, tested mitigations, residual
risk, owner and review date; code presence alone is not a tested control.

Forecast the next 12 months from observed volumes, source retention, batch and
research concurrency, latency/queue shape, CPU/memory/storage/connection usage,
quota/location availability, costs and backup/restore duration. Include growth
and failure/recovery headroom and representative load tests. Record assumptions
and missing measurements explicitly; do not guess source limits or declare a
capacity target met from a fixture benchmark. Evaluate cross-region recovery
when measured recovery or business needs exceed the current design. Any change
to budget, quota, class sizing, source contract, architecture or recovery target
requires its normal reviewed plan and staging qualification.

## Event-driven review

After each release and incident, refresh health, per-stream budget counts,
configuration/digest and recovery readiness; attach the appropriate
[release](release-record.md) or [incident](incident-record.md) record. Retain the
release policy's observation and follow-up requirements. A material source,
identity, architecture, host, migration, supervisor or dependency change triggers
an out-of-cycle threat/access/capacity or restore/rollback review before relying
on prior evidence. It does not postpone the next routine deadline.

## Missed reviews and escalation

At a missed deadline the owner records `overdue` with missing evidence, impact,
accepted next owner and a new action deadline; the original due time remains.
Escalate to the platform owner/release manager that day. Unassigned owners,
unknown critical coverage, failed recovery or an at-risk security deadline are
escalated immediately. Do not backdate completion or auto-mark no-events healthy.
A meeting held without required evidence is `incomplete`, not `completed`.

The platform owner arranges accepted backup cover. A critical integrity/security
or incident condition follows its tighter deadline immediately. Restrict releases
where the service-objective/release policy requires; an overdue cost/access review
needs an explicit impact decision, not an invented SLO breach. Record temporary
exceptions with scope, approver, expiry and renewal/removal criteria; existing
critical-security exceptions remain prohibited. Carry actions into the next weekly
review until independently verified closed.

## Thirty-day operating acceptance

Phase 6 acceptance remains **blocked** by live qualification; no start/end dates
or passing 30-day record are invented. The contract's gate states are the initial
open register, not claims about all historical deployments. Earlier production
or staging records qualify only their named subject/scope. Before declaring a
measured production window, the owners must establish current source/model/
identity/network readiness, native metric/query delivery, assigned responders,
working scheduled canaries/tunnel, required live fault/restore evidence and tested
alert receipt/acknowledgement. Critical paging remains explicitly deferred.

Once those prerequisites are accepted, the platform owner records the actual
start, exact policy/configuration and supported environment/streams. After 30
complete contiguous days, review the [exact UTC half-open measurement window](service-objectives.md)
with independently reviewed denominators and all 14 objectives, including every
bad/unknown observation, incident, deadline miss, exception and action. Event-based
no-events cannot prove restores, rollback or acknowledgement; retain their actual
separate drill/incident evidence. Daily/weekly records must cover the full window.

Approve Phase 6 only with all exit gates satisfied, no unknown critical blind
spot, justified release decisions and accepted owners for remaining actions.
Do not drop failed days or move a window boundary to conceal a miss. A failed
window remains retained; remediate, record a new prospective window when
appropriate and keep the failed record. A 30-day review or calendar import does
not independently authorize a deployment. Only after GCP production acceptance
should Phase 7 provider-parity qualification advance.
