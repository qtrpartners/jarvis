# REX-004 qualification record — 2026-12-27

Status: implementation and local component verification complete; native GCP
qualification and cleanup are pending the separate staging/budget approval.
**P8.4 remains in progress.** The [contract](research-governance.md) defines the
blocking outcomes and operating boundaries; the [staging plan](research-governance-staging-plan.md)
defines the remaining live work. This record is ordinary engineering evidence,
not prospective-evaluation evidence or independent security/source-owner approval.

## Verified implementation

Native PostgreSQL tests use individually authenticated roles with distinct
credentials, synthetic publications and an isolated authority database. They
exercise actor/environment/source binding, classifications and referenced fields,
read-only native grants, restricted/unknown denials, exact/expired/revoked owner
approvals, bulk/export destinations, immutable receipts, source session termination,
partial revocation and resume, trusted empty-target audit restore and safe RLS
aggregates under a non-superuser owner. Other users remain isolated and operational.

Observability tests cover own-charge projections without raw-ledger access,
freshness/quality, unavailable mounts, missing/future/stale/invalid observations,
operations-only facts and scoped rate/cost comparisons. Native timing tests use
the GCP container Started condition rather than execution provisioning time.
GCS fault tests verify exclusive publication, generation-scoped rollback and
explicit unresolved uploads. Qualification safety tests preserve an ambiguous
child reservation and reject an unauthorized execution context.

The [local Linux meter aggregate](evidence/research/rex004-2026-12-27/local-meter.json)
records the exact meter source hash, pinned Python image, native timestamps,
nonroot identity, 1 CPU/2 GiB allocation and actual cgroup v2 CPU/memory counters.
This is local arm64 Linux evidence, not a GCP runtime/image or billing receipt.
Unavailable/unlimited v1 limits remain unknown while available use is retained.

The final full local suite passed **959 tests with 15 skips** in 124.85 seconds.
Ruff, mypy over 100 source files and actionlint passed. The full suite needs host
subprocess/local PostgreSQL socket access; a preceding sandbox-restricted repeat
was stopped after permission errors. No sandbox failure is counted as passing.
GitHub's PostgreSQL 16/17 governance jobs passed on initial implementation commit
`c466e0c`; final-commit CI status is reported in
[PR #151](https://github.com/qtrpartners/jarvis/pull/151). The branch is stacked on
REX-003 PR #150; neither PR is merged by this work. Owned local test containers
are removed after evidence preservation; the user's original containers remain.

## Open live gate

No REX-004 Cloud Build, workload, service account, SQL database/login, secret,
IAM binding or admission projection has been created. No REX-004 cloud spending
has been authorized or incurred during preparation. Read-only discovery confirmed
the existing private staging SQL instance and four original running hosts.

The remaining acceptance requires the exact frozen candidate, individual native
secret/object IAM denials, verified-TLS query/export and revocation, actual
protected shared charges, isolated audit restore, independent native billing
measurements within 10%, retained supply-chain evidence and complete owned-resource
cleanup. Test price fixtures and internal reservations do not satisfy the native
cost gate. Do not promote this record to accepted until those receipts exist.

Existing SQL passwords, worker grants, reservations and the frozen JPR-030 pilot
are preserved. Native AWS/Azure expansion, real source-owner classifications,
per-user notebook tenancy and independent production acceptance remain separate
gates. No provider maturity is advanced by local tests.
