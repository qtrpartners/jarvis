# Dashboards and alerts

For incident triage, ownership, stop conditions and recovery acceptance, use the
[operational runbooks](operational-runbooks.md).

P6.3 provides versioned GCP dashboard and alert definitions, operational evidence
export, and a read-only routing preflight. Critical channel selection and live
routing tests are **deferred at the user's request**. New platform policies and
the routing drill default to disabled. No cloud deployment, real notification,
receipt, acknowledgement, or production compliance is established by local tests.
AWS/Azure managed dashboards and destinations remain cloud parity work.

The [service-objective policy](../config/operations/service-objectives.v1.json)
retains all 14 objectives and their independent streams, owners and runbooks.
The [alert catalog](../config/operations/alerts.v1.json) maps runtime faults,
reviewed budgets and operational checks to severity and response ownership.
Market data continues to enter through governed cloud/local database access;
the observer reads operational metadata, never a vendor feed or market file.

## Dashboards and thresholds

Terraform creates three project/environment-scoped boards:

| Board | Coverage |
| --- | --- |
| Reliability | Reviewed per-objective/per-stream budget consumption, unknown evidence, zero-budget breaches, 50% restrictions, exhaustion and control faults |
| Runtime | Job attempts/duration, scheduler heartbeat, queue age, database consumer connection/backlog/publication/pending lag, container health, validated publication and admission outcomes |
| Operating controls | Backup age/failure, credential expiry, dependency review age and overdue critical vulnerabilities, deployment drift, SQL pressure, storage bytes, Cloud Run quota usage/limits; links to existing cost and quota policies |

Counters show fault **observations**, including repeated observations, rather
than unique incidents. Attempt counts are not a scheduled-obligation denominator.
Gauge/duration log metrics are sampled distributions. Dashboard p99 curves are
bucket estimates; they cannot establish successful-minute availability or exact
error-budget compliance. Exact half-open 30-day budgets come from the reviewed
P6.1 report, preserving each stream. Event objectives with no eligible events
provide no restore, rollback or acknowledgement proof.

At 50% budget use, warning policy restricts releases to reliability work; at
exhaustion, critical policy requires a release freeze. Zero-budget violations
page independently, even when other observations remain unknown. The original
objective owner remains accountable; platform on-call triages routing and links
to the objective's specific runbook. Publication failures belong to the data
product owner.

Runtime fault thresholds include heartbeat >60 seconds, queue age >15 minutes,
consumer publication/pending lag >120 seconds, gaps, disconnects, publication
failures, worker timeouts and failed required-role containers/hosts. Intentionally
stopped notebooks do not produce critical availability alerts. Missing required
control/feed/host/observer observations use a two-minute PromQL range, including
never-created series. The range is **not a 120-second end-to-end delivery promise**:
ingestion, evaluation and channel delay require a timed staging drill against the
P6.1 detection target. No samples means unknown, never green.

Cloud SQL CPU/memory >90% or disk >80% for ten minutes produces a warning.
Existing actual/forecast billing-budget and quota alerts remain in place; their
billing/metric delays apply. Managed-bucket seven-day growth >100 GiB warns by
default (`storage_growth_warning_bytes` is reviewable). Daily bucket metrics need
seven days of history; missing quota limits/history cannot imply headroom or zero
growth. The seven-day growth query evaluates every five minutes to satisfy the
native API's minimum evaluation interval for that lookback. Compare quota usage/limits only with matching quota/location labels.

## Reviewed operational evidence

The control metrics sidecar reads `/data/operations/alert-evidence.json` each
minute. Missing, invalid, future-dated or stale facts emit explicit unknown
coverage. Configure `RP_OPERATIONAL_EVIDENCE_HOST_PATH` as an absolute approved
host directory; it mounts read-only. `RP_ALERT_EVIDENCE_FILE` may choose a file
inside `/data/operations` only. Default named volume is empty and therefore
unknown. Files are limited to 1 MB; symlinks are rejected. Provision directory
permissions for UID 50000, keep evidence private, and replace files atomically.
Do not mount a directory of secrets or market files.

The strict schema is `jobs.common.alert_observer.Evidence` (unknown fields are
rejected). A minimal synthetic shape, which intentionally leaves most coverage
unknown, is:

```json
{
  "schema_version": 1,
  "environment": "stage",
  "guardrails": {
    "observed_at": "2026-12-21T00:00:00Z",
    "evidence_reference": "controlled-operations-record-id",
    "keyless_only": true,
    "credentials": []
  }
}
```

Optional `service_objectives` contains the complete P6.1 `Measurements` payload
used by `scripts/review_service_objectives.py`; it must match the environment and
pass policy freshness/denominator validation. A known breach never hides its
unknown observation count. The packaged policy is checked byte-for-byte against
the reviewed source. Reports with missing streams do not manufacture coverage.

`guardrails.observed_at` must be refreshed within 15 minutes from reviewed source
facts. The observer is a reporting boundary, **not an automatic inventory or
backup scanner**. Before environment activation, the operations owner must
provision an approved metadata collection/review workflow and evidence references:

| Evidence fields | Source and interpretation |
| --- | --- |
| `backup_last_success`, `backup_latest_state` | Actual Cloud SQL backup-operation metadata, including latest failed/running operation. Failed latest operation or last success >48h is critical; >26h warns. A successful backup is not a restore drill. |
| `keyless_only`, `credentials[]` (`logical_id`, `expires_at`) | Reviewed complete credential inventory using identity/secret metadata and authoritative external expiry dates. Explicit keyless-only plus empty inventory is healthy; missing/contradictory inventory stays unknown. Earliest expiry <=7 days warns, <=1 day/expired is critical. Never infer expiry from secret creation time. |
| `dependency_reviewed_at`, `critical_vulnerabilities_overdue` | Signed-off dependency/security review and explicit overdue finding count under the [release policy](release-policy.md). Review age >31 days warns, >45 days or any overdue critical finding is critical. File modification times and an absent scanner report are insufficient. Remediation clocks still apply immediately. |
| `deployments[]` | Exactly control/feed/notebook role records from approved desired release/config digests and actual observed runtime metadata. Each record uses a single `identity_kind` (`registry_manifest_digest` or `image_config_digest`), desired/observed `sha256:` image IDs and desired/observed 64-hex configuration hashes. Compare like identities; a manifest digest and Docker config digest are not interchangeable. Any mismatch is critical; incomplete inventory is unknown. |

Evidence references, credential IDs, hashes and source contents are not exported
as metric labels or log fields. Only bounded check/objective/stream labels and
numeric ages/severities leave the observer. Stale collection must remain visible;
do not refresh timestamps without refreshing the underlying facts.

## Routing and activation

Warnings use the existing operations-email channel. Critical faults and missing
sources use **only** explicit `critical_notification_channels` IDs. There is no
implicit critical-email fallback. `platform_alerts_enabled=false` and
`enable_alert_route_drill=false` are defaults in all live roots. Enabling platform
policies without critical channels fails the Terraform precondition. Existing
budget/quota policies retain their previous behavior.

After selecting channels and reviewing a staging plan, operators can export
`terraform output -json platform_alerting` into a private contract file and run:

```sh
python scripts/check_alert_routing.py --contract /private/path/alert-contract.json
```

This only reads channel/policy metadata. It checks project scope, explicit channel
verification/enabled state and exact warning/critical recipients. It returns 2
when unbound, unavailable, mismatched or not ready for a staging drill. Even a
successful preflight always reports `delivery_verified=false` and
`acknowledgement_verified=false`. Provider verification status alone is not a
receipt test. Configure verifier read permissions separately; no runtime writer
needs policy mutation authority.

A future deliberate staging routing exercise must:

1. Review native metric queries, ingestion and dashboard panels against actual
   project series, including stopping required telemetry and never-created series.
2. Bind reviewed critical IDs, enable staging policies and the routing-only drill,
   then run the metadata preflight. Production drill activation is rejected.
3. Deliberately write a scoped structured `global` log with message
   `platform.alert_route_probe`, matching environment, `scope=routing_only` and a
   unique probe ID. This message is excluded from all `platform.metric` filters.
4. Record the actual page receipt and acknowledgement timestamps and probe ID in
   controlled operational evidence. Measure the ten-minute acknowledgement bound
   and escalation to platform owner/backup. Configuration or log acceptance does
   not prove receipt. Test warning email separately.
5. Disable the drill, inspect absence/fault recovery and retain reviewed timing
   evidence. Live fault injection and synthetic service canaries remain P6.4/P6.6.

These steps are deferred; no live notification is part of this implementation.
Host/image rollout, approved evidence production, native API/query qualification,
live routing and the Phase 6 30-day review remain environment acceptance gates.

Cloud Monitoring supports [PromQL histogram `_count` series](https://docs.cloud.google.com/monitoring/promql).
The absence query explicitly covers stopped/never-created expected resources
because [native metric absence has shutdown exceptions](https://docs.cloud.google.com/monitoring/alerts/policies-in-json).
Distribution [percentiles are estimates](https://docs.cloud.google.com/monitoring/api/v3/distribution-metrics),
so binary health is tested as raw fault observations rather than percentile SLOs.
