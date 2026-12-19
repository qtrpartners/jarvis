# First staging image publication and live batch validation

`staging publication` is a protected, manually dispatched publisher for the
staging registry. It uses the dedicated staging CI service account and the
existing staging OIDC provider, without production variables or identities.

## Publish

Configure `GCP_STAGING_IMAGE` from Terraform's `image_repository` and
`GCP_STAGING_CI_SERVICE_ACCOUNT` from `github_oidc.ci_service_account`. The other
project/provider variables are shared with the existing staging acceptance gates.

Merge reviewed source, wait for CI to pass on its exact `main` commit, then
manually dispatch `.github/workflows/staging-publication.yml` with ref `main`.
Approve its normal protected-staging deployment. The job checks the exact source
CI result before cloud authentication, builds/publishes one uniquely tagged
candidate, and uses the returned digest for every later operation:

- pull and smoke all runtime roles;
- generate the SPDX SBOM and enforce vulnerability/secret scans;
- sign and reverify the digest with the publisher's exact keyless identity;
- generate signed build provenance and attach it to the same registry subject;
- retain `gcp-release-COMMIT` evidence for 90 days, including hashes, the source CI
  result, signature verification, provenance, scan report and smoke output.

Tags identify the source SHA, run and attempt for discovery. Deployments and tests
use `IMAGE@sha256:DIGEST`. No downstream workflow rebuilds the accepted candidate.
An unsuccessful publication is not an accepted release even if its image already
exists in the registry; its partial evidence is retained separately.

## Validate the batch path

A successful staging publication automatically starts `staging integration`,
which requires its own normal staging approval. It validates the upstream run's
repository, success, publisher path and source SHA; resolves exactly one passing
release manifest; checks out that exact source; and reverifies its digest against
an allowlisted publisher certificate identity. The only trusted publishers are
`release.yml` and `staging-publication.yml` on this repository's `main`. A staging
publisher's image must belong to a staging project.

The existing live gate then creates an ephemeral Cloud Run Job, runs its
success/failure DAG cases, checks result and completion-marker semantics, requires
new remote log objects for both cases, and deletes the job. Retained acceptance
evidence must bind the same image digest and source commit and report cleanup as
successful. See [staging integration](staging-integration.md).

The workflow also supports manual retesting with the successful publisher run ID.
It will not accept an arbitrary workflow's passing artifact or a mismatched
signing identity. Neither publication nor batch validation provisions persistent
VMs, Cloud SQL or production resources. Networking, host images, SQL, deployment,
and restore acceptance retain separate gates and the approved staging budget.
