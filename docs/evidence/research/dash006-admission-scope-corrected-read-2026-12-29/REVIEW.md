# One corrected read-only admission check

Completed outcome: this grant is consumed. The native dev ledger confirms daily
quota exhaustion and matching base/managed catalogues. VM stopped/original policy
restored; usage8573/9000s. See the [result](
../dash006-admission-scope-result-2026-12-29/REVIEW.md). Preparation below is historical.

Owner approved one manifest-bound250-second corrected read-only start, keeping
all caps. [Receipt](owner-start.json), [context](owner-start-context.json).
No automatic retry or workload/publication/browser/backup/source action is included.
Preparation below is historical.

**Prepared/frozen, approval required.** The [first metadata run](
../dash006-admission-ledger-read-result-2026-12-29/REVIEW.md) used the wrong scope:
Codex queried stage, while the retained native configuration uses dev. It could
not diagnose daily usage. Bob's failed session without an admission attempt is
confirmed, but its precise exception is still unknown. No correction was executed
under that consumed grant.

This version derives scope from the actual runtime **HubConfig.environment** and
asserts dev, as required by native policy binding. It rejects an absent resource
scope instead of treating it as zero usage. It reads only dev-scoped
operational metadata: December28/29 per-class counts/CPU/memory totals, active
count, registered base/managed catalogue match and fingerprints, derived first/last
reservation times, and original-run Alice/Bob status/count/attempt-presence.
No labels, account names, IDs, dataset/source/query rows or raw error text are
exported. PostgreSQL READ ONLY/5s statement timeouts and disabled initialization
remain. The [scope reference](scope-binding-reference.json) records the inspected
configuration and native binding; no configuration contents or credentials appear.

| Bound | Proposed request |
|---|---|
| Additional starts |One;14 consumed,15 maximum total|
| Provider hard stop |250 seconds, same retained VM|
| Read launch deadline / command limit |100 /45 seconds|
| Separate stop/readback reserve |120 seconds|
| Worst aggregate reservation |8475 +250 +120 = **8845/9000 seconds**|
| Total incremental cap |**USD2.35 unchanged**|
| Allocation/finish/reset/publication/browser/backup actions |None|

Start only the existing VM, stop Hub/backup timer before reads, then stop/read back
and restore original1800s STOP/no automatic restart. Preserve all charges, quotas,
policies, databases, backups and50MB guard. No new snapshot, billing/IAM/firewall
change, new resources, source change, paid CI, automatic retry, qualification,
merge or owner acceptance. Windows held, Safari automation Disabled.

**18 tests and Ruff pass.** Regression tests prove actual config wins over the
external stage label, reject wrong/unregistered scope, and verify scoped query
isolation. Native PostgreSQL Decimal/read-only ordering, unchanged SQLite hash,
missing/wrong approval and safe output controls remain. Preflight binds8475s,
the prior execution/hash/safe stop, exact VM timestamps,50 exact-head CI checks
at4e099c1 and every frozen file. [Verification](VERIFICATION.md).
The previous approval explicitly covered one start and is consumed. This requests
one new start with no cap increase; no receipt, claim or run exists now. It can
establish real quota/catalogue state, but cannot recover a missing historical500
stack or URL. Fresh snapshot readiness remains a separate open gate.

Manifest SHA256 `f8c82ab2cb0873f7b7ea1521f7af5020c92fe0a51f7f84087122c2347ca5c8be` ([manifest](manifest.json)).
Archive SHA256 `d43edd72c0d639e3b9ecdcd9078bbee39afee19462935bb329e80f2da3542fb3` ([source](prepared-read-source.tar.gz)).
Seven frozen files plus manifest; no secrets, profiles, private logs or backups.
