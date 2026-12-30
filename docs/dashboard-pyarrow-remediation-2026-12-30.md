# DASH-006 patched dependency baseline

The [PyArrow patch and controlled validation](evidence/research/dash006-pyarrow-patch-2026-12-30/REVIEW.md)
replace25.0.1 with26.0.1, require the patched minimum and verify normal Brotli/
Parquet compatibility inside each image smoke run. Other resolved dependencies
remain unchanged. The exact patched-head CI/image matrix is pending.

The critical finding remains open until exact-artifact scan and reviewed deployed
repair/removal or proven containment satisfy the release policy. Historical
46add40 Firefox/Chrome GCP passes and the legacy local Safari component pass do
not qualify the new image. No current production-support or full-owner-acceptance
claim follows from the lock change.

Next: finish patched CI/image evidence and security scan, inventory affected
deployed artifacts, prepare the exact candidate and resource lease, then run the
full native Safari Hub/release/revocation/recovery path. Complete other required
client/version decisions and named owner review of operations/load/recovery
boundaries before merge/release review and explicit full acceptance. Windows
remains held; no new GCP/VM start is granted.
