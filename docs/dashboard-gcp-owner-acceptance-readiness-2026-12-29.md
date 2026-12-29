# DASH-006 owner acceptance readiness — December29

**Full acceptance is blocked; no final acceptance request is made here.**
Joshua Myers is the named synthetic research/security/data/operations owner.
Approving a test is not merge approval, a client waiver or owner acceptance.
This packet uses the existing production-project-template release-readiness and
verification-loop guidance: exact subject, evidence links, owned gaps and explicit
approval. No mandatory pilot calendar/duration is reintroduced.

Current candidate: PR160 `4e099c1d1b7a6d2f06b686be180afa36b0a27664`, all50 exact-head
CI checks pass, draft/open/unmerged. Runtime app source remains d50690b81d07510b22980cb3d6c93a938ac43031;
image digest04c72cf1ef58a1bc7a0eeff73d6cbd09db5dd6caeab17cb82b666565c0c1cd31;
profile locka7a7c95388e4f0c5c6d4ae03f7bc125a8dc290cd79b795cdb48cd457a352be7c.
Dashboard Hub/store and workspace Hub/models/store are exact loaded overlays.

| Required area | Evidence / remaining work | Accountable owner |
|---|---|---|
| Candidate CI |All50 pass; tested tree matches candidate; paid Mac selector removed |Maintainer/release review|
| Native macOS default Firefox |[Full exact-candidate private-GCP PASS](evidence/research/dash006-five-module-gcp-result-2026-12-29/REVIEW.md), original gates and cleanup |Research/security/operations review|
| Native macOS actual Chrome |[Failed full run](evidence/research/dash006-chrome-gcp-result-2026-12-29/REVIEW.md): bootstrap/TLS/publication pass; initial_viewers timeout with Bob-context500; exact cause unconfirmed |Maintainer: active diagnostic capture, confirmed fix, full qualification|
| Safari18.1 |Strict certificate/proxy prerequisites unresolved; current editor assertion unqualified; automation Disabled |Maintainer prerequisite preparation; owner automation/version decision|
| macOS Intel / Linux ARM64 |CLI CI is narrower than native dashboard browsers; browser cells untested |Maintainer/operations: suitable native clients/runners and applicable tests|
| Linux x86_64 scope |Current native CI passes; complete private-GCP Chrome/default Firefox retain earlier dc6188a controller |Maintainer/reviewer: resolve exact-source integration boundary|
| Windows11/WSL2/desktop |No suitable client; Google free-trial Windows create rejected and cleaned; owner explicitly holds Windows |Joshua Myers; held, no billing upgrade authorized|
| Version/support contract |Actual measured versions are pinned; maintained-version/support-window decisions remain |Platform/owner|
| Load/recovery |[Fixed GCP](dashboard-gcp-qualification-2026-12-28.md) and [release evidence](dashboard-release-qualification-2026-12-28.md) retain passing load/recovery and original failures; client runs supply no new physical recovery/load claim |Operations: review exact source and changed-path applicability|
| Resource/cleanup |VM independently TERMINATED, original1800s STOP/no automatic restart; no task processes/stores/socket/owned resources/native sessions.8071/9000s, USD2.35 unchanged, eleven starts consumed, none remaining |Operations; no automatic retry|
| Final decision |Required technical cells, current user/operations guide, normal merge review and explicit named research/security/data/operations acceptance remain |Joshua Myers; **pending**|

Next completion item is execution of the [frozen active-capture diagnostic](
evidence/research/dash006-http500-active-capture-2026-12-29/REVIEW.md), after one
new start approval. Its live synthetic500 must prove the actual Hub error-dispatch
hook and exact PID/source before Chrome launches; it records initial route/method/
status plus sanitized server frames and collects before cleanup. Actual native
Chrome local capture and289 harness tests/2 subtests pass. Proposed800s+120s reserve
fits8991/9000s and unchangedUSD2.35. No receipt/claim/run or automatic retry exists.
The original GCP500 remains unconfirmed, and this diagnostic cannot qualify Chrome.
Fix only the captured confirmed cause before reviewing CI/full qualification.
No private backup contents are opened to reconstruct missing evidence. Other
client cells remain required; Windows held. P10/AWS/Azure stay separate.
