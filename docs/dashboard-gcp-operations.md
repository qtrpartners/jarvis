# Private GCP dashboard operations

Prepared December 29, 2026 for candidate
`46add404b976d3401d9ae0ba832802b66f2c1bb1`. This is the operating companion to
[publication and release management](dashboard-release-management.md), not a
record of production promotion or owner acceptance. Joshua Myers is the named
research, security, data and operations decision owner. Guide review remains open.

## Opening and changing a dashboard

Use the trusted private HTTPS Hub origin and your individual Hub login. Open the
stable app URL through `ctl dashboard open APP_ID`. Each viewer has independent,
ephemeral widget/Python state. A copied URL supplies no permission. Stop and retain
bounded error metadata if normal TLS verification fails; certificate exceptions
do not qualify a browser. Safari18.1 local strict TLS and the corrected native
editor check now pass; the tested manual session proxy is rejected. Private-GCP
CA trust/routing and the full Safari journey remain unresolved. The isolated
Parallels preparation uses guest-only routing/trust; operator trust/proxy stay
unchanged. Keep measured old browser snapshots separate from maintained support.

An update invalidates previous viewer sessions. Reopen the stable app URL and
expect fresh widget state; do not reuse a retired session route. Rollback performs
a new readiness transaction for retained source under current data and audience
authority. It cannot restore a revoked grant. See the release guide for exact
review, expected-version and request-ID rules. After an ambiguous publication
response, inspect status or retry the same request ID; a fresh ID can start a
different operation. Unpublish denies routing and reconciles owned viewer resources
while retaining release/source/audit history.

## Triage without weakening admission

| Response or symptom | Meaning and next action |
|---|---|
| 403 | Current authority denies access. Check current individual/group/source grants through the owner's normal controls. |
| 429 | Current dashboard/native capacity is busy. Inspect active sessions, concurrency and cleanup before retrying. |
| 503 | Startup, readiness or resource admission is unavailable. Check actual native scope, catalogue and daily CPU/memory/per-owner allowance; this response does not establish a running viewer. |
| 500 | Unexpected failure. Preserve bounded route/method/status, failure stage and controlled exception metadata before cleanup; do not copy tokens, query strings, configuration or data rows into the handoff. |
| Old session redirects after revocation | Evaluate native authority and the retired route separately. Qualification requires explicit old-route 403/503 within five seconds, rather than treating a redirect or timeout as denial. |
| Viewer disappears but cleanup is incomplete | Retain a nonterminal cleanup finding until native session/container/credential/operation state is reconciled. A closed browser alone does not prove cleanup. |

The retained GCP project is `qtr-jarvis-stage`; its measured native admission
environment is `dev`, derived from `HubConfig.environment`. Project naming is not
the quota scope. Recheck actual configuration, base/managed catalogue identity,
UTC day, active reservations and required whole-journey headroom. Cleanup releases
concurrency but does not refund retained daily charges. December 29's measured
94 small reservations charged 172,020 CPU-seconds; another 1,830 exceeded 172,800.
The next UTC day is a possible new allowance, not proof of sufficient budget.
Do not reset history, switch environments or raise quota to make a test pass.
The historical Chrome 500 stack/URL was not retained; the confirmed local error
translation defect and quota ledger support the diagnosis without recreating that
missing original observation.

## Snapshot and recovery handling

The approved policy bounds SQL at 64,000,000 bytes, each configuration member at
2,000,000 and the archive at 69,000,000. Deployment and live readiness must be
verified; approval alone does not establish installation. The prior 50,000,000-byte
guard rejected a measured 51,289,857-byte dump. Existing backups and database/charge
history remain retained. Never read existing private backup contents as part of
this qualification handoff; use immutable generation/size/CRC/SHA metadata receipts.
Require a verified fresh pre-publication snapshot and final snapshot for a full
qualification pass. Snapshot failure and resource cleanup are separate findings.

A future restore of a larger snapshot must use the pinned updated provider
entrypoint **and** matching helper from the approved bundle; the older 50 MB
restorer rejects it. Synthetic format tests establish compatibility checks, not
an exercised physical recovery. Follow the release guide's offline recovery block,
current-authority reconciliation and fresh independent review/readiness before
reactivation. Historical [provider recovery evidence](dashboard-gcp-qualification-2026-12-28.md)
retains its own source, snapshot, RPO/RTO and failure boundaries; these client tests
do not provide a new physical restore measurement. The
[current source-applicability review](evidence/research/dash006-source-applicability-2026-12-29/REVIEW.md)
records exact-candidate native CI registry recovery and the remaining fixed-host/
physical-provider boundaries.

## Bounded qualification and escalation

The retained resource is VM `dash005-20261228`, ID `6192284370663884062`, in
`us-central1-a`. The completed qualification used a 2,100-second provider STOP,
no automatic restart, full 400-second native Firefox then Chrome windows and a
120-second additional stop/readback reservation. Aggregate ceiling is 10,800
seconds and the incremental client-plan cap is USD 2.65; 9,399 seconds are now used,
with 1,401 remaining. The completed start reserved at most 10,793 aggregate seconds.
No further start or retry is approved. The cost model is not an
invoice. A required failure stops later clients; no automatic retry is authorized.

The original scheduled worker failed local preflight without starting GCP. Its
[authorized corrected direct retry](evidence/research/dash006-current-gcp-pass-2026-12-30/REVIEW.md)
passes both full native macOS browser journeys and both immutable snapshots; final
SQL is55,087,159 bytes. The paired64MB policy is installed/live-verified, and the VM
is stopped with its original1,800-second STOP/no-restart policy restored. Preserve
the original failures, frozen plans and receipts. A future larger restore still
requires the pinned matching provider pair; no new physical restore was exercised.

After execution, verify owned viewer/container/network/operation/local-profile and
listener cleanup independently, read back VM TERMINATED and the original 1,800-second
STOP/no-restart policy, and record actual conservative usage before considering
another resource action. Never restart merely to inspect a failed run. Escalate
an unresolved snapshot, resource residue, source mismatch or exhausted allowance
to Joshua Myers with safe evidence and the remaining budget. Keep Safari remote
automation Disabled outside an expressly approved Safari run. Windows remains
owner-held. The critical inherited PyArrow dependency alert in the
[merge review](dashboard-pr160-merge-review-2026-12-30.md) also requires exact
artifact/security remediation or scoped disposition before release acceptance.
Browser/OS support scope, guide approval, merge and full owner acceptance
are separate decisions in the [readiness packet](dashboard-gcp-owner-acceptance-readiness-2026-12-29.md).

The [isolated client result](evidence/research/dash006-isolated-macos-local-result-2026-12-30/REVIEW.md)
retains an installed task guest after a blocked adapter handoff; it is unregistered
before its storage is detached. A setup/ready confirmation is not a replacement
for live guest identity, reachable driver and strict native-browser evidence.
Do not restart it under the consumed installation grant. Host automation Disabled
is confirmed and the host fixture/observer cleanup is independently verified.
