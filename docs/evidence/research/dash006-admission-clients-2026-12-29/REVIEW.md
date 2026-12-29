# Prepared four-module GCP and native macOS qualification

Status: **unexecuted; resource approval required**. PR #160 stays draft and on hold.
Prepared 2026-12-29T05:07:05.127456+00:00. Implementation: Codex. Resource and final research/security/data/operations decision: Joshua Myers.

## Exact subject and current evidence

Candidate `dc6188a9fab4e2c865299c7326d9213b2dfba563` has all **50 fresh CI checks passing**.
The tested merge tree `4b577f84ae580fa4550da0148295d64e41d9b9d6` is identical to the
candidate tree; [clearance](candidate-ci-clearance.json) and [tree identity](ci-tree-identity.json).
All nine native Linux browser cases pass: Chromium, actual Chrome and Firefox each
pass the two-viewer journey, functional ten-viewer case and release/recovery transaction.
The [review](ci-browser-review.json) binds the three original four-file artifact archives
and verified digests. Firefox CI declares `network.notify.changed=false`; it supplies
no default-profile private-GCP qualification or shared-runner capacity acceptance.

The completed owner-authorized 900-second retry on old candidate `7bdae9e` passed
update and rollback native/old-route denial and both updated-viewer reopens, then
reproduced rollback Open POST500. Its controlled traceback reaches native
`Registry.claim`'s concurrency rejection. The captured trace does not distinguish
same-account contention from a full global pool. The [diagnosis](../../../dashboard-native-admission-diagnosis-2026-12-29.md)
retains the first failure and the code/test correction. A separately reproduced
cleanup snapshot race is fixed without claiming it directly caused that500.
The corrected four-module subject has not yet run against the retained GCP service.

Loaded-module proof must match all four exact hashes in [the frozen manifest](candidate-manifest.json):
dashboard Hub, workspace Hub, workspace models and native store. The existing
application image/source/profile lock stay fixed; no new application build or provider
support claim is introduced. Live MainPID and before/after module proof must agree.

## Proposed authority and budget

The previous approval covered one start and is consumed. Conservative usage is
**4,118 of4,800 seconds**, leaving682. This proposal asks to extend the aggregate
ceiling to **6,600 seconds**, keeping the **USD2 incremental cap** and USD11 GCP /
USD25 combined / USD5 cleanup allocations unchanged. It permits exactly two ordered
starts of the same retained VM, each with a **1,000-second provider hard stop**, test
stop at880 seconds and a separate120-second conservative stop/readback reservation.
Worst reserved usage is `4118 + 2 × (1000 + 120) = 6358`, below6600.

The retained quote model, not an invoice or current price guarantee, is
`((6600/3600) × (0.53609136 + 0.005) + 0.40 + 0.35) × 1.10 = USD1.9162`.
Stop instead of exceeding USD2; no billing upgrade, Windows VM, new cloud cohort,
firewall/IAM change or unrestricted retry is included. Exact cost/accounting limits
remain binding even if time is available.

| Phase | Order and exact client | Start gate | Success condition |
|---|---|---|---|
| Linux x86_64 | Default-profile Firefox146.0.1, then actual Chrome159.0.8154.112 if time permits | Explicit bound-manifest approval; all50 CI; exact source; previous clean; stopped original VM | Both full client journeys and verified cleanup |
| macOS15.1 arm64 | Native Firefox146.0.1, then signed actual Chrome159.0.8154.113 if time permits | Same approval plus exact, hashed Linux full-pass execution and cleanup record; native browser prerequisites | Both full native client journeys and verified local/remote cleanup |

A skipped second browser is an incomplete phase. MacOS does not start after a Linux
failure or partial phase. Each exclusive start reservation is consumed once. No
automatic third start, unchanged retry, merge or full owner acceptance is granted.

## Rubric, stopping rules and cleanup

Exercise real private hostname/TLS, individual logins, publication/status, separate
direct/group viewer state, paced widgets, third-user/copied-route denial, reconnect,
update and rollback reopening, exact native200-before/403-after authorization,
independent old-route denial, group/source revocation and unpublish. Preserve120-second
cold,30-second query and5-second denial gates; no TLS/CSP bypass, authority/quota
relaxation or Firefox network preference override. Terminal Open failures end the
phase immediately and retain controlled error evidence. This functional journey
adds no load or physical host/registry recovery claim; retained qualified recovery
records remain separate.

Use only operation-owned resources. Native macOS routes through an allowlisted IAP
relay; exact private CA trust is limited to temporary browser profiles. Signed
Chrome passed deep strict signature/Gatekeeper checks and sandbox-enabled local TLS
negative/positive controls separately; preflight rechecks package/signature/version.
Normal hostname/certificate checks and Chromium sandbox remain enabled. Remove
profile CA stores, config, browser processes and task relay/control socket afterward.
Do not change system trust/DNS/proxy settings or access private backups. The existing
server-side final snapshot may run; retain metadata only.

Abort on first failed required assertion, wrong source/PID/client, disclosure,
insufficient time/cost or cleanup uncertainty. No performance thresholds are relaxed.
After either phase, remove the task's controller override and owned client resources,
unpublish/verify zero live viewers, stop the VM and verify original1800-second STOP
scheduling. The retained VM is currently TERMINATED with original scheduling; see
[readback](stopped-vm-readback.json). Cleanup failure blocks the next phase.

## Prepared controls and review boundary

The [source archive](prepared-client-source.tar.gz), SHA256 `8ce7c77e1bc692369268ec34a59f1b2227d046f1dfdf47f800bb425c970753f5`,
contains only the frozen qualification source/tests and manifest; no receipts,
private configs, profiles, credentials, logs or execution records. Manifest SHA256:
`aa50b080ddc88ed3e88b832c1ff3e0c1096817799fce9d42e8d5d7256c9a21d4`. All92 plan tests and2 subtests pass; Ruff passes. Tests cover
four-module import/hash identity, original native authority and deadline contracts,
terminal403/409/429/500/503 failure handling, approval/time/start gates, Linux-to-macOS
completion binding, task-only profile trust and invalid-report cleanup fallback.
No provider mutation or start occurred during this preparation.

Review basis: the production project template's `AGENTIC_VERIFICATION_LOOP.md`,
with requirement, frozen subject, blocking rubric, budget, stopping/cleanup rules,
retained failed gates and an explicit human decision. This packet supplies evidence
and a proposed next run; it does not supply independent approval.

## Remaining owner acceptance boundaries

| Required evidence | Current result | Decision still needed |
|---|---|---|
| PR160 exact head and CI | dc6188a;50/50 SUCCESS; tested merge tree identical;9 native cases pass | Ordinary merge review after exact-subject GCP gate passes |
| Linux actual Chrome/default Firefox on private GCP | Old subject partial; new four-module subject unexecuted | Proposed first phase and review of every required assertion |
| macOS15.1 arm64 actual Chrome/Firefox on private GCP | Native Firefox earlier partial; signed sandboxed Chrome normal-TLS prerequisite passes | Proposed gated second phase; record actual versions and support scope |
| macOS Safari18.1 | Strict certificate prerequisite blocked; current editor assertion unqualified; automation Disabled | Resolve prerequisite before a separately authorized native run and support decision |
| macOS Intel dashboard browser cells | Host CLI CI passes; dashboard cells untested | Actual required browser/client evidence |
| Windows dashboard cells | Held by owner; Google free-trial Windows restriction; no usable client | Owner/client availability and later bounded plan; no billing upgrade authorized |
| Capacity and physical GCP recovery | Earlier fixed-host/registry evidence retained separately | Confirm applicability of unchanged image/configuration and exact controller changes at final review |
| Explicit research/security/data/operations acceptance | None | Owner response to frozen completed evidence and residual risks |


The current GCP journey for this four-module subject, native macOS Firefox/Chrome,
Safari's normal-certificate prerequisite/current editor check and remaining required
host/architecture cells are open. Safari remote automation remains owner-confirmed
**Disabled**. Windows remains held under the owner's direction; no billing upgrade.
Native host CLI success does not qualify missing dashboard browser cells. AWS/Azure,
full cross-platform support and JPR-030 editor acceptance remain separate.

After successful runs, freeze exact source/image/client versions, timings, failures,
cleanup and measured cost evidence in the acceptance matrix. Present that packet
for explicit research/security/data/operations acceptance; a narrower engineering
handoff cannot close full DASH-006 with required cells still missing. PR160 remains
on hold until the exact-subject private-GCP500/reopening gate is demonstrated fixed.
