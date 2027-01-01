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

Local selected tests: **106 passed, 6 skipped** because local Cosign is absent.
The actual Ubuntu host CI
[trust gate](https://github.com/qtrpartners/jarvis/actions/runs/53148269813/job/164581386846)
passes **54 tests, no skips**, including real Cosign acceptance/rejection controls
and the new handoff regression. Ruff, formatting and diff checks pass.

Full exact-head CI is pending. The first research-integration attempt has a
Firefox ten-viewer login failure. Its two-viewer journey passes; the failed
ten-viewer artifact records Alice opening a dashboard and Bob's login document
loading without any subsequent login POST. The Hub remains running and fixture
cleanup passes. The observation does not establish why the browser failed to
submit. Preserve that failed attempt and any later standard CI rerun explicitly;
do not call the entire suite a first-attempt pass, infer a server regression,
or treat a later rerun as browser/provider acceptance.

Source-only integration is held until all 50 required exact-head checks and all
12 workflows pass. The named owner must approve this exact head after seeing
the final check/attempt record. Merge only as a normal two-parent merge with
base and head above, preserving the reviewed tree. No squash/rebase, admin
override, conflict resolution or other source merge is delegated.

After merging, derive actual main from GitHub's merge response and commit
parents/tree, then require canonical first-attempt push CI before publication.
A source merge alone authorizes no publication, resource acquisition,
original-host activation or full DASH-006 acceptance.
