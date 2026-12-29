# DASH-006 owner acceptance readiness — December29

**Full acceptance is blocked; no final acceptance request is made here.**
Joshua Myers is the named synthetic research/security/data/operations owner.
Approving a test is not merge approval, a client waiver or owner acceptance.
This packet uses the existing production-project-template release-readiness and
verification-loop guidance: exact subject, evidence links, owned gaps and explicit
approval. No mandatory pilot calendar/duration is reintroduced.

Current candidate: PR160 `46add404b976d3401d9ae0ba832802b66f2c1bb1`, **all50 exact-head
CI checks pass**, draft/open/unmerged. The original standalone Chromium prototype
slider timeout and single targeted passing retry are retained. Runtime app source remains d50690b81d07510b22980cb3d6c93a938ac43031;
image digest04c72cf1ef58a1bc7a0eeff73d6cbd09db5dd6caeab17cb82b666565c0c1cd31;
profile locka7a7c95388e4f0c5c6d4ae03f7bc125a8dc290cd79b795cdb48cd457a352be7c.
The five candidate overlays are dashboard Hub/store and workspace Hub/models/store;
live loaded proofs currently apply to4e099c1, not46add40.

| Required area | Evidence / remaining work | Accountable owner |
|---|---|---|
| Candidate CI |All50 PASS at46add40; standard macOS26 passes, original prototype failure and single passing retry retained. Paid Mac selector remains removed |Maintainer/release review|
| Native macOS default Firefox |Previous4e099c1 [full private-GCP PASS](evidence/research/dash006-five-module-gcp-result-2026-12-29/REVIEW.md), original gates and cleanup; current46add40 exact-head GCP proof pending |Research/security/operations review|
| Native macOS actual Chrome |[Failed full run](evidence/research/dash006-chrome-gcp-result-2026-12-29/REVIEW.md): bootstrap/TLS/publication pass; initial_viewers timeout with Bob-context500; original stack unavailable; daily quota exhaustion and error-translation bug now confirmed |Maintainer: new-head CI/quota/snapshot prerequisites, full qualification|
| Safari18.1 |Strict certificate/proxy prerequisites unresolved; current editor assertion unqualified; automation Disabled |Maintainer prerequisite preparation; owner automation/version decision|
| macOS Intel / Linux ARM64 |CLI CI is narrower than native dashboard browsers; browser cells untested |Maintainer/operations: suitable native clients/runners and applicable tests|
| Linux x86_64 scope |Current46add40 native Linux CI passes; complete private-GCP Chrome/default Firefox retain earlier dc6188a controller |Maintainer/reviewer: resolve exact-source integration boundary|
| Windows11/WSL2/desktop |No suitable client; Google free-trial Windows create rejected and cleaned; owner explicitly holds Windows |Joshua Myers; held, no billing upgrade authorized|
| Version/support contract |Actual measured versions are pinned; maintained-version/support-window decisions remain |Platform/owner|
| Load/recovery |[Fixed GCP](dashboard-gcp-qualification-2026-12-28.md) and [release evidence](dashboard-release-qualification-2026-12-28.md) retain passing load/recovery and original failures; client runs supply no new physical recovery/load claim |Operations: review exact source and changed-path applicability|
| Resource/cleanup |VM independently TERMINATED/original1800s STOP; task/viewer/native/local teardown verified. Fresh snapshot blocked:51,289,857-byte dump exceeds unchanged50MB guard.8573/10800s, approvedUSD2.65; fifteen starts consumed plus one approved scheduled start |Operations; snapshot readiness remains open|
| Final decision |Required technical cells, current user/operations guide, normal merge review and explicit named research/security/data/operations acceptance remain |Joshua Myers; **pending**|

The [corrected read](evidence/research/dash006-admission-scope-result-2026-12-29/REVIEW.md)
confirms actual dev scope, matching base/managed catalogues and94 December29 small
reservations/172,020 CPU-seconds. The next1,830 exceeds172,800. Bob has a failed
session with no admission attempt, and the last accepted reservation falls inside
the Chrome run. The exact original GCP500 stack/URL are not recovered; local HTTP
reproduction establishes the uncaught ResourceError500 path. The [fix](
evidence/research/dash006-admission-denial-fix-2026-12-29/REVIEW.md) is pushed at
46add40,83 local tests pass/3 disposable-PostgreSQL skips, Ruff passes. All50 new-head CI checks now pass; full native Firefox GCP evidence
remains at4e099c1.
VM stopped/original policy restored, task teardown verified. Usage8573/9000s,
427 remain, USD2.35 unchanged; fifteen starts consumed, none approved. Next full
qualification has cleared exact-head CI and still needs sufficient native quota
on a new UTC day, an
owner-reviewed fresh-snapshot strategy under the unchanged50MB guard, and a new
bounded lease. No reset, environment switch, automatic retry, backup change, merge
or acceptance is authorized. Remaining cells/operations guide/normal merge review/
explicit named owner acceptance remain open. Windows held; Safari Disabled.

The [operator handoff](evidence/research/dash006-admission-denial-fix-2026-12-29/OPERATOR-HANDOFF.md)
documents503 interpretation, native quota scope and the owned resume gates; owner
review remains pending. It grants no new resource start or acceptance.

Next prepared action: [snapshot/new-day qualification review](
evidence/research/dash006-newday-snapshot-qualification-2026-12-30/REVIEW.md).
The matching64MB writer/restore policy and full Firefox/Chrome2100s lease pass344
local tests/2 subtests and changed-code Ruff. One combined grant must explicitly
approve50→64MB SQL bounds,9000→10800 aggregate seconds,USD2.35→2.65 and one new
start (sixteen total), with7:01pm Indianapolis local scheduling. Worst10793s;
all original client gates/fixed400s windows remain. No policy/schedule/start is
installed or reserved; native snapshot readiness is still unverified. Existing
backups/charges/data remain, actual restore/merge/owner acceptance remain excluded.

Owner approved the exact new-day snapshot policy/cap/start changes. The [local
schedule receipt and readback](evidence/research/dash006-newday-snapshot-qualification-2026-12-30/REVIEW.md)
confirm one waiting job at7:01pm Indianapolis December29 /00:01Z December30, zero
runs, VM still stopped. Approved10800s/USD2.65;8573s used and one scheduled start
available,10793s worst reservation. Current deployed policy remains50MB until the
scheduled new-day gate installs the approved64MB SQL/2MB config/69MB archive policy.
Live snapshots/full clients remain unverified; this grant is not full acceptance.
The Mac must be awake or wake before9pm; no automatic retry after failure/expiry.
