# Tracking, catalog and lineage acceptance — 2026-12-26

Owner amendment — December 28: [both mandatory five-day pilots withdrawn](pilot-requirement-removal-2026-12-28.md).
Their observation/review schedules and pilot-dependent handoff watcher are cancelled.
Technical gates, retention and normal owner acceptance remain. References below
to the frozen schedule/day count describe the historical checkpoint and are superseded.


Engineering scope: JPR-021 and JPR-022 under REX-002/P8.2, native GCP staging.
Joshua Myers authorized implementation/deployment while the JPR-030 notebook
pilot remains frozen. This record does not assert independent production or P8
integrated operating/research acceptance.

## Delivered services and identities

MLflow 3.18.1 uses a separately frozen service lock, signed digest and dedicated
private VM/Cloud SQL instance. The `mlflow`, `mlflow_auth` and `lineage` databases
are separate from Airflow metadata. Private artifact/backup/journal buckets are
separate. The runtime identity cannot publish images. Protected GitHub publishers
scan, sign and attest immutable service digests; deployment verifies provenance
against the exact workflow/source revision before pulling through attached identity.

The named MLflow owner `joshua-myers` has its own credential. Default access is
NO_PERMISSIONS, auth caches are disabled, unknown routes fail closed and server
job execution is disabled. MLflow is loopback-only and accessed through existing
IAP/SSH transport. Lineage uses private HTTPS on port 5001, a pinned CA and a
separate publisher credential. Numeric secret versions are pinned. Secrets stay
in memory or owner-readable tmpfs; keys/passwords do not enter images or argv.
Publisher IAM grants create/read journal access and only the publisher secret;
MLflow/database/TLS secret access belongs to the sink identity. Native DAG tests
used that dedicated host identity. A separate read-only check under the actual
staging control identity verified publisher-secret/private TLS access and journal
create/get/list permissions; delete/update and tracking/database/TLS credential
access were denied. Job/research publisher bindings were validated through
Terraform contracts; no additional impersonation authority was granted.

| Service | Version | Accepted image | Source / publication |
|---|---|---|---|
| MLflow | 3.18.1 | `us-central1-docker.pkg.dev/qtr-jarvis-stage/jarvis-tracking/mlflow@sha256:4845d6dc2a9639fddbfbaa5df5a575def4bd72302a594af14ab61425b093d5cd` | `f1a9d7e07c1d4331b286e1ce59c28dc9e36b3d52` / [run 52021537075](https://github.com/qtrpartners/jarvis/actions/runs/52021537075) |
| Lineage | 0.1.0 | `us-central1-docker.pkg.dev/qtr-jarvis-stage/jarvis-tracking/lineage@sha256:843478b4f02d4c57fec1efef1184e7123602b4fc14366b5495f10961d864c7f4` | `879b9541a8ee9283b9b0c8a2ced2f848887975cc` / [run 52026007910](https://github.com/qtrpartners/jarvis/actions/runs/52026007910) |

The signed lineage digest was deployed, supervised and replayed against the
retained native graph; metadata/edges matched and duplicate replay left it unchanged.

## Acceptance evidence

The [machine-readable evidence summary](evidence/research/rex002-tracking-lineage-2026-12-26.json) records exact source/image/configuration
identities, timestamps, operational receipt hashes and release workflow links.

- Signed MLflow: anonymous/invalid-password denial, named-owner experiment/artifact
  round trip, read-only write denial, ungranted-user denial and five revocation
  checks passed against the final published digest.
- Browser: named-owner Chromium displayed the actual MLflow run and synthetic
  metric and authenticated its API over pinned IAP/SSH, without saving credentials.
- Recovery: a successful identified SQL backup was restored to a separate private
  instance; exact artifact generations were copied to a separate bucket using a
  hash-bound complete inventory. The final signed service read the recovered
  experiment, source/input references, params, metrics, named permission and
  matching artifact hash. Its 107.267-second verification excludes SQL instance
  provisioning/restore time and establishes no full-service RTO.
- Native Airflow/harness: the maintained provider emitted START and COMPLETE
  during a deliberate sink stop; a real governed synthetic research job still
  published two snapshot inputs and two hashed outputs. Reconnection/replay
  recovered the exact task-attempt parent and forced replay left the graph
  unchanged. The final catalog candidate repeated this native test successfully.
- Journal-index failure: an injected write failure did not invalidate `_SUCCESS`;
  explicit reconciliation indexed the original saved event in actual GCS.
- Graph reconstruction: immutable GCS events rebuilt the graph in the isolated
  restored SQL database without a primary SQL export; metadata/edges matched and
  a second replay produced no duplicates. The initial retained journal held
  seven events at this observation; subsequent tests added their own events.
- Experiment/catalog linkage: the named owner logged the actual research manifest,
  metrics, catalog-resolution metadata and lineage reference to MLflow and
  downloaded the same manifest. The resolved inputs are owned synthetic database
  publications, not market-file inputs. The linked first fixture retains its
  source-specific receipt separately from the final repeated native fixture.
- Catalog resolution enforces grants, environment/project/actor, approved mapping,
  successful publication, unchanged manifest and immutable snapshot metadata.
  Missing classification/freshness declarations remain unknown. Schema, ownership,
  license/restrictions, quality and declared freshness are exposed without rows.
- Temporary restore SQL instance and bucket are confirmed absent. The one-off
  recovery-test SQL backup was deleted after successful validation; normal
  automated backup/PITR policy remains enabled. Retained artifact recovery
  inventories/generations follow their documented bucket holds/lifecycles.

## Operating policy

Tracking startup, authenticated minute checks, daily 05:20 UTC artifact backups
and 06:00 UTC bounded retention are supervised/enabled. Their native initial runs
succeeded. Retention found zero eligible runs; native deletion of aged artifacts
is not claimed. Unit tests cover old/recent/active/held/model-referenced policies.
Lineage startup and authenticated database/replay/TLS checks are supervised too.
Operators inspect failed units/journals and bounded replay state; configured
supervision is not proof of a staffed response or a completed future daily cycle.

Cloud SQL retains fourteen automated daily backups and seven days of PITR.
Artifacts are versioned, held seven days, soft-deleted thirty days; only versions
noncurrent for more than ninety days are lifecycle candidates. Artifact backup
copies have a thirty-day hold and ninety-day lifecycle. Active artifacts have no age-only expiration. Run GC
is limited to 100 explicitly deleted, unheld, unreferenced runs older than thirty
days and requires a successful artifact backup. Journal intent has no unconditional
TTL, so an outage cannot age out queued metadata; replay bounds event bytes/batch
size and scans with cursors. Classified journal retention remains a P8.5 policy.

Choose a successful SQL backup and a complete artifact inventory that covers it;
validate recorded source/input/result hashes after recovery. The drill used
immutable fixture artifacts. Concurrent replacement of the same artifact path
was not qualified as an atomic SQL/object-storage snapshot. Retained generations
support investigation/recovery, but the drill establishes neither a complete
service RPO nor recovery of arbitrary mutable artifact histories.

The archived-version retention clock is measured from replacement, following
[Cloud Storage lifecycle semantics](https://docs.cloud.google.com/storage/docs/lifecycle).
The reviewed change affected only the artifact bucket; a subsequent native plan
reported no changes.

The lineage leaf certificate expires 2027-12-26. Its health check fails with fewer
than thirty days remaining. Renew/review trust and pin the new numeric bundle
version before then. The one-time secret seed permission has been removed and a
subsequent infrastructure plan reported no changes. See the service READMEs for
operating commands, immutable marker reconciliation and explicit restore boundaries.

Pin the accepted service digest/configuration before each change. A future image
rollback returns to that recorded digest; database schema changes require their
own compatibility/backup review and must not be blindly downgraded. Stop/recover
lineage independently while publishers retain durable intent. Recovery testing
always targets a separate database/bucket, then cleans up only identified resources.

## Rollout and pilot boundary

The new shared provider runtime includes the maintained OpenLineage provider/client
and defaults to disabled until the approved non-secret policy/transport is set.
The actual native test used an isolated Airflow metadata database and approved
synthetic SQLite source databases on the separate tracking host, with actual GCS,
TLS and PostgreSQL delivery. It was not a Cloud Run research execution or an update
to the accepted notebook/control/batch release. AWS/Azure image checks do not
constitute native provider acceptance. P8's integrated multi-user workflow,
source-owner/business acceptance, production rollout and measured recovery SLOs
remain separate gates.

A read-only check confirmed both existing pilot editors still run source
`465d26679ad1203bcce5b4e910a3f2bd9058e515` and digest
`sha256:8979eca260c7a05b4e1135331a517c4740667f1953aa44b8b5abcb30baf3e76e`.
The registered schedule/SSH pins remain unchanged. The pilot still requires five
real working-day observations, December 28–31 and January 4, at 10:00 AM Eastern,
and Joshua Myers's operating/research reviews. This work counted zero pilot days.
