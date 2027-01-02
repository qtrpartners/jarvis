# Helper prerequisites and final cleanup verification

Status: approved and executed; failed during acknowledged-account readback before
any VM or copied-host preparation. See the [actual failure and visibility
correction](rehearsal-account-readiness-2027-01-01.md). The consumed approval
grants no new start. The preparation below is retained as reviewed scope.

The preceding [actual rehearsal](evidence/research/corrected-copy-rehearsal-failure-2027-01-01/ACTUAL-RESULT.md)
passed both compact VM creates but failed before copied-host preparation because
the helper omitted Docker's required `nftables` package. Its frozen final audit
wrapper also conflicted with required temporary-key deletion. Both failures and
the ten supplemental cleanup observations are retained; neither failure is
retroactively relabeled as qualified.

The source-controlled `maintenance_helper_bootstrap.py` now installs `nftables`
with the helper prerequisites before `dpkg`. Regression tests replay the observed
dependency failure and verify that missing dependencies prevent readiness,
fixture publication and authentication setup. These are local contract tests;
they do not claim a new native package installation or application activation.

The source-controlled packet verifier retains strict pre-start asset checks.
Its final-only mode requires both temporary key files absent, binds the reviewed
public-key identity through the immutable plan, and still requires every other
local/runtime/tooling hash to match. Actual observer-loop tests now exercise this
path without mocking the verifier. Changing that final audit mode grants no
mutation authority.

The [new frozen packet](evidence/research/rehearsal-prerequisites-2027-01-01/README.md)
has plan SHA256
`3f4ac31ee4101f7299620698e01a535414f5e2431337f8af8770db5f246f01f0`,
37 local assets, four source-controlled tooling inputs and the unchanged 21
runtime modules at `715ea4a78c2cfab0b4c5fe1713c609dd07f0896e`.
All 107 focused local tests pass: 46 source tests and 61 actual operator-packet
tests. Candidate-head CI remains a separate gate before execution.

The [full runbook](evidence/research/rehearsal-prerequisites-2027-01-01/MANUAL-RUNBOOK.md)
proposes one fresh disposable-only GCP phase with the same bounded resource and
failure controls: five private VMs, six vCPUs, 510 GiB; at most eight VM starts,
four native authentications with one one-hour key, three keyless accounts, five
custom roles, 16 scoped grants, two task firewall rules, one state bucket and one
probe/worker-loss test. All-role preparation precedes activation. No source merge,
registry publication, original-host change, production secret/database payload
access or deployment is included.

The proposed reservation is another USD 5 maximum, retaining all previous
USD 31.7938798050 for a combined worst reservation USD 36.7938798050 under a
USD 37 cumulative ceiling. The old USD 32 approval cannot fund this phase.
Start January 1 at 20:30–22:00 UTC, finish within 120 minutes and by January 2
00:00 UTC. These are proposed bounds, not approval or an automatic extension.
The first required failure stops forward work without replay or replacement.

Named owner approval must bind this concrete packet, the new ceiling/window,
temporary access and retained historical uncertainty. It remains conditional on
all required candidate CI, fresh admission and full remaining resource windows.
Both historical unknown request outcomes remain explicit. The critical finding
and its `2027-01-02T01:19:15Z` deadline are unchanged. No full qualification or
production/client/owner-acceptance gate is closed by these corrections.
