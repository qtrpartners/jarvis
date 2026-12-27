# Catalog and durable lineage

JPR-022 extends the approved database catalog. `ctl research catalog` lists only
policy-granted datasets with owner, contract schema, calendar, capabilities and
declared documentation: license/restrictions, classification, quality and freshness
SLA. Missing declarations remain unknown. `--dataset NAME --start DATE --end DATE`
resolves immutable snapshot IDs/checksums/revisions and freshness in that window.
`--manifest-uri URI` resolves a saved research run to those approved database
publications, enforcing environment/project/actor, mapping and snapshot identity.
No row values or inferred governance declarations belong in this catalog.

The frozen runtime includes Airflow's maintained OpenLineage provider 2.21.2 and
OpenLineage client 1.56.0. Lineage stays disabled until explicitly configured.
Set non-secret `RP_LINEAGE_CONFIG` to the versioned Policy JSON, set
`AIRFLOW__OPENLINEAGE__DISABLED=false`, namespace `jarvis://stage/airflow`,
`AIRFLOW__OPENLINEAGE__TRANSPORT={"type":"jobs.common.lineage_transport.DurableTransport"}`,
`AIRFLOW__OPENLINEAGE__DISABLE_SOURCE_CODE=true` and
`AIRFLOW__OPENLINEAGE__INCLUDE_FULL_TASK_INFO=false`. The deployment validator
requires the exact private stage HTTPS endpoint, pinned public CA and numeric
publisher Secret Manager version. Provider dispatch carries the exact maintained
provider task-attempt UUID to the harness parent facet. A runtime defaults to
disabled rather than console emission. The notebook pilot remains frozen.

Both the provider transport and the harness write sanitized OpenLineage intent to
the private GCS journal using conditional immutable writes. Only metadata facets
are retained; SQL, task environments, source-code bodies and rows are dropped.
The harness COMPLETE event links verified input snapshots to content-hashed output
artifacts and a run manifest. Research manifests preserve nested verified reads.
The original event is inside `_SUCCESS` before publication; a failed delivery
index does not invalidate valid output. Recover that exact event with
`python -m jobs.common.lineage reconcile --publication-uri EXACT/_SUCCESS`.
Harness lifecycle failure events are not claimed; Airflow emits task lifecycle.

The separately locked service runs with TLS and bearer authentication on private
port 5001, with a dedicated `lineage` database on the tracking Cloud SQL instance.
Publishers can create/read journal objects and read only their publisher secret;
they cannot read MLflow administrator/database credentials or overwrite events.
The attached sink identity replays batches of at most 100 events (256 KiB each),
resumes scans with a cursor and records immutable acknowledgements after SQL
acceptance. Database event, dataset-edge and parent-edge uniqueness make retries
idempotent. A sink outage leaves intent pending. An index outage leaves the
publication marker as an explicit recovery source. There is no unconditional TTL
on queued intent; a classified retention policy is required before deletion.

`server.py check` validates anonymous denial, authenticated SQL readiness, replay
state and at least thirty days of certificate lifetime. The minute timer exposes
failure through systemd/journal; operators review failed units and journal backlog.
Renew the TLS identity before its 2027-12-26 expiry: seed a new certificate bundle,
review/distribute its public CA, pin the new numeric secret version and roll the
service and publishers together. Never emit the key or publisher token in logs.
The one-time seed permission is removed after provisioning. Cloud SQL's fourteen
daily backups and seven-day PITR cover this separate database. The immutable GCS
journal can reconstruct the graph independently of SQL; retain it until the
classified retention and reference-closure gates are met.

Native qualification receipts distinguish isolated Airflow/harness component
execution from rollout of the frozen notebook pilot or provider batch parity.
The P8 integrated multi-user research workflow and production review remain their
own gates. Use named MLflow credentials to attach the exact saved run manifest
and publication/lineage references to an experiment; resolve its manifest through
the approved catalog rather than reading market files or bypassing grants.
