# Reviewed production promotion

The frozen Airflow 3.3.2 / PyArrow 26.0.1 repair has a separate
[maintenance staging/promotion contract](pyarrow-maintenance-staging-promotion-2026-12-30.md).
It consumes the actual schema-3 verification record, preserves the failed
original producer and uses distinct manual workflows and private desired state.
The normal release path below retains its existing evidence requirements.

Production consumes the exact signed staging image digest. The staging publisher
builds it once; production copies the image and re-verifies the source signature
and provenance. There is no production rebuild. The explicitly approved
`production-validation` group emits heartbeat messages only, with no market data.

## Approval and repository boundaries

The manual **propose production release** workflow validates the successful
publication, its matching integration run attempt, and a passing staging restore
drill. A short-lived release App token creates a PR changing only
`environments/prod/release.json` in private `qtrpartners/jarvis-live`. The proposal
records the actor, reason, source commit, publication/integration/recovery runs,
source and destination image repositories, immutable digest, and expected current
digest. The App path never approves or merges its proposal.

The release manager `joshuamyers22` must approve the exact final proposal commit
and merge the PR. **Production promotion** resolves that PR, requires the approved
commit's manifest to match the current private desired state, and revalidates the
upstream evidence before the protected production job is queued. It rejects
stale or dismissed approvals, changes requested, forked proposals, extra changed
files, mismatched digests/run attempts, skipped recovery, and failed cleanup.

The current GitHub plan does not support branch protection for the private
repository. Required review is therefore enforced by the trusted public deployment
workflow before cloud authentication. Private repository permissions themselves
cannot prevent a writer or the release App from merging a PR. Such a merge cannot
satisfy the deployment resolver without the required exact-commit human review.
Upgrading GitHub would additionally enable private branch protection; keep this
workflow check after an upgrade. No private repository code is executed.

The production environment independently requires its configured reviewer, limits
runs to main, disables administrator bypass, and withholds the OIDC job until
approval. The App token and private key are confined to the resolver/proposal job.
The production job and hosts receive no GitHub App credential. The cloud identity
is `research-prod-promoter`, with the application-only permissions documented in
[gcp-identity.md](gcp-identity.md).

## First production release

1. Complete persistent staging acceptance and every isolated recovery exercise.
   Retain the complete passing workflow evidence and independent cleanup readback.
2. Prepare the production Terraform state bucket, identities, image repository,
   private networking, and a byte-preserving copy of the validated immutable host
   image. Keep the existing $250 monthly budget and import it into Terraform.
   Grant the promoter read-only production state access and explicit read-only
   access to the staging image repository. It receives no Terraform state write
   or deployer impersonation permission.
3. Review the full production plan using the accepted digest in the production
   image repository. The repository is initially empty, so do not apply the
   workload resources before the protected image copy succeeds. Keep the notebook
   stopped by default, use the reviewed small production sizing, and preserve
   regional Cloud SQL HA, PITR, backups, private IPs, and deletion protection.
4. Dispatch the proposal workflow with the retained successful run IDs and a
   reason. For the first release, leave expected current digest empty. Review the
   concrete desired-state PR and Terraform plan before approving the release.
5. Approve the exact manifest commit and merge its PR. Dispatch production
   promotion with that PR number and phase `publish`. After separate production
   approval, the workflow verifies the source signature and attestation, copies
   the image with `gcrane`, requires an unchanged digest, and signs the production
   reference. This phase creates no application workloads.
6. Apply the reviewed workload plan, seed nonsecret heartbeat-fixture credential
   documents in the managed secrets, create and verify the pre-migration SQL
   backup, and set `GCP_PROD_BACKUP_REFERENCE`. Dispatch the same reviewed PR with
   phase `deploy`, then approve that protected production run.
7. The workflow re-verifies and copies the same immutable subject, renders current
   Terraform configuration using read-only state, uses gcloud-managed short-lived
   OS Login credentials for every SSH/rsync connection, migrates the database, and deploys control, feed, notebook, and batch with
   the existing `ctl` health, schema, log, release-evidence, and synthetic output
   gates. Cold candidate pulls, including migration preflight, have a bounded
   900-second allowance; control remains live until migration preflight succeeds.
   Normal service health and migration execution deadlines retain their existing
   values. It verifies every role and batch converges to the reviewed digest.
8. Cleanup stops the on-demand notebook and removes its temporary OS Login key
   when one is stored in the profile, including after a failed deployment.
   Federated connections use temporary per-instance certificates managed by
   gcloud; a key-only raw SSH connection cannot reuse that authentication. Retain the workflow's deployment,
   signature/provenance, diagnostics, upstream evidence, and cleanup artifact.
   Record independent GCP readback in the acceptance record.

Production environment variables are `GCP_PROD_PROJECT_ID`,
`GCP_PROD_WIF_PROVIDER`, `GCP_PROD_PROMOTION_SERVICE_ACCOUNT`,
`GCP_PROD_TFSTATE_BUCKET`, and, for deployment, `GCP_PROD_BACKUP_REFERENCE`.
They are identifiers, never downloaded service-account keys or secret values.
Terraform's billing provider retains the named billing administrator's ADC;
production CI never receives billing administration.

## Subsequent releases and rollback

Apply the windows, notice, recovery reserve, emergency timing rules, and evidence
requirements in [the release policy](release-policy.md). Complete a
[release record](release-record.md) for each production change.

Every proposal identifies the expected current digest. The deployment refuses an
unexpected active version. A rollback proposal uses `operation=rollback`, selects
a previously accepted publication/integration pair, and names a distinct current
digest. Each host's previous release must match the reviewed rollback target.
The same protected workflow performs `ctl rollback all --yes`, including the
permanent batch job and its synthetic output check, then checks health, schema,
remote logs, configuration, and convergence. The measured rollback objective is
15 minutes. Use two distinct accepted image digests for the P4.5 live proof; a
same-digest restart does not prove rollback. Keep migration compatibility and the
matching prior configuration available.

The $250 budget is an alert threshold, not a hard spending cap. Notebook usage,
image storage, traffic, restore drills, and batch execution remain variable costs.

The registry copy follows Google's [Artifact Registry copy guide](https://docs.cloud.google.com/artifact-registry/docs/docker/copy-images).
Source attestation verification pins the repository, signing workflow, source
commit, and ref using [GitHub CLI's verification policy](https://cli.github.com/manual/gh_attestation_verify).

OS Login certificate handling follows Google's [SSH connection documentation](https://docs.cloud.google.com/compute/docs/instances/ssh).
