# PR160 technical merge review

Latest observation after15:27 UTC: PR160eb15fc0 has all50 checks passing.
[Actual native-suite summary](evidence/research/dash006-pyarrow-progress-2026-12-30/dashboard-eb15fc0-native-summary.json)
records each Linux browser's8 passing tests, confirmed network-change POST
regression and clean owned-resource cleanup. The artifacts identify the actual
CI merge86007f5 separately from the reviewed PR head. These are dated Linux
functional results; patched macOS/Safari/private-GCP qualification remains open.
PR164/PR165's approved merges are complete; production publication/remediation
and PR160 merge/full acceptance remain separate pending decisions.

Latest status — December30 after15:00 UTC: PR160eb15fc0 has47 checks passing and
three native dashboard checks running. It includes PyArrow26.0.1 and subsequent
test-only kernel-survival/network-isolation changes. PR163's approved source
repair is merged; GitHub marks main's alert245 fixed, while deployed exposure
remains open. [Maintenance review](pyarrow-maintenance-merge-review-2026-12-30.md).
No patched-image macOS/GCP/Safari pass or PR160 merge approval is claimed. The
supplement and original46add40 review below retain their historical scope.

Current supplement — the [patched dependency and exposure review](evidence/research/dash006-pyarrow-progress-2026-12-30/REVIEW.md)
supersedes the old head/status below. PR160 is22ded14 with fresh CI pending; the
source/lock floor is patched26.0.1. PR163 independently repairs main's dependency
baseline. Production still references25.0.1, and native notebook fixture failures
are retained. The critical release hold, named review and full acceptance gates
remain open. The original technical review below is scoped to46add40.

Reviewed subject: head `46add404b976d3401d9ae0ba832802b66f2c1bb1`, base
`b27290f1f72a8fc8d67265fe7f82706b4f1682e2`. Technical disposition: **hold the
release recommendation pending the critical inherited dependency finding and
named owner review**. No merge, readiness toggle or formal GitHub approval is made.

The complete paginated file inventory contains122 paths, including five runtime
modules, seven regression-test files and two workflows. The first100-file view
omitted runtime files; this review uses the complete inventory and actual base/head
diff. PR remains draft/open; GitHub reports MERGEABLE/CLEAN, all50 checks pass and
there are zero formal reviews. Main branch reports no legacy branch-protection
record; that does not waive the project's owner/release review requirements.

## Runtime and verification findings

The changed handlers recheck current native release/session authority before
redirecting or restarting a viewer; cleanup retains spawner/session generations
and claims stop before asynchronous proxy deletion. Same-account admission races
wait within the original deadline, while current replacements/foreign bindings
are denied. ResourceError is translated to bounded503 after current grant/capacity
checks, preserving403/429 and retained charges. Persistent viewer recognition lets
retired dashboard routes deny403/503 before the canonical Hub fallback; ordinary
non-dashboard routing remains under the original handler.

Reviewed regression evidence covers stale GET versus authorized POST, cleanup/
spawn deadline sharing, revocation while waiting, foreign/current replacement
protection, disappearing native claims, real daily resource denial, fallback
registration/foreign-Host handling and independent native403 versus old-route
denial. The current-tree Linux native cases and exact-candidate macOS GCP Firefox/
Chrome flows pass. The [full GCP result](evidence/research/dash006-current-gcp-pass-2026-12-30/REVIEW.md)
records actual update/rollback/native denial, persistent revocation and cleanup.
No additional blocking runtime-code finding was identified in these inspected paths.

The PostgreSQL16/17 integration workflow includes the new regression files. The
macOS26 paid-runner conditional remains in source, but its task-owned activation
variable is absent and the current standard macOS26 check passes. No paid CI is
started by this review. Functional shared-runner load is not capacity acceptance.

## Critical inherited dependency finding

GitHub opened **Dependabot alert245** at2026-12-30T01:19:15Z for direct runtime
`pyarrow` in `uv.lock`. The lock pins **25.0.1**; the advisory lists
`>=0.14.0,<26.0.1` as affected and **26.0.1** as first patched. Severity is critical;
the advisory is not withdrawn. [Alert](https://github.com/qtrpartners/jarvis/security/dependabot/245),
[advisory](https://github.com/advisories/GHSA-9v8h-qqgm-4m35).

This PR changes no dependency lock, so the finding is inherited, rather than a
new version introduced by the five runtime edits. The prior passing CI predates
the newly opened alert and does not close it. The exact runtime artifact's package
inventory/exposure and patch compatibility still need security/platform triage.
Do not relabel the completed old-image functional evidence as a patched-runtime
qualification. A patched lock/image changes the qualified baseline and requires
its applicable checks and qualification. No exploit or vulnerability replay was run.

Static follow-up matches the candidate lock to the base-image source lock and the
qualified profile lock: all have SHA256
`a7a7c95388e4f0c5c6d4ae03f7bc125a8dc290cd79b795cdb48cd457a352be7c`, pinning
PyArrow25.0.1. The Docker recipe installs that frozen root lock and the core profile
requires PyArrow. Source has normal Parquet reads through PyArrow; the Snappy
writer default does not establish that other compressed inputs cannot reach the
reader. This is stronger static provenance, not a new read of the actual image's
installed package inventory or proof of advisory reachability. Remediation and
the release hold remain open; no code, lock or image was changed.

Four other open medium alerts concern Bleach, Pillow (two manifests) and Airflow
connection-extra redaction. They remain inherited owner/security tracking items;
none is dismissed here. No dependency is changed by this review.

## Accountable decisions

Security/platform should prepare the patched PyArrow baseline and applicable
compatibility/image/qualification plan, or supply an explicit scoped security
disposition. Joshua Myers must review the operations/support/evidence boundaries
and make the normal code-integration decision. A decision to integrate the code
separately would not promote the vulnerable baseline or waive remaining browser,
capacity/physical-recovery or full owner-acceptance gates. The recommended full
release state remains blocked; no final owner acceptance request is made here.

The [isolated Safari client attempt](evidence/research/dash006-isolated-macos-local-result-2026-12-30/REVIEW.md)
installed the guest but did not reach verified native browser control; it adds no
GCP/browser acceptance claim. Cleanup is independently verified. Candidate source
remains46add40, all50 checks pass and zero formal reviews remain. The security and
named owner merge/release dispositions above are unchanged.
