# CI optional-dependency reassessment

The third correction's centralized minimal job passes1,051 tests and skips249,
then fails two new cleanup tests importing `jobs.common.workspaces.hub` because
that environment does not install the optional DockerSpawner package. The first
failure log is retained in private custody and the exact job is bound in
`ci-minimal-dependency-result.json`.

Reassessment distinguishes this packaging boundary from the confirmed runtime
cleanup race. The two tests now use the repository's existing `importorskip`
pattern for that optional dependency. Both new regression files are explicitly
added to the PostgreSQL16/17 joined-journey lanes, which install workspace extras,
so the coverage is present in CI instead of silently disappearing in the minimal
job. No runtime source, readiness/query/revocation gate or provider resource changes.

All27 focused cases pass with the full workspace dependency installed. A separate
controlled import-absence check selects the two tests and produces exactly two
skips with zero failures. YAML syntax and full-workspace lane inclusion verify.
The shared190-test suite remains the third controller's passing local validation;
this follow-up changes only test dependency declarations and CI inclusion.

Current seven-file hashes and the limited validation are in
`candidate-validation-ci-followup.json`. Earlier provenance and failures are
unchanged. Fresh CI remains required before merging or private-GCP execution.
