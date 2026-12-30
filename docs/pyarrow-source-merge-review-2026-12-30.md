# PyArrow source-patch merge review

Completed decision: Joshua Myers approved merging the exact `db3915a` head below.
PR163 merged normally at `22c6a522ccf23e03a2e654106caa83e554e9c5f4` on
2026-12-30 at 14:16:02 UTC. GitHub alert245 is fixed on main, not dismissed.
[Scoped owner and merge receipt](evidence/research/dash006-pyarrow-progress-2026-12-30/pr163-owner-merge-receipt.json).
Production remediation remains open. The original pre-merge review follows;
[PR164/PR165's current merge review](pyarrow-maintenance-merge-review-2026-12-30.md)
supersedes its preparation status.

Exact subject: [PR163](https://github.com/qtrpartners/jarvis/pull/163),
`db3915ace1c13865787c54bbeff3419f71099425`, six files. All50 checks pass;
[controlled receipt](evidence/research/dash006-pyarrow-progress-2026-12-30/security-pr163-checks.json).
Technical recommendation: ready for the named owner's source-integration decision.
No formal GitHub approval or merge has been submitted by the agent.

The project minimum/lock changes from PyArrow25.0.1 to26.0.1; no other resolved
package changes. Normal Brotli Parquet tests preserve nullable strings, decimal
and timezone data through Arrow, pandas and Polars. The old25.0.1 image is rejected.
The actual provider/profile smoke path checks installed wheels, not just metadata
in the source lock. Each image retains bounded profile/identity evidence.
Workflow permissions stay contents:read; existing HIGH/CRITICAL scans, SBOM,
signature/provenance and production approvals remain blocking. No new cloud
credential, IAM authority or deployment trigger is introduced.

The first focused Firefox native-load job timed out logging an additional viewer
in after its initial two-viewer and release cases passed. One exact-head targeted
repeat passes. The original failure remains retained and unclassified, not
relabelled as a fixed application bug or a passed first attempt. All other
checks, including three provider image/security jobs, pass.
[Scanned SBOM selections](evidence/research/dash006-pyarrow-progress-2026-12-30/scanned-provider-sbom-summary.json)
confirm26.0.1. These are actual CI merge-source image records, not deployed images.

Merging repairs main's future source/build baseline only. GitHub may automatically
resolve its default-branch dependency alert; that does not close deployed exposure.
Production still references a bound SBOM with25.0.1 and Airflow3.3.2.
[Draft PR164](https://github.com/qtrpartners/jarvis/pull/164), exact
`b36741c9100ec5fb2f7cc23d29caa75add1e18da`, passes all8 checks and three
provider-image scans, retains Airflow3.3.2, and has98 local tests passing.
Its [SBOM selections](evidence/research/dash006-pyarrow-progress-2026-12-30/production-backport-sbom-summary.json)
confirm26.0.1/3.3.2. The owner selected preparation of a protected maintenance
publication path, granting no actual publication/deployment or resource start.
That path and exact release approval are still being prepared.

This review does not approve PR160's dashboard features, close missing native
client cells, authorize an Airflow3.4 production migration or grant full DASH-006
acceptance. Support policy and scoped operations/load/recovery document decisions
are separately owner-approved. Deployment repair/containment, exact artifact
identity/scan/provenance, current live image inventory and health/synthetic checks
remain required by [release policy](release-policy.md).
