# REX-005 component qualification — 2026-12-27

P8.5 / REX-005 is implemented and qualified for native PostgreSQL component
engineering. Reports, cache and retention meet the blocking rubric in the
[verification record](research-publication-plan.md). The
[operating contract](research-publication.md) documents user and owner commands.
[PR #152](https://github.com/qtrpartners/jarvis/pull/152) is stacked on REX-004
(PR #151); no merge, staging migration, frozen-image promotion or production
rollout is included.

## Evidence and scope

The [controlled summary](evidence/research/rex005-2026-12-27/qualification-summary.json)
records exact implementation-file hashes, test aggregates, artifact hashes and
cleanup. The final local suite passed **1,036 tests, 15 skipped, zero failures or
errors**, including **38 publication cases**, with real disposable PostgreSQL
**16.12**, distinct native individual logins and actual Python worker processes.
Lint and type checking pass for 108 source files. PostgreSQL 16 and 17 CI previously
passed the native cases; final-revision checks are authoritative on the PR and
repeat the publication suite on both engines with synthetic artifacts retained.

The designated native example retains [HTML](evidence/research/rex005-2026-12-27/report.html),
[PDF](evidence/research/rex005-2026-12-27/report.pdf),
[run manifest](evidence/research/rex005-2026-12-27/run-manifest.json),
[review provenance](evidence/research/rex005-2026-12-27/report-provenance.json),
[source closure](evidence/research/rex005-2026-12-27/source.json) and
[workspace-loss receipt](evidence/research/rex005-2026-12-27/verification.json).
The sample image field is an explicit synthetic test identity, not a newly built
or deployed OCI digest. These tests establish native database enforcement and
source-installed worker/renderer behavior; they do not establish a new GCP image,
Cloud SQL installation or expanded provider acceptance. Those deployment and
integrated research gates remain REX-008. These are engineering fixtures, with
no real market rows, private source-owner labels or prospective evaluation data.

## Blocking outcomes

| Outcome | Observed evidence |
|---|---|
| Configurable immutable HTML/PDF | Real parsed PDF and escaped HTML contain selected text/tables/charts, required values and author/reviewer/time/code/image/lock/runtime/run/snapshot identities; section ordering, A4/Letter, precision/unit/accent, unsupported glyph denial and 30-metric chart pagination pass |
| Independent exact publication | Alice/Bob cannot replace canonical bytes or impersonate authority; self-review, modified sealed bytes, another author's publication, reviewer disablement, revoked approval and expired native lease are denied; repeat publication returns the same record |
| Deterministic cache | A hit skips entrypoint import/computation while re-reading validated database snapshots; UUID/mode changes reuse identity, while code/parameters/seed/lock/image/runtime/source profiles/environment/principal/input correction identities change the key; concurrent equivalent writes return one record and differing results fail |
| Correction and bypass | A real second database publication misses and changes results under explicit restatement; original immutable pins still hit and reproduce; source corruption fails before a hit; bypass and declared nondeterminism neither read nor populate result cache; refresh recomputes and requires agreement |
| Current access | Native table mutation and recovery-certificate insertion denied; Bob cannot read Alice's cache/draft; native source grants, mapping/classification/license changes and identity disablement deny the applicable operations |
| Workspace loss | Delete the actual project, restore reviewed code from the publication, recompute original approved snapshots with cache bypass and regenerate byte-identical HTML/PDF |
| Safe download | Unapproved destination, traversal, relative owner root and existing target denied; Windows drive/alternate-stream/device source paths rejected before recovery writes; a simulated final authorization failure removes only files created by that attempt |
| Expiry and legal holds | Scratch expiry is based on native clock; operator capability, minimum/expiry/deletion rules, live incoming references and ancestor holds prevent unsafe purge; immutable policy versions cannot be weakened through the owner tool |
| Verified recovery | Consistent scoped backup restored into an independent empty database with identical digest and RLS retained; same-database certification, tampering, wrong scope, nonempty target and non-owner backup denied; original payload remains readable on the recovery target after source purge |
| Complete payload expiry | Sealed review copies remain while their draft/report closure is live; a review created after a backup blocks deletion until its exact hash is restored/certified; final purge removes review bytes and full manifest/spec/result metadata while keeping bounded provenance/digest tombstones |

The [retention receipt](evidence/research/rex005-2026-12-27/synthetic-retention-recovery.json)
retains the trusted backup/restore digests and controlled counts. It proves one
expired scratch payload recovers after source purge and a real legal hold blocks
that purge. Separate native cases cover published/regulated reference closure
and stale review backup protection; the receipt does not claim production RPO/RTO.

## Threat and operating review

Owner: platform maintainer; production database operator/source owners retain
approval authority. Review triggers include a publication-schema, renderer,
dependency, source-policy or lifecycle change.

| Boundary or abuse case | Enforced control and evidence | Remaining boundary |
|---|---|---|
| Cross-user read/write or role spoof | Session identity, owner-approved source bindings, forced RLS, no runtime table mutation/DDL, static security-definer search paths; native allow/deny tests | Owner/administrative database access remains privileged |
| Stale permissions or corrected source | Current native grants/policies and source-profile hashes; full approved input validation precedes cache reuse; actual correction/tamper/revocation cases | External source owners must retain immutable snapshots and retire references through their approved process |
| Malicious report configuration | Typed content, escaped HTML, restrictive CSP, no renderer URL fetch or arbitrary HTML execution; font/size/page ceilings and pagination test | Cooperatively reviewed Python remains trusted; this is not hostile-code attestation or DLP |
| Duplicate/changed result or approval | Logical-key/project locks, deterministic conflict rejection, native review seal/lease/revocation, exact-byte publishing and idempotency | No automatic retry after ambiguous response; inspect scoped native ID/run/digest |
| Premature deletion or incomplete recovery | Native policy/minimum/expiry, legal-hold and reference locks, separately privileged recovery certificate, independent restore and exact review hashes | Operator retains certified backup/target through the applicable policy/hold; regional failure and backup cadence belong to existing P6 operations |
| Credential/query-value leakage | Existing credential references, private downloads/backups, safe exception messages and bounded row-free events; retained receipts contain synthetic aggregates and hashes | Production operators must apply the source's access/licensing policy to report/backup content |
| Resource exhaustion or dependency drift | Bounded records, pinned dependency lock/font/source/runtime, 30/60-second statement and five-second lock budgets, explicit failure rather than truncation | Small synthetic tests establish correctness, not production-scale capacity, SLOs or failover |

No production telemetry trend is inferred. Verification found and corrected
migration syntax, fixture identity/calendar assumptions, macOS internal temporary
path handling, review-copy recovery coverage and expired metadata retention.
Each material correction has a focused regression. Native events record bounded
operation/identity/record/digest facts; operators monitor purge refusal states and
authorization/timeout errors without logging source rows.

## Cleanup and release boundary

The owned `jarvis-rex005-pg16` container was removed after zero remaining test
connections. Its temporary databases and SQL roles were contained in its tmpfs.
The pre-existing `singapore-swindler-postgres` and `dgenerationx-postgres` containers
remained running and healthy. No new cloud resources or cloud spend were used.
The canonical checkout, earlier qualification evidence, staging passwords/grants/
charges and frozen JPR-030 pilot were unchanged.

Production retention durations, reviewer/operator assignments, dataset permissions,
owner migration approval and backup schedules are explicit deployment decisions;
no test fixture values become production defaults. P8.6 / REX-006 (per-user
notebook identity, process/home/scratch isolation, quotas, revocation and recovery)
is the next planned implementation item. Integrated multi-user/provider acceptance,
capacity, paging and recurring P6 operating reviews remain open at their own gates.
