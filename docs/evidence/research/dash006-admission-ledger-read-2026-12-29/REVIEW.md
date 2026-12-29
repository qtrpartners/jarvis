# One read-only admission/session check

Completed outcome: the grant is consumed; the read used stage rather than the
retained native dev scope, so no daily quota conclusion is valid. Bob failed
without an admission attempt. VM stopped/original policy restored; usage8475s.
See the [result](../dash006-admission-ledger-read-result-2026-12-29/REVIEW.md).
The preparation and approval below are historical.

Owner approved one manifest-bound250-second read-only start, keeping all caps.
The [receipt](owner-start.json) and [context](owner-start-context.json) bind the
review below; no automatic retry, browser/publication/backup action or source
change is included. The preparation status below is historical.

**Prepared and frozen; one additional start approval required.** The [completed
cleanup](../dash006-cleanup-recovery-result-2026-12-29/REVIEW.md) verifies resource
teardown, publication failure at admission and an oversized dump. The [local test](
../dash006-admission-denial-diagnosis-2026-12-29/REVIEW.md) reproduces uncaught
ResourceError as500 and a proposed typed catch as503. The original GCP500 is still
not conclusively correlated. No further browser retry is proposed.

Start the same retained VM once, stop the Hub and backup timer, then read only:

- Stage admission counts and reserved CPU/memory totals grouped by December28/29
  and resource class; active count, catalogue/module fingerprints and derived
  first/last reservation timestamps.
- Synthetic Alice/Bob session status/count and presence of an admission attempt,
  restricted to the original Chrome run18:41:20–18:47:58 UTC.

PostgreSQL transactions are READ ONLY with5-second statement timeouts; Admission
initialization is disabled. No labels, account names, session IDs, source/query
rows, credentials or raw error messages are exported. No allocation/finish, quota
or charge reset, publication, browser, fixture change, dump or backup action runs.
All databases, charges, quotas, policies, backups and the50MB guard remain intact.
Finally stop/read back the VM and restore original1800-second STOP/no restart.

| Bound | Proposed request |
|---|---|
| Additional starts |One;13 consumed,14 maximum total|
| Provider hard stop |250 seconds, same VM|
| Read launch deadline / command limit |100 /45 seconds|
| Separate stop/readback reserve |120 seconds|
| Worst aggregate reservation |8384 +250 +120 = **8754/9000 seconds**|
| Total incremental cap |**USD2.35 unchanged**|
| Browser/publication/backup retry |None|

The retained9000-second price model remainsUSD2.31300124, not an invoice; existing
allocations remain. This grants no paid CI, billing/IAM/firewall change, new VM/disk,
source change, automatic retry, qualification, merge or owner acceptance.
The prior approval was for one cleanup start and is consumed. No receipt, claim
or run exists for this plan. Approval must bind this manifest before run creation.

Ten focused tests and Ruff pass ([verification](VERIFICATION.md)). Tests cover real
SQLite unchanged-file proof, native PostgreSQL integral sums/read-only order,
unsafe/missing paths, scoped approval and output exclusion. Preflight rechecks
all50 exact-head CI checks, candidate4e099c1, frozen file hashes, successful cleanup
execution/hash/8384s and exact stopped VM timestamps. This can confirm quota and
session correlation; it cannot recover the missing original500 stack or route.
Windows remains held and Safari automation Disabled.

Manifest SHA256 `fa71681582262422a862a4ccfc0b211a5cc0d949543b1c2f79fc6b7a131a0433` ([manifest](manifest.json)).
Archive SHA256 `5d28174281fb24b5ea02ac1a38f7aadeaf55d5fe14b7c45d9b54a99a4f19c0dd` ([source](prepared-read-source.tar.gz)).
Six frozen files plus manifest; no credentials, private log or backup contents.
