# Operating review record template

Copy into the approved private operating ledger. One record covers one routine,
one environment and one actual review. This is operational evidence, not a
sampling artifact. Do not include credentials, market rows, private endpoints,
Terraform state, notebook outputs or unbounded diagnostic/tool output.
Unknown fields stay unknown; a policy/calendar artifact is not review evidence.

## Identity and ownership

- Record ID, revision and prior/superseded record reference:
- Routine ID from `config/operations/operating-cadence.v1.json`:
- Environment, supported services/streams and actual review lookback:
- Original UTC due time; actual reviewed/completed times:
- Named owner/accepted backup, acceptance timestamps and coverage:
- Reviewer(s), accountable sign-off and any required explicit delegation:
- Cadence/SLO policy revision, deployed image/configuration and query versions:
- State: `pending`, `incomplete`, `completed` or `overdue`:

## Evidence and decisions

| Required check | Controlled evidence reference / observed interval | Result: verified, failed, unknown or not applicable with reason | Owner / next action |
| --- | --- | --- | --- |
| Objective/stream counts and current budget guidance | Pending | Unknown | Unassigned |
| Health/consumer/source/collector/canary coverage | Pending | Unknown | Unassigned |
| Incidents and actual detection/acknowledgement/recovery | Pending | Unknown | Unassigned |
| Actual/forecast cost, quota and capacity | Pending | Unknown | Unassigned |
| Backups, restore/rollback readiness and cleanup | Pending | Unknown | Unassigned |
| Dependency/security inventory and deadline disposition | Pending | Unknown | Unassigned |
| Effective access, accepted roster and revocations | Pending | Unknown | Unassigned |
| Threat/capacity changes and retained mitigation evidence | Pending | Unknown | Unassigned |

Select the routine's required evidence from the [cadence](operating-cadence.md);
retain explicit reasons for non-applicable rows. Missing evidence prevents
completion. A completed review can identify failed controls; it does not relabel
them healthy. Link corresponding incidents/security records and retain restrictions.

For daily/weekly review, preserve the complete exact 30-day SLO window and each
objective/stream's eligible/good/bad/unknown counts, budget decision and release
restriction. For monthly review retain accepted/deferred updates or effective
access disposition. For quarterly review retain every restore component,
rollback subject/timing and cleanup result. For annual review retain the threat
model revision, measured forecast, assumptions and approved action plan.

## Actions and handoff

| Action ID | Finding / scope | Accepted named owner | Original UTC deadline | State and validation reference | Escalation / exception expiry |
| --- | --- | --- | --- | --- | --- |
| Pending | Unresolved findings stay explicit | Unassigned | Unknown | Pending | Pending |

- Decisions, approved change references, release restrictions and residual risk:
- Overdue original deadline, escalation time/recipient and accepted recovery plan:
- Temporary access/resources, cleanup owner and actual disposition:
- Accepted handoff, next review due time and next update owner:
- Evidence retention location/expiry (at least 90 days; longer policy wins):
- Actual completion approval and unresolved user impact:

Carry open actions forward until verified closed; keep previous versions and
original deadlines. Do not backdate reviews, reset security clocks or auto-renew
exceptions. A new owner must explicitly accept a handoff.

## Phase 6 gate register

At each weekly review, reconcile these IDs with the cadence contract. Initial
states remain pending/deferred; replace a state only with actual accepted evidence.

| Gate ID | Owner role | Initial state | Accepted named owner / evidence / next action and due time |
| --- | --- | --- | --- |
| `source_model_identity_network` | data_product_owner | pending | Unassigned / pending |
| `deployed_metrics_and_queries` | platform_owner | pending | Unassigned / pending |
| `critical_routes_receipt_ack` | platform_on_call | deferred_per_user | Pending; no live route test authorized here |
| `scheduled_canaries_and_tunnel` | platform_on_call | pending | Unassigned / pending |
| `native_fault_restore_cutover` | recovery_operator | pending | Unassigned / pending |
| `named_roster_and_private_ledger` | platform_owner | pending | Unassigned / pending |
| `thirty_day_live_review` | platform_owner | not_started | Actual window start/end unknown |

## Thirty-day acceptance supplement

Complete only for the actual live operating review after prerequisites are met:

- Accepted prerequisite/gate evidence and exact supported scope:
- Actual UTC start/end, 30 contiguous days, expected schedule/minute denominators:
- All daily/weekly record references and retained bad/unknown observations:
- All 14 objectives with per-stream outcomes and event-specific drill evidence:
- Incidents, missed deadlines, exceptions, root causes and action acceptance:
- Remaining unknown critical blind spots (any present blocks acceptance):
- Signed accept/reject decision by named platform/data/release/recovery owners:
- Rejected-window retention and prospective remediation/new-window plan:

No initial window or acceptance is prefilled. Calendar import, local fixtures,
no-events or a completed meeting cannot establish Phase 6 production readiness.
