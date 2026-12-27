# Managed research profile jobs

This module owns optional profile-specific GCP Cloud Run Job definitions and
narrow notebook-executor grants. It does not alter existing application jobs or
notebook hosts. See [`docs/research-profiles.md`](../../../docs/research-profiles.md)
for the image, PostgreSQL migration, accounting and acceptance contract.

Supply exact Artifact Registry image digests, the existing private network and
subnetwork, reviewed non-secret runtime configuration, execution identity and
executor identity. Initialize with the committed lock, validate, test and review
a saved plan before applying. Preserve every ledger charge across deployment and
rollback. Destroying a job definition is not permission to delete its data.

Use `synthetic_qualification=true` only for the owned stage/dev reproduction
fixture. It is rejected in production. Never use this fixture flag on a real
market workflow or treat its local synthetic database as cloud-source acceptance.
