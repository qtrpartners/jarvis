# Staging bootstrap and recovery prerequisites

Use this one-time foundation step when a new staging project needs identities,
GitHub federation, and storage before host images and workloads are available.
It operates in the existing `environments/stage` remote state and retains the
normal `module.platform` resource addresses. It is not a second platform stack.

## Prerequisites

- Named Google user authentication and Application Default Credentials; no
  downloaded service-account keys.
- An existing project ending in `-stage`, linked billing, and an approved budget.
- A private `.env.live` containing the real project, bucket names, GitHub numeric
  repository/owner IDs, principals, region and zone.
- A hardened remote-state bucket managed by `terraform/bootstrap/gcp`, with
  bootstrap state under `bootstrap/gcp` and live state under `environments/stage`.

For a completely new state bucket, create only that bucket with the official
Cloud CLI using uniform access and enforced public-access prevention. Initialize
the bootstrap root's GCS backend against it, import it as
`google_storage_bucket.state`, then plan/apply the bootstrap root to enforce
versioning, lifecycle, recovery and named IAM. This avoids trying to plan a GCS
backend before its bucket exists. Never import an unrelated existing bucket.

The staging root still accepts exact future `host_images` inputs during this
bootstrap, as described in [host images](host-images.md). They are reserved
future names, not evidence that an image was built. Do not run a full apply until
reviewed host images exist.

## Plan and apply

```bash
scripts/gcp-live.sh stage foundation-plan
scripts/gcp-live.sh stage foundation-apply
```

Both commands use the normal private configuration, remote backend and state
lock. The helper targets explicit identity, federation, storage, registry and API
resources, then inspects the saved JSON plan. Apply repeats that inspection and
rejects other resources, replacements, deletion and a different staging project.
Review the plan before applying. Terraform targeting is exceptional here: use
normal full plan/apply after the first environment is fully bootstrapped.

The foundation contains eight distinct service accounts, a repository-ID-bound
GitHub OIDC pool/provider, scoped role grants, four private workload buckets and
one Artifact Registry repository. No VM, Cloud SQL instance, Cloud Run job,
network, NAT gateway or notebook data disk is created by this step. The image
repository namespace exists, but a release image must still be published.

## Handoff and verification

1. Independently inspect the created service accounts, provider attribute mapping
   and condition, bucket privacy/lifecycle/versioning, repository IAM and project
   IAM. Confirm no user-managed service-account keys exist.
2. Add the created deployer to the bootstrap root's `state_writer_principals` and
   the recovery identity to `state_recovery_principals`. Plan/apply those grants.
   Recovery must not be a normal state writer or bucket administrator.
3. Test deployer impersonation and state access before configuring routine
   Terraform impersonation. Keep the named user's initial access until the
   operator handoff is verified.
4. Populate `staging` GitHub variables from `github_oidc`, `identities`,
   `storage_locations`, `image_repository`, and the actual state bucket. Do not
   populate production with staging identities.
5. Inspect the saved plan/state resource inventory and require zero workload or
   network resources. A fresh foundation plan should have no resource changes.

The staging integration identity needs repository-scoped Artifact Registry
reader access even when the image lives in the same project: it verifies the
release signature before it submits the job. Its storage permissions remain
limited to synthetic probe results and its Airflow-log prefix.

A successful Google API readback does not prove end-to-end GitHub OIDC exchange.
That acceptance still requires a trusted `main` workflow in the protected
`staging` environment and its required human approval. Likewise, recovery and
integration workflows are not live-ready until their image, network, host and
metadata prerequisites are deployed.

## Recovery prerequisites

After publishing and validating the staging application image, provision the
remaining recovery prerequisites in order:

1. Run `scripts/gcp-live.sh stage network-plan`, inspect the saved plan for
   changes confined to `module.network`, then run `network-apply`. This creates
   the private subnet, restricted ingress, Cloud NAT and private service access.
2. Follow [host images](host-images.md) to build and independently inspect an
   exact host image. Update all initial `TF_VAR_host_images` entries to that
   verified image self-link. Keep its package pins and build provenance.
3. Run `scripts/gcp-live.sh stage database-plan`, review the changes, then run
   `database-apply`. This staging-only phase permits Cloud SQL, the Airflow
   database/user, and their Secret Manager configuration. Both plan and apply
   reject unrelated changes, replacements and deletion. Existing network and
   foundation dependencies must already be unchanged.

Cloud SQL uses the Enterprise edition and the staging root's budget-conscious
tier, private networking, encrypted connections, backups and PITR. Verify these
settings against the live instance without reading secret payloads. This phase
does not start application VMs or a permanent batch job.

Set `GCP_RECOVERY_IMAGE` to the full signed application reference ending in
`@sha256:...`, using the digest that passed staging integration. Host-image
self-links and application-image digests identify different artifacts and both
must be retained. Before a restore drill, also verify the deployed control host,
database contents, backup canary and recovery permissions using the
[recovery runbook](recovery-drills.md). Creating prerequisites alone does not
demonstrate a successful restore.

The approved budget is alert-only. If it was created in the console, import that
exact budget into `module.platform.google_billing_budget.environment` before the
first full apply. Preserve the approved amount, alerts and credit treatment:
the staging and production roots explicitly exclude credits so alerts reflect
gross usage. Review the imported budget before applying changes or creating a
duplicate. Bootstrap state and private input files
remain ignored; public documentation must not contain credentials or raw state.

Set `TF_VAR_application_image` to the signed application digest accepted by P4.3
before a full apply. The initial permanent batch job uses that immutable image;
later application releases remain owned by `ctl`. Host image references are
separate immutable inputs.

The control Compose project runs the Airflow API server, scheduler, and DAG
processor. GCP rendering selects the provisioned hyphenated Secret Manager
configuration keys and a shared API JWT secret without distributing plaintext
credentials. Use the `staging-acceptance` group only for infrastructure checks:
its opt-in WebSocket fixture emits heartbeats and no market data. Production
rendering rejects that fixture.

The API bootstrap resolves `airflow-config-ui-passwords` directly into a
mode-0600 file on a private container tmpfs before starting Airflow. This prevents
its default login initialization from generating and printing a password. The
API remains bound to host loopback and is reached through authenticated IAP.
Stage uses four local dispatch workers and one DAG parser to fit its VM budget.
