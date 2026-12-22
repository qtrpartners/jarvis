# Release policy

Effective: 2026-12-20. Accountable owner and release manager: `joshuamyers22`.
Applies to Jarvis application images, runtime configuration, host images,
infrastructure, database migrations, and dependency updates. GCP is the first
production provider; AWS/Azure remain subject to their separate acceptance gates.

This policy defines operator obligations. CI enforces the existing build,
security, evidence, and promotion boundaries; maintenance windows, elapsed-time
remediation deadlines, and operator acknowledgements are manually tracked in
release or private security records, not enforced by a new scheduler or SLA bot.
The policy does not declare a staffed 24-hour on-call service.

## Ownership and approval

The release manager names an operator, reviewer, and recovery owner in every
[release record](release-record.md). The maintainer currently fills the
accountable role; a named delegate must explicitly accept any handoff. If an
owner is unavailable, escalate to the release manager. An unattended release is
postponed; an exposed vulnerable workload must be isolated rather than left
running while awaiting a patch operator.

Use the existing exact-final-commit review in `jarvis-live` and the separate
protected production environment approval described in
[production promotion](production-promotion.md). Automated proposals cannot
approve themselves. Solo-operation approval requires a recorded, explicit
release-manager delegation for the exact change and run; authorship or an agent's
self-review is not approval. This policy grants no new bypass or cloud authority.

## Maintenance and migration windows

- Routine production changes run Tuesday through Thursday, 15:00–18:00 UTC.
  Record exact UTC start/end times; daylight saving does not move this window.
- Notify affected users and the release manager at least 24 hours before a routine
  rollout and at least 72 hours before a schema migration or disruptive host/
  infrastructure replacement. Include affected services, expected downtime,
  data-freshness impact, operator, recovery owner, and rollback/restore plan.
- Stage the exact candidate digest and effective configuration, pass required
  acceptance checks, and observe health and synthetic results for at least 24
  hours before a routine production promotion. Configuration-only and
  infrastructure-only changes need equivalent staging evidence and a reviewed
  plan. Do not rebuild an accepted application digest for production.
- Before opening a window, check active jobs, data publication deadlines,
  upstream database availability, backups/PITR, alerts, and available recovery
  capacity. Defer if a conflicting incident or workload makes the change unsafe.
  Do not overlap migrations or production changes to the same environment.
- Reserve recovery time inside the window. Use at least the latest measured
  staging restore duration plus 30 minutes; without representative measurements,
  reserve the provisional two-hour database RTO plus 30 minutes. If deployment,
  validation, and that reserve cannot fit, approve a longer window in advance.
  Record the latest rollback/restore decision time and stop starting changes
  after it. Unexpected overrun becomes an incident, with immediate notification.

A migration additionally requires the candidate's compatibility preflight, a
verified pre-migration backup/PITR reference, staging migration and recovery
results, and the pending-release/schema contract in
[database migrations](database-migrations.md). Include the concurrent-lock drill
before the first production migration and after an Airflow minor upgrade.
Control stops only after successful preflight; deploy the exact migrated
candidate immediately afterward. Never restart the prior image against an
incompatible upgraded schema. Recovery uses the tested restore procedure unless
a lossless downgrade was explicitly tested and approved.

Abort on incompatible schema, failed health/log/synthetic checks, unexpected
digest or configuration drift, incomplete evidence, lost recovery capacity, or
exhausted window budget. Follow the existing transactional rollback for compatible
schemas; stop control and use database recovery for incompatible schemas. The
15-minute application rollback objective does not replace the database restore
budget. An emergency may change timing and notice, not compatibility requirements.

## Operating review integration

[P6.7 operating cadence](operating-cadence.md) schedules the existing dependency,
security, access, recovery and annual reviews and records evidence/overdue work
in the [private review record](operating-review-record.md). Its calendar is an
importable artifact, not deployment approval or proof of human acknowledgement.
The deadlines, protected approvals, emergency response and exception requirements
on this page retain precedence over routine meeting dates.

## Dependency update cadence

| Scope | Cadence and required handling |
|---|---|
| Python/uv, Docker bases, GitHub Actions, Terraform providers | Review the monthly Dependabot queue in the first seven calendar days of each month; merge and stage accepted updates that month. Record deferred items, reasons, owners, and next review dates. |
| Security findings and upstream advisories | Maintainer checks each working day and at every release; act immediately on received critical/active-exploitation reports. Remediation clocks below do not wait for the monthly cycle. |
| Central `jarvis-automation`, host OS/Docker/Compose/Ops Agent, and uncovered Terraform roots | Manually inventory monthly. Review upstream changes and immutable pins; rebuild/replace hosts through staging rather than mutate production packages in place. |
| Major versions and ignored updates | Review quarterly and when needed for security. Coordinate Google-provider majors across shared, network, bootstrap and live roots. Reassess the ignored `websockets` major with its constraining dependency. Never bypass a security deadline because Dependabot ignores an update. |

The schedule in [Dependabot configuration](../.github/dependabot.yml) opens PRs;
it does not approve or deploy them. Preserve frozen locks, base-image digests,
full-SHA action/workflow pins, supported tool versions, and provenance. Review
release notes, compatibility, licenses, migrations, resource impact, and changes
to shared automation authority. Run applicable Python, architecture, Terraform,
host-image, security, and all three provider-image checks. Promote a signed,
staging-accepted application digest through the existing reviewed workflow.

## Vulnerability response deadlines

The clock starts at the earliest recorded Jarvis alert or maintainer receipt of
a credible report affecting a supported or deployed component. Record discovery
and every deadline in UTC. Calendar hours/days include weekends and holidays.
Reclassification or assignment changes do not reset the clock. Until assessment
proves otherwise, use the highest credible reported severity; inability to
reproduce a report is not proof that it is inapplicable.

| Severity | Acknowledge and assess | Containment or risk reduction | Verified production remediation |
|---|---|---|---|
| Critical, known active exploitation, or credential exposure | Within 4 hours | Within 24 hours; revoke/rotate exposed credentials immediately on discovery | Within 72 hours |
| High | Within 1 calendar day | Within 72 hours | Within 7 calendar days |
| Medium | Within 7 calendar days | As required by the assessment | Within 30 calendar days |
| Low | Within 30 calendar days | As required by the assessment | Within 90 calendar days |

These are internal operational deadlines after discovery, not a guarantee that
an external report is monitored continuously. Confirm applicability, affected
versions/digests/environments, exposure, and exploitability in a private security
record. Retain evidence for an inapplicable determination and code-owner review.

Remediation means a fixed or removed component is deployed and verified, or the
affected workload/component is disabled and its exposure demonstrably eliminated.
A merged PR, successful build, scanner suppression, or temporary compensating
control alone does not close the finding. Scan the exact replacement artifact,
verify deployed digest/configuration, exercise health and synthetic checks, and
record residual risk. If no safe patch exists, contain by the stated deadline
and disable/remove the affected service by the remediation deadline unless an
eligible exception below is approved. Do not restore an affected service until
a validated fix or approved eligible exception is in place.

Escalate to the release manager as soon as a deadline is at risk and record an
incident immediately when it is missed. Critical findings, active exploitation,
and exposed credentials cannot have their deadlines extended by an exception.
Containment and service withdrawal remain available when a safe fix cannot ship.
For other findings, a code owner may approve an exception before the deadline,
with affected versions, exploitability, compensating controls, owner, original
and revised deadlines, review date, and expiry no later than 30 days after
approval. Review weekly and prohibit automatic renewal. At expiry, deploy a
verified fix or disable/remove the affected component. A scanner exception is
separate: it never waives release approval or a remediation deadline and must
be supported by the configured scanner's actual ignore mechanism.

The existing fixed HIGH/CRITICAL build and publication gates remain blocking.
Do not weaken scans, workflow permissions, provenance, or signature checks to
meet a deadline. Credentials/private keys are never eligible for suppression;
revoke/rotate them and follow the exposure procedure in [SECURITY.md](../SECURITY.md).

## Emergency patch procedure

1. Open a private security/incident record with discovery time, severity,
   deadlines, affected services and exact revisions, operator, recovery owner,
   and the smallest containment/fix. Notify the release manager immediately.
2. Contain exposure first. Prepare a focused PR; avoid unrelated upgrades or
   refactoring. Record any out-of-window deployment, shortened notice, or
   shortened staging observation and why delay increases risk. The release
   manager must explicitly approve those timing exceptions for this change.
3. Run the normal required CI/security checks, publish once, and pass the exact
   candidate's staging integration and required recovery gates. A shorter soak
   does not waive passing tests, backup readiness, migration compatibility,
   signed digest/provenance, or the reviewed desired-state manifest.
4. Obtain exact-commit review and the separate production environment approval.
   Use the protected promotion workflow and short-lived OIDC; retain the expected
   current digest and tested recovery target. Never patch hosts or replace a
   digest manually as an undocumented shortcut.
5. Verify all roles and batch agree on digest/configuration; exercise schema,
   health, logs, synthetic output, and the fix-specific regression or security
   check. Observe for at least 30 minutes with an operator present. Record
   failures and recover using a schema-compatible, non-vulnerable target;
   otherwise isolate the service and use the tested restore/forward-fix plan.
6. Complete the release record and private security disposition within one
   calendar day. Review the incident within two working days, including missed
   deadlines, deferred work, and prevention owners/dates. Schedule any additional
   follow-up observation or drill without relabelling missing gates as passed.

## Release evidence and closeout

Copy [release-record.md](release-record.md) into the change's controlled record;
keep vulnerabilities, infrastructure identifiers, and restricted evidence private.
Require references for source commit, image/base-image digest, lockfile hash,
SBOM, signature/provenance, vulnerability scan, exact CI and staging run attempts,
recovery evidence, configuration fingerprint, reviewed Terraform plan where
applicable, desired-state PR/final commit, approvals, and backup reference.

Record window/notice, migration compatibility, abort threshold, operator/recovery
owner, prior compatible digest/configuration, verification outcomes, timestamps,
cleanup, and final disposition. Observe routine releases for at least 30 minutes
with an operator present, then check health, errors, data freshness, and cost on
the next working day. Retain release evidence for at least 90 days, matching the
current workflow artifacts; retain references to the current and rollback-target
releases and their recovery evidence for as long as either remains eligible.
Archive controlled copies before artifact expiry when that eligibility lasts
longer. Do not put secrets or raw sensitive logs in a release record.

Review this policy quarterly and after a failed release or security incident.
Changes to deadlines, approval, or exceptions require release-manager review.
