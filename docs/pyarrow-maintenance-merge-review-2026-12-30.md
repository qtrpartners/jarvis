# Production-source PyArrow and protected-publisher merge review

Completed decision: Joshua Myers approved both exact-head merges. PR164 merged
at `86f4f25371154ec4eb27a19b4f4d6df6b39e6902` into the maintenance branch;
PR165 merged at `c30b5f2a45ad1b59fe7537c849c462dacc346fc3` into main.
[Owner and merge receipts](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-owner-merge-receipt.json).
The merged publisher now has all50 exact-main checks passing, separately
recorded from its original passing PR checks.
The [prepared one-invocation review](pyarrow-maintenance-publication-run-review-2026-12-30.md)
requires a new bounded publication decision; no dispatch has occurred. The
original pre-merge review below retains its observation time.

The prepared changes are ready for the named owner's exact-head integration
decision. Neither has been merged. This review grants no publication, deployment,
resource start or full DASH-006 acceptance.

| Change | Exact head | Target | Verification |
|---|---|---|---|
| [PR164](https://github.com/qtrpartners/jarvis/pull/164), five-file production-source backport | `b36741c9100ec5fb2f7cc23d29caa75add1e18da` | `maintenance/production-dfdfd15` | All 8 checks pass; three provider SBOMs retain Airflow 3.3.2 and confirm PyArrow 26.0.1; 98 local jobs/operator tests pass |
| [PR165](https://github.com/qtrpartners/jarvis/pull/165), four-file protected publisher | `f815cb87f66a0d25c35c8c11dc78e70f0f3478b1` | `main` | All 50 checks pass; 45 maintenance/release/promotion tests pass; YAML, pinned actions and embedded shell checks pass |

Controlled current check receipts:
[PR164](evidence/research/dash006-pyarrow-progress-2026-12-30/pr164-checks-current.json),
[PR165](evidence/research/dash006-pyarrow-progress-2026-12-30/pr165-checks-current.json).
The [actual backport SBOM selections](evidence/research/dash006-pyarrow-progress-2026-12-30/production-backport-sbom-summary.json)
are CI image evidence; they are not production readback.

PR164 starts from deployed source `dfdfd15aeae0051a100572bd87f5fec6b5ecdb1b`.
Only PyArrow changes resolved version, from 25.0.1 to 26.0.1. The application,
Airflow 3.3.2, migrations, infrastructure and other resolved dependencies retain
their original versions. The installed-wheel smoke check includes normal Brotli
Parquet round trips through Arrow, pandas and Polars.

PR165 adds a separate manual main-only publisher. Before cloud authentication it
requires the exact merged PR164, named owner, all eight source checks, clean frozen
source/tree/lock and successful CI for the exact trusted main builder. The
[staging protection receipt](evidence/research/dash006-pyarrow-progress-2026-12-30/maintenance-staging-protection.json)
confirms required reviewer `joshuamyers22` and disabled administrator bypass.
The inspected existing WIF provider restricts repository/owner identity,
`environment:staging` and `refs/heads/main`; the prepared workflow adds no IAM
grant or protection change.

The publisher builds once, limits the raw image to 8 GiB before pushing a unique
tag, then tests and scans the actual immutable registry digest. It retains the
existing HIGH/CRITICAL scan policy and pinned signature/provenance verification.
Provenance identifies the legacy application source and trusted main builder
separately. The pinned cosign v3.0.6 implementation was checked for the explicit
predicate URI and statement format consumed by the parser. The parser consumes
successful CLI verification output and does not replace signature verification.

The real protected OIDC/registry/signature invocation has not run. A successful
code merge or synthetic test does not establish that end-to-end path. Its first
invocation needs a separately bounded owner approval and staging environment
review. The new schema-2 maintenance evidence is deliberately rejected by the
ordinary schema-1 release resolver; reviewed maintenance staging/promotion
consumers and production approval are still required. This workflow does not
start a VM/Cloud Run execution or automatically trigger ordinary staging tests.

PR163 was separately owner-approved and merged at
`22c6a522ccf23e03a2e654106caa83e554e9c5f4`. GitHub marks alert 245 fixed on main,
with no dismissal. [Owner/merge receipt](evidence/research/dash006-pyarrow-progress-2026-12-30/pr163-owner-merge-receipt.json).
The referenced production image's bound SBOM still contains PyArrow 25.0.1;
deployed exposure remains open. Control/feed active image identity, recovery
applicability, protected desired-state review and deployed health/readback remain
unverified. An affected 25.0.1 image is not an approved safe rollback.

The owner selected preparation of this publication path, which did not authorize
these merges or a publication run. Requested next decision: integrate PR164 and
PR165 at the two exact heads above using normal merge controls. No admin bypass,
publication dispatch, production promotion, new client lease or security waiver
is included. [Release policy](release-policy.md) preserves named review and
separate protected production approval. Windows remains held and required;
patched-image Safari/full remaining browser cells and full acceptance remain open.
