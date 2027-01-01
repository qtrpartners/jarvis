# Maintenance publisher: fresh provenance receipt handoff

Publish-only [run53147022761](https://github.com/qtrpartners/jarvis/actions/runs/53147022761)
failed after the protected production approval and successful source registry
signature verification. No image copy or destination signing ran. Original-host
deployment was excluded and skipped; the GCP copy rehearsal never started.
Credential post-cleanup succeeded. Read-only checks confirm the destination
manifest remains absent and the original VMs/data disk/batch remain contained.
The failed result is not relabelled as a successful publication.

The actual failed artifact contains
`verified/subject/reverified/bundle-verification.json`. The promotion CLI calls
`verify_evidence(manifest, evidence_root / "verified")`; the subject verifier
then writes its fresh receipt beneath `subject/reverified`. The workflow tried
to copy `evidence_root/subject/reverified/bundle-verification.json`, omitting
the first `verified` directory.

The workflow now copies the exact fresh receipt from the CLI's real output
layout in the pre-credential evidence step. A missing receipt fails before the
OIDC exchange. The later source registry signature check remains mandatory.
There is no retained-receipt fallback, broader path search, changed trust root,
new signing identity, rebuilt image, scope expansion or deploy-gate change.

A producer/consumer regression invokes the actual promotion CLI with retained
archive data and explicit upstream boundary fixtures, then executes the real
workflow `cp` command in a temporary shell. It reproduces the original path
failure, checks byte-exact receipt handoff, rejects missing fresh evidence even
when the retained receipt is present, and checks the pre-credential position.
The existing real Cosign acceptance/rejection controls remain in the same
Ubuntu host-CLI job. Locally106 tests pass; six real-Cosign-dependent cases are
skipped because that verifier is unavailable locally. Full exact-head CI must
clear before source-only merge review.

The prior single proposal and publisher dispatches are consumed. This source
fix does not grant another dispatch, registry copy or GCP start after the
required failure. A reviewed lease amendment, new exact desired-state review
and protected production approval are required before retrying. The existing
two-hour GCP start is unused; its resource/cost/time conditions are unchanged
unless a named owner explicitly amends them. Both production deployment gates
remain closed, and the critical finding remains OPEN with the existing
`2027-01-02T01:19:15Z` deadline.
