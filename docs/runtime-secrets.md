# Runtime secrets

Planning amendment 2027-01-01: the required
[P13 connector and ingestion plan](connectors-ingestion-project-plan.md) adds scoped
SaaS/API/OAuth and warehouse credential management, refresh, rotation and revoke.
Those paths are planned; this guide still documents existing runtime behavior.
The retained legacy vendor-header format is not an implemented P13 connection
profile and does not enable direct market-data ingestion.

For incident triage, ownership, stop conditions and recovery acceptance, use the
[operational runbooks](operational-runbooks.md).

Production deployment files contain secret identifiers only. Secret values are
resolved after a workload starts, using its attached service account. No service
account key or application credential file is copied to a host.

## GCP contract

The original metadata and legacy transport containers below remain in the
runtime-secret output. Control also consumes `airflow-config-jwt-secret` and
`airflow-config-ui-passwords`; Terraform provisions a separate metadata DB
password container. P6.4 adds its own public synthetic test-sentinel secret.
Access is granted at the individual-secret boundary. The output table below is
not a complete inventory of approved external database secrets:

| Secret | Consumer | Retrieval path |
|---|---|---|
| `airflow-config-sql-alchemy-conn` | control | Airflow config secrets backend |
| `airflow-config-fernet-key` | control | Airflow config secrets backend |
| `research-ENV-vendor-credentials` | batch job | runtime credential loader |
| `research-ENV-feed-credentials` | feed VM | runtime credential loader |

The database URL, database password, and Fernet key are generated ephemerally
during apply and written through provider write-only fields. Terraform state
contains neither value. Legacy vendor/feed containers intentionally have no
version after apply. Current database-only market workloads do not require these
legacy headers to be seeded; their approved database secrets are provisioned by
the source owner outside Terraform values.

Current market-data jobs/feed use the approved database profiles in
[data access](data-access.md), and governed analysis uses its separate reader/audit
profiles. Their source/state/admission/audit password secrets use password-only
JSON and the source profile's explicit secret provider/location. They bypass
legacy vendor-header bootstrap; never rotate a vendor token as a substitute for
restoring a database connection. No market-data job may fall back to a vendor.

The retained legacy vendor/feed transport credential format is:

```json
{"headers":{"Authorization":"Bearer REDACTED"}}
```

The legacy loader can materialize that JSON only for a legacy transport context;
it is not the database credential format or the supported market-data path.
For database scans, the adapter resolves password-only JSON at each new scan.
No direct database IAM-token/refresh implementation is provided. Keep values out
of deployment configuration and use the owning source's rotation procedure.

## Seed or rotate workload credentials

First obtain the environment-specific identifiers:

```bash
scripts/gcp-live.sh prod output
```

Use the `runtime_secret_contract` section of that output.

Read the complete JSON value without echoing it or placing it in shell history,
then add a new immutable version:

```bash
read -r -s -p 'Secret JSON: ' JARVIS_SECRET_VALUE
printf '\n'
printf '%s' "$JARVIS_SECRET_VALUE" | \
  gcloud secrets versions add SECRET_ID --project PROJECT_ID --data-file=-
unset JARVIS_SECRET_VALUE
```

Use the same operation for rotation. Confirm the owning workload can start and
authenticate, then disable the previous version. Do not destroy the previous
version until the rollback window closes.

To rotate the generated database and Fernet credentials, increment the matching
`password_wo_version` / `secret_data_wo_version` generation in
`terraform/gcp/database.tf`, apply in development and staging, and promote the
reviewed change to production. Database password and SQLAlchemy URL generations
must move together. Rotating the Fernet key also requires Airflow's documented
multi-key re-encryption procedure; replacing it without re-encrypting existing
metadata makes stored connection values unreadable.

## Deployment boundary

`ctl deploy` reads the operator's ignored `.env`, rejects known secret-bearing
keys, and generates a mode-`0600` temporary file from an explicit allowlist. It
copies that file as `runtime.env`, deletes the local temporary file, and never
copies `.env`. Host configuration may include `*_SECRET_ID` references, but not
database passwords, Fernet keys, vendor credentials, cloud keys, or credential
file paths. The first deployment also removes the legacy remote `.env` after the
replacement is safely present.

Airflow resolves `sql_alchemy_conn` and `fernet_key` through the configured
secrets backend. The GCP backend maps them to the two `airflow-config-*` secret
names. Attached identities are the only production authentication path.

## Verification

1. Inspect `runtime_secret_contract` and the per-secret IAM bindings.
2. Run `uv run ctl deploy` with a prohibited key present and verify it refuses
   before contacting a host.
3. Verify `runtime.env` contains references but no secret values.
4. Start each workload with its own identity and verify access succeeds.
5. Attempt cross-role reads (feed to vendor, job to feed, control to both) and
   verify Secret Manager denies them.
6. Search deployment files, Compose output, CI logs, and Terraform state for a
   known canary value before approving production.
