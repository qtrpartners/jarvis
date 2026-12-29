# Exact-candidate Firefox passes; Chrome stops before launch

**Native default-profile Firefox146.0.1 on macOS15.1 ARM64 passes the complete
private-GCP functional journey. Actual Chrome remains unqualified: the helper
raises FileExistsError before browser launch. The combined phase is incomplete.**
PR160 remains draft/open/unmerged. No full DASH-006 or owner acceptance is claimed.

Subject: `4e099c1d1b7a6d2f06b686be180afa36b0a27664`. All50 exact-head CI checks passed
before the authorized start. The tested merge tree is identical to the candidate.
Operation `c6aa3869a58e42efb4ba030f13f139aa` starts18:05:53Z, reports TERMINATED
18:14:22Z and completes cleanup18:14:26Z on December29. Its immutable manifest is
`fe169cad676baf3b325aba47cd5c6702bb40a326af7f294f5211b23435e49062`.

## Firefox evidence

The [full controlled result](macos-firefox-controlled-result.json) records complete
normal private TLS/login/publication, initial independent viewers/widgets,
third/copied-route denial, reconnect, update and rollback reopening, native200
before/403 after, separate old-route403/503, both persistent revocation observers,
allowed-peer survival and unpublish/idempotence. Its untrimmed400s client budget
does not expire; no Firefox networking preference override is present. Browser
and observer processes close, temporary stores are removed and fixture errors are
empty. This is a functional client slice, with no load/physical recovery claim.

| Measured original gate | Observed result |
|---|---|
| Initial cold viewers |35.688 /32.602 seconds|
| Update reopen viewers |34.763 /33.643 seconds|
| Rollback reopen viewers |32.093 /31.297 seconds|
| Post-update native authorization |Alice/Bob both403|
| Post-update independent old routes |Alice403 at0.176s; Bob503 at3.126s, including one prior request timeout|
| Post-rollback independent old routes |Both403 at0.178/0.156s|
| Group revoke route denial / native-count receipt |0.320 /3.210s|
| Source revoke route denial / native-count receipt |0.204 /1.943s|

The revocation clock starts before authoritative mutation dispatch. Native counts
are received within the original5s boundary: Alice/Bob1/1→1/0 for group removal,
then1/0→0/0 for source removal. These are observed receipts, not invented exact
server cleanup times or control-call durations. Ready/scope/nonce frames and
post-deadline rejection remain in the original integrated observer evidence.
The initial/before-Firefox/after-Firefox/before-Chrome loaded proofs all match the
five declared runtime hashes and live controller PID2111. Bob's503 exercises the
retired-dashboard fallback fix before redirect; numeric/status gates are unchanged.

## Confirmed Chrome boundary

The [sanitized failure](chrome-bootstrap-failure.json) confirms the coordinator
creates the task HOME and mac_profile_trust.prepare tries to create it again.
The traceback site precedes Playwright launch; Chrome's full client window and
journey never start. This is a qualification-harness integration bug; it supplies
no Chrome dashboard failure or pass. Raw private logs/config/credentials and
native session IDs are excluded from this packet. The [new correction and local
actual-Chrome controls](../dash006-chrome-only-qualification-2026-12-29/REVIEW.md)
are a separate preparation, not a change to this executed bundle.

## Cleanup, accounting and remaining gates

[Final server cleanup](final-owned-cleanup.json) records unpublished state, zero
owned viewer containers/networks/home images and zero live registry sessions;
[client cleanup](final-client-cleanup.json) records zero task client resources and
operation-directory removal. The candidate override is removed. Independent
[VM](independent-stopped-vm.json) and [local](independent-local-cleanup.json)
readbacks confirm TERMINATED, original1800s STOP/no automatic restart, no scoped
process/socket or task profile/HOME/CA/config residue. No private backup contents
were read/downloaded/parsed. Existing server-side snapshot metadata is retained
privately under the approved cleanup procedure.

Conservative usage is509s for this attempt, **7676/9000s aggregate**, leaving1324s;
the total incremental client-plan cap staysUSD2.35. Ten starts are consumed and
**no approved start remains**. The previously approved one-start grant is fully
consumed; no automatic retry is authorized. The paid Mac CI selector remains
removed and paid CI/Team charges are separate from the GCP model.

Actual macOS Chrome still needs a full GCP journey. Safari's strict certificate/
editor gate, macOS Intel and other required declared cells remain open; Windows
remains owner-held and Safari automation Disabled. Historical Linux passes bind
the earlier controller and cannot qualify the changed five-module candidate.
Complete the required matrix before merge review and explicit named owner
acceptance; no waiver, rollout or merge is included here.
