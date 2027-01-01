# PR179: source-only provenance handoff repair

Review candidate: [PR179](https://github.com/qtrpartners/jarvis/pull/179),
head `dedb76d15c72055e890dbaae0527689daf6a4a8c`,
tree `51ffd1c70b1cc8b88f24bacf7638bb5188f1bad3`,
base `293f4e32e8e0bc782242dea6d1f0a530bc8e41be`.
The four-file diff changes one workflow receipt handoff, adds its regression
tests to the existing Ubuntu trust gate, and records the failure boundary.

The workflow consumes the CLI's exact fresh output path. It copies the receipt
in the pre-credential verification step, so missing evidence now stops before
the OIDC exchange. It preserves the later source registry Cosign verification,
all upstream evidence checks, image subject, trust roots, protected reviews,
workflow permissions and closed deployment gate. There is no image rebuild,
retained-receipt fallback, broader path search, runtime dependency change or
GCP adapter change.

The regression runs the actual promotion CLI with retained archive data and
explicit upstream boundary fixtures, then executes the workflow's real shell
copy command. Against the old workflow it produced two failures and one pass.
The repaired workflow passes the positive byte-exact handoff and refuses a
missing fresh receipt even when an older retained receipt exists. A separate
case verifies the handoff precedes credentials and leaves registry verification
mandatory. These tests exercise file handoff; their upstream fixtures are not
live publication evidence.

An additional offline replay uses the fresh receipt from the actual failed
publisher artifact with the corrected workflow's exact command. It copies the
bytes unchanged, receipt SHA-256
`45d6386e4a5088412e0549c741c3a19353b7a3f63f36a119140c06491b1981f5`.
No credential exchange, registry mutation or GCP start occurs in this replay.
The tested synthetic PR merge `c68a3a9976d5678f3b6d7cc665fd7e0224375ce4`
has exactly the reviewed base/head parents and tree `51ffd1c70b1cc8b88f24bacf7638bb5188f1bad3`.

Local selected tests: **106 passed, 6 skipped** because local Cosign is absent.
The actual Ubuntu host CI
[trust gate](https://github.com/qtrpartners/jarvis/actions/runs/53148269813/job/164581386846)
passes **54 tests, no skips**, including real Cosign acceptance/rejection controls
and the new handoff regression. Ruff, formatting and diff checks pass.

All **50 exact-head checks pass** across **12 successful workflows**. Eleven
workflows pass on attempt 1; research integration passes on attempt 2 after
rerunning only the failed Firefox job on unchanged source. Its eight tests
pass in 709.90 seconds. The first research-integration attempt has a
Firefox ten-viewer login failure. Its two-viewer journey passes; the failed
ten-viewer artifact records Alice opening a dashboard and Bob's login document
loading without any subsequent login POST. The Hub remains running and fixture
cleanup passes. The observation does not establish why the browser failed to
submit. Preserve that failed attempt and any later standard CI rerun explicitly;
do not call the entire suite a first-attempt pass, infer a server regression,
or treat the rerun as browser/provider acceptance. The verified retry artifact
18406533787 has SHA-256
`c5c1c48613f6d1ee6ecc06ed6f6b940333121a697da03f094e6902390c190c6e`.
Both its two-viewer and ten-viewer cases pass, Bob's login POST is observed, and
all task containers/networks/home images are removed with no cleanup errors.
The failed first artifact 18405811439 remains retained separately, SHA-256
`1066098feb05bb10c3b97051607b7e0c275baf9337dde747c8408097e58a83fb`.

Source-only integration is recommended for this focused publisher repair;
all required exact-head checks now pass, the worktree is clean, and the PR is
mergeable. The named owner must approve this exact head after seeing the final
check/attempt record. Merge only as a normal two-parent merge with
base and head above, preserving the reviewed tree. No squash/rebase, admin
override, conflict resolution or other source merge is delegated.

After merging, derive actual main from GitHub's merge response and commit
parents/tree, then require canonical first-attempt push CI before publication.
A source merge alone authorizes no publication, resource acquisition,
original-host activation or full DASH-006 acceptance.
