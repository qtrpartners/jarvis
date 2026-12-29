# Controlled updated-viewer diagnosis

See [diagnosis and correction](../../../dashboard-viewer-reopening-diagnosis-2026-12-29.md).
The original updated-viewer failure remains a failure. The fresh-context result
is a diagnostic comparison; the product correction has not been qualified on GCP.

`review-manifest.json` binds the original ten diagnostic sources. The eleven-member
source archive adds only the same-lease transport-resumption source, bound in
`source-index.json`. Readable `.py.txt` files preserve the observer, its tests,
browser driver and transport resumption. No raw logs, client configs, credentials,
private backups, SQL dumps or browser profiles are included.

`first-transport-execution.json` retains the failed setup/stop attempt.
`recovered-execution.json` inherits those error fields, then separately records
the diagnostic failure, final observer removal and verified cleanup. These are
one provider start, not two. No earlier evidence file or manifest is replaced.

`disposition.json` binds the product files and local validation before candidate
CI. Native browser checks and exact-candidate private-GCP qualification remain
required; owner acceptance is false.
