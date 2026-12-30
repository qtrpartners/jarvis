# DASH-006 owner acceptance readiness — December30 UTC

**Full acceptance remains blocked; no final acceptance request is made here.**
Joshua Myers is the named research/security/data/operations owner. A passing test
and approved resource lease do not grant merge approval, a client/support waiver
or full owner acceptance. This packet follows the production-project-template
release-readiness/verification guidance: exact subject, linked evidence, owned
gaps and explicit decisions. No pilot duration is reintroduced.

Current result — December29 evening /December30 UTC: **exact-candidate native
Firefox146.0.1 and actual signed Chrome159.0.8154.113 on macOS15.1 ARM64 both PASS
the complete private-GCP functional journey.** The [completed run and independent
cleanup verification](evidence/research/dash006-current-gcp-pass-2026-12-30/REVIEW.md)
retain full400s windows, strict TLS/profile checks, independent viewers, denial,
reconnect, update/rollback reopening, persistent group/source revocation and
unpublish/durable retry. All five46add40 module hashes match live PID2324 before/
after both clients; all50 exact-head CI checks pass. Approved64MB snapshot policy
is installed and fresh pre/post immutable snapshots/readbacks pass. Overall,
snapshot and resource cleanup pass; independent VM readback is TERMINATED with
original1800s STOP/no restart restored. Local task stores/socket/processes and
remote owned resources are cleared; data/charges/backups retained.826 conservative
seconds used, aggregate9399/10800s, USD2.65 cap,1401s remain; no further start/retry
is approved. The earlier7:01pm local-preflight failure remains retained. PR160
stays draft/unmerged; remaining client/support cells, load/physical-recovery
applicability, guide review and explicit named full owner acceptance remain open.
Windows held; Safari Disabled. Earlier checkpoints below are historical.

Current runtime candidate is PR160
`46add404b976d3401d9ae0ba832802b66f2c1bb1`, all50 exact-head CI checks pass,
draft/open/unmerged. Base app source remains
`d50690b81d07510b22980cb3d6c93a938ac43031`; image digest
`04c72cf1ef58a1bc7a0eeff73d6cbd09db5dd6caeab17cb82b666565c0c1cd31`;
profile lock `a7a7c95388e4f0c5c6d4ae03f7bc125a8dc290cd79b795cdb48cd457a352be7c`.
All five current overlay hashes and PID2324 are verified before/after both full
native macOS clients. Original failures and scoped historical passes remain retained.

| Required area | Evidence / remaining work | Accountable owner |
|---|---|---|
| Candidate CI |All50 PASS at46add40; standard macOS26 passes, original prototype failure and single passing retry retained. Paid Mac selector remains removed |Maintainer/release review|
| Native macOS default Firefox |[Current46add40 full private-GCP PASS](evidence/research/dash006-current-gcp-pass-2026-12-30/REVIEW.md),146.0.1/macOS15.1 ARM64, full400s window and unchanged network preference, all reopening/revocation/cleanup gates pass |Technical cell complete; owner/version support decision pending|
| Native macOS actual Chrome |[Current46add40 full private-GCP PASS](evidence/research/dash006-current-gcp-pass-2026-12-30/REVIEW.md), signed159.0.8154.113/macOS15.1 ARM64, full400s window, all journey/cleanup gates pass; historical500 failure retained with original stack unavailable |Technical cell complete; owner/version support decision pending|
| Safari18.1 |Strict certificate/proxy prerequisites unresolved; current editor assertion unqualified; automation Disabled |Maintainer prerequisite preparation; owner automation/version decision|
| macOS Intel / Linux ARM64 |CLI CI is narrower than native dashboard browsers; browser cells untested |Maintainer/operations: suitable native clients/runners and applicable tests|
| Linux x86_64 scope |Current46add40 native Linux CI passes; complete private-GCP Chrome/default Firefox retain earlier dc6188a controller |Maintainer/reviewer: resolve exact-source integration boundary|
| Windows11/WSL2/desktop |No suitable client; Google free-trial Windows create rejected and cleaned; owner explicitly holds Windows |Joshua Myers; held, no billing upgrade authorized|
| Version/support contract |Actual measured versions are pinned; maintained-version/support-window decisions remain |Platform/owner|
| Load/recovery |[Source applicability review](evidence/research/dash006-source-applicability-2026-12-29/REVIEW.md) complete:116/121 jobs files unchanged, five controller modules changed. Existing46add40 CI verifies9 native Linux functional/reopening/release/registry-recovery cases. Shared-runner performance explicitly unqualified; fixed-GCP p95/physical RTO stay historical; enlarged provider archive has synthetic compatibility evidence only |Operations/data/release owner: disposition of exact-candidate capacity and physical-recovery boundaries before acceptance|
| Resource/cleanup |[Current run](evidence/research/dash006-current-gcp-pass-2026-12-30/REVIEW.md): approved64MB SQL/2MB config/69MB archive policy installed; pre/post immutable snapshots pass, resource/local/native cleanup verified, VM TERMINATED/original1800s STOP.9399/10800s,USD2.65;16 plan VM-start allowances consumed, none further approved |Technical snapshot/cleanup evidence complete; operations acceptance/retention follow-up remain|
| Final decision |Required technical cells, owner review of the prepared operations guide, normal merge review and explicit named research/security/data/operations acceptance remain |Joshua Myers; **pending**|

The [load/recovery applicability review](evidence/research/dash006-source-applicability-2026-12-29/REVIEW.md)
verifies nine existing current-tree native Linux functional/reopening/release/
registry-recovery cases; shared-runner performance is explicitly unqualified.
Historical GCP fixed-host p95/physical RTO keep their exact source boundaries.
The new live snapshots verify writer readiness; no new enlarged-archive restore
or physical-recovery result is claimed.

The [operations guide](dashboard-gcp-operations.md) and
[requirement-linked result/acceptance worksheet](dashboard-gcp-result-review-2026-12-30.md)
are prepared. Owner review of the guide, version/support contract, remaining
browser/OS cells, load/physical-recovery applicability and normal merge review
remain open. Git/evidence history retain earlier approvals and checkpoints.
