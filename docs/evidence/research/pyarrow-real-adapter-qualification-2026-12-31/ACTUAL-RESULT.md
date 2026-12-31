# Actual result — approved adapter qualification setup

**Setup FAILED at repository IAM; runtime qualification NOT RUN. Cleanup PASS.**
The approved phase began at2026-12-31T23:08:43.363096+00:00. The first required failure
was HTTP400 INVALID_ARGUMENT when applying the exact expiring repository reader
grant: **“Can't set conditional policy on this resource.”** Direct repository
policy readback confirms the rejected task member was absent. No IAM fallback,
repeated grant or replacement phase occurred. The earlier frozen proposal remains
unchanged; its preparation results are not live adapter evidence.

Three task service accounts, four exact custom roles and a private empty bucket
were created. Two bucket grants and the scoped project operations grant succeeded;
the repository grant was rejected. **No VM/disk/job was created, no VM started,
no key was registered, no native authentication occurred, and neither the worker
nor independent supervisor ran.** No original production resource was changed.
[Structured actual result and bounded receipt hashes](ACTUAL-RESULT.json).

Cleanup removed the three successful grants with current etags, deleted the empty
bucket, three accounts and four roles, and verified their absence/inactive state.
One immediate GET after the host-account DELETE still returned the account, causing
an operator assertion failure. That failure is retained. A later GET returned404;
DELETE was not repeated. Remaining owned cleanup continued with each first delete.
Provider custom-role recovery-retention records remain deleted/inactive, not
physically erased. Local key files/empty socket directories are removed; OSLogin
readback confirms this key was never registered. No native listener was started.

An independent GET-only process verified cleanup and original containment over
**216.797960 real seconds / ten observations**.
All four never-created VM/disk pairs and the job remained absent, all task accounts
and bucket absent, custom roles inactive, task project/repository members absent,
original VMs stopped/protected with unchanged identities/attachments/networks/tags/
metadata and the same idle batch. No operation or read outcome was inferred from
client latency. There were23 captured mutation requests:22 accepted and one rejected;
no Compute/Cloud Run LROs exist for this phase.

The USD1.50 phase/USD10 cumulative limits are unchanged. All prior/full failed-phase
worst cases are retained at **USD9.6427833450**; this is a reservation, not a final
bill or a claim that unused VM time was billed. The one phase is consumed under
its stop-on-first-required-failure/no-retry rule, despite zero VM starts.

Cause is confirmed by the provider response and the [supported-services table](https://docs.cloud.google.com/iam/docs/resource-types-with-conditional-roles),
which includes Compute Engine, Cloud Run, Storage and Resource Manager but excludes
Artifact Registry for resource-policy conditions. Standard repository-specific
roles are [documented by Artifact Registry](https://docs.cloud.google.com/artifact-registry/docs/access-control#granting-repository-specific-roles).
The [separate corrected proposal](../pyarrow-real-adapter-iam-corrected-2026-12-31/REVIEW.md)
changes only the repository grant's expiry mechanism and requires a new explicit
owner decision. It is not an applied fallback.

PR174 remains at9fa9d823fdcbf125386b1734e305a238676806d6 with50/50 CI passing.
Source/local evidence remains distinct; live control-path qualification, original
repair/application activation and production release approval remain blocked.
Finding OPEN; original2027-01-02T01:19:15Z remediation deadline unchanged. No source
merge, production boot/write/deploy or full DASH-006 acceptance is granted.
