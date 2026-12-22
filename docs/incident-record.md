# Incident record template

Copy this template into the approved private incident store, not a public issue.
Keep identifiers/references and sanitized facts here; retain detailed diagnostics
in access-controlled evidence. Never include passwords, secret values, connection
URLs, market rows, Terraform state or notebook contents. This is operational
incident evidence, not a sampling/evaluation artifact. Unknown values remain
explicitly unknown until established from evidence.

## Ownership and scope

- Incident ID, severity, environment and affected services/streams:
- Named incident owner, accepted at (UTC):
- Platform owner/backup contact and acknowledgement:
- Data/source owner, recovery operator, release owner as applicable:
- Current runbook section and relevant objective/alert IDs:
- Actual cloud/resource identifiers (private) and change/approval references:
- Current/prior immutable image and configuration references:
- User impact, incomplete/unknown coverage and restricted releases:
- Next update time (UTC), audience and responsible person:

## Timeline

| UTC timestamp | Event / decision | Owner | Controlled evidence reference |
| --- | --- | --- | --- |
| Unknown | First affected service/data obligation | Unassigned | Pending |
| Unknown | First critical signal / actual notification receipt (record separately) | Unassigned | Pending |
| Unknown | Detection, explicit acknowledgement and accepted ownership | Unassigned | Pending |
| Unknown | Containment and scoped change authorization | Unassigned | Pending |
| Unknown | Recovery point/target selected and validated | Unassigned | Pending |
| Unknown | Cutover / required reads / scheduling validated | Unassigned | Pending |
| Unknown | Service restored / user impact ended | Unassigned | Pending |

Add interventions, failed attempts, escalations and accepted handoffs with exact
UTC times. Preserve first detection/signal times; a retry does not reset a clock.

## Diagnosis and recovery plan

- Observed symptoms, last known-good state and independently verified cause:
- Read-only checks performed; private diagnostic references:
- Active remote executions/writers, admission leases and publication inventory:
- Backup/PITR point, retained source/state history, image/schema compatibility:
- Approved mutation, exact target, responsible operator and reviewer:
- Stop/abort criteria, latest recovery decision time and fallback:
- Affected publications/consumers and notification/update plan:

## Acceptance and objectives

- Actual checks and references: health, schema/mount, effective identity, remote
  logs, complete manifests, database/audit reads and scheduled/synthetic result:
- Acknowledgement latency; feed detection/freshness and gap recovery:
- Metadata durable recovery point, failure reference, acknowledged loss (RPO):
- Service-loss-to-validated-cutover RTO; component clone time reported separately:
- Published inventory recovered; acknowledged publication loss or unknowns:
- Authorized rollback-to-validation duration:
- Applicable per-stream counts: eligible, good, bad, unknown; missed deadlines:
- Targets met, missed or unknown (no averaging away an individual failure):
- Remaining blind spots, affected user work and explicitly untested steps:

## Closure and follow-up

- Final active images/configuration, consumer/checkpoint and writer reconciliation:
- Restored permissions, revoked credentials and temporary access expiry:
- Temporary resource inventory; cleanup performed or assigned with deadline:
- Preserved original disks/instances/object/state generations and retention owner:
- Work resumed/paused; release freeze or approved time-bounded exception:
- Owner approvals and minimum healthy observation interval where required:
- User updates, accepted handoff, final close time and next operating review:
- Follow-up actions with individual owner, deadline and acceptance evidence:
- Private evidence retention location/expiry (at least 90 days; longer policy wins):

Closure does not erase deadline misses, data loss or unknown coverage. Retain the
original failed observations and link subsequent recovery validation.
