# Staging integration gate

P4.3 tests the released image digest against real staging Cloud Run and Cloud
Storage APIs. It does not deploy a persistent scheduler and it never rebuilds
the P4.2 image. A protected GitHub runner checks out the released commit, runs
the real `staging_integration` DAG locally, and dispatches an ephemeral Cloud
Run Job through `CloudRunExecuteJobOperator`.

The runner starts a loopback-only Airflow execution API with a per-run signing
secret and a disposable metadata database. It invokes `airflow dags test
--use-executor` with one LocalExecutor worker, then stops the API on exit.
Airflow 3's default in-process test mode skips normal remote task-log upload;
the executor path is required to exercise the real GCS logging integration.
An explicit `google_cloud_default` connection selects Application Default
Credentials for both the execution API and workers. It contains no key or token;
the protected workflow's integration OIDC identity supplies authentication.

The workflow preserves its validation harness from the trusted workflow commit
before checking out the released application source. This permits corrections
to the gate while retesting an existing signed digest. The DAG and dependency
lockfile still come from the exact released commit; evidence records the
separate harness commit and file hash. DAG-file paths are absolute so Airflow
can register them beneath its configured bundle directory.

The gate proves both paths:

1. A successful job writes `result.json`, then the shared job harness writes
   `_SUCCESS`. The DAG verifies that the marked partition is non-empty.
2. A controlled job exception emits `STAGING_PROBE_CONTROLLED_FAILURE`, the
   Cloud Run execution fails, `airflow dags test` exits with `DagRun failed`,
   and no failure partition exists.
3. Each path must create a new remote Airflow task-log object.
4. The ephemeral `jarvis-p43-*` job must be deleted. Cleanup failure fails the
   gate and is recorded in the evidence manifest.

## Provisioning and protected variables

Apply the `terraform/live/gcp/stage` root first. Its `github_oidc` output exposes
the repository/environment/ref-bound provider and the dedicated integration
service account. Configure the GitHub `staging` environment with deployment
branch `main`, required reviewers as appropriate, and these non-secret
variables:

| Variable | Source |
| --- | --- |
| `GCP_STAGING_PROJECT_ID` | staging `project_id` |
| `GCP_STAGING_REGION` | staging `configuration.region` |
| `GCP_STAGING_DATA_URI` | staging `storage_locations.data` |
| `GCP_STAGING_SCRATCH_URI` | staging `storage_locations.scratch` |
| `GCP_STAGING_AIRFLOW_LOGS_URI` | staging `storage_locations.airflow_logs` |
| `GCP_STAGING_WIF_PROVIDER` | staging `github_oidc.workload_identity_provider` |
| `GCP_STAGING_INTEGRATION_SERVICE_ACCOUNT` | staging `github_oidc.integration_service_account` |
| `GCP_STAGING_JOB_SERVICE_ACCOUNT` | staging `identities.job` |
| `GCP_STAGING_RESOURCE_ADMISSION` | reviewed JSON attachment with `profile`, `network`, `subnetwork`, `network_tags`, `ca_secret` and numeric `ca_version` |

Provision and bootstrap a separate operational PostgreSQL admission database
before running this gate. Set `resource_admission` on the staging Terraform root
to the same attachment. Every small, medium and large-memory job then receives
the same `RP_RESOURCE_CONFIG`, Direct VPC route and read-only CA mount. The
renderer carries the Terraform profile into the generated runtime configuration;
later `ctl deploy` image updates preserve the Terraform-owned attachment.

The profile must use `verify-full`, `/etc/jarvis/admission/server-ca.pem`,
`initialize=false`, and a numeric same-project credential secret version. The
CA secret mount also pins a numeric version. Bootstrap/migration credentials
remain separate from the execution writer, which must not own the schema or
delete history. Give the integration principal attachment permission only on
the reviewed subnet; it needs no secret access or SQL administration.

The trusted harness validates this configuration before creating a job. It
uses a temporary JSON environment file to preserve embedded JSON punctuation,
removes that file after creation, and records the profile hash and CA version
in evidence. Missing configuration, inline credentials, initialization flags,
unversioned secrets and weaker TLS fail closed. A bounded connection timeout
can accommodate Direct VPC cold starts; provider deadlines still apply. This
ledger tracks job capacity and is independent of market-data source approval.

The job's object grants are accompanied by `storage.buckets.get` on its data
and scratch buckets, because gcsfs checks bucket metadata before writing.
Integration lists synthetic output through a managed-folder viewer grant on
`integration/staging_probe/`. Its existing object-read condition remains scoped
to that prefix; it receives no bucket-wide object listing or research-data read.

Do not configure a service-account key. The workflow requires GitHub OIDC and
rejects a project ID that does not end in `-stage` or a runtime service account
that is not owned by that project.

If P4.2 stores the release image in a different project, grant both the staging
integration identity and the staging Cloud Run service agent
`roles/artifactregistry.reader` on that one producer repository. The former is
needed for signature verification and the latter for Cloud Run image pull. Use
the repository's Terraform/IAM review process; do not grant project-wide reader
or copy/rebuild the image in staging.

## Running and evaluating the gate

A successful `release` or `staging publication` workflow starts `staging integration` automatically.
For a retained release, dispatch it manually with the numeric release workflow
run ID. The workflow downloads the retained `gcp-release-*` artifacts and fails
unless exactly one passing schema-v1 manifest binds this repository's `main`
commit to an immutable Artifact Registry digest. It reverifies the release
workflow's keyless signature before authenticating to staging.

The retained `staging-integration-<run>-<attempt>` artifact contains:

- the second cosign verification result;
- local Airflow output for the success and controlled-failure runs; and
- `staging-integration-<run>-<attempt>.json`, which binds the digest, staging
  project, ephemeral job, partition, completion marker, remote log objects,
  controlled DAG failure, and cleanup result. The integration identity can list
  names in the dedicated Airflow-log bucket to detect new objects, but can read,
  create, overwrite, or delete objects only under this DAG's log prefix.

The JSON result must be `pass`, the success DAG state must be `success`, the
controlled-failure DAG state must be `failed`, `partition_absent` must be true,
and cleanup must be `pass`. A failed workflow may leave a job only when creation
succeeded but deletion failed; delete that exact evidence-recorded job after
investigating the audit log.

P4.3 is live-complete only after a retained passing artifact exists for a P4.2
digest. Local tests and a green workflow definition do not substitute for that
cloud acceptance evidence.
