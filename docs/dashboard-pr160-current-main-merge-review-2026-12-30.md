# PR160 current-main source integration review

[PR #160](https://github.com/qtrpartners/jarvis/pull/160) is refreshed at
`c25574cb05e7a78a83b61f6292aac952e0642155`, tree
`0dc8c7ccdf46a035e828d1f42654ce61879936da`, against main
`947456adb45b2123df5d8245493b30de8dfa96c1`. The clean main merge preserves
the exact previously inspected preview tree. The PR remains draft and unmerged.
This is a source integration review; release and client acceptance are separate.

## Evidence and scope

The complete two-page GitHub inventory has 135 paths: five runtime modules,
three workflows, regression/test-fixture changes, plans and retained evidence.
There is no further `pyproject.toml` or `uv.lock` difference against current main.
The inherited source baseline is patched PyArrow26.0.1. Source integration does
not change the separate production maintenance image's Airflow3.3.2 scope.
[Complete file inventory](evidence/research/dash006-maintenance-support-2026-12-30/PR160-CURRENT-MAIN-FILE-INVENTORY.json).

All five runtime files are byte-identical across the older 46add40 qualified
candidate, prior eb15fc0, and the current merged tree. Their earlier inspected
behavior rechecks native release/session authority on reopening, coordinates
cleanup/spawner generations, and denies retired dashboard routes with403/503
before the Hub fallback while preserving ordinary routing and403/429 semantics.
The [original technical review](dashboard-pr160-merge-review-2026-12-30.md)
retains its dated runtime and old-image scope. [Runtime identity and refresh
record](evidence/research/dash006-maintenance-support-2026-12-30/PR160-INTEGRATION-STATUS.json).

The three workflow differences extend joined PostgreSQL/browser regression
coverage, verify the macOS26 ARM64 host, and retain an opt-in, labelled GCP core
image export bounded at4GiB for one day. The temporary paid-runner activation
variable is absent; the refresh uses the normal host matrix. No privileged
workflow is dispatched by this review or the branch refresh.

All50 current-head checks have completed:49 pass and one fails, in the
[actual native notebook job](https://github.com/qtrpartners/jarvis/actions/runs/52839366384/job/163568797612).
The original WebSocket received IOPub status but no shell reply within the
unchanged45second readiness budget, before the native quota code ran. Active
failure capture finds a responsive kernel over fresh authenticated Hub and direct
owned-backend connections, no recorded OOM/PID-limit event, and complete cleanup.
The exact original-connection cause remains unresolved. These diagnostic probes
preserve the required failure and do not qualify the operation. No retry or fix
is claimed. [CI block and diagnostics](evidence/research/dash006-maintenance-support-2026-12-30/PR160-CI-BLOCK.json).

Disposition: **hold source integration for diagnosis and a confirmed fix, followed
by successful current-head CI**. No source merge approval is requested while this
check fails. The proposed exact-c255 decision below is withdrawn while CI is
failing; a confirmed fix needs a fresh head/tree and renewed source review.
PR169's merged-main50-check/12-workflow success remains distinct and
complete. The source-only scope below applies only after CI clearance; remaining
client/release acceptance gates retain their separate scope.

## Proposed owner source-only decision after CI clearance

Approve integrating only the exact head/tree above after the complete current
CI set passes and main remains the reviewed base. Verify the actual merge tree
and require its complete merged-main CI before later privileged use. The
[release policy](https://github.com/qtrpartners/jarvis/blob/947456adb45b2123df5d8245493b30de8dfa96c1/docs/release-policy.md)
requires recorded explicit release-manager delegation for the exact change/run;
agent authorship or self-review is not approval.

This decision grants source integration only. It grants no cloud/client start,
private release proposal, production image copy, migration, deployment, budget
increase or acceptance waiver. Existing task starts remain consumed. Applicable
patched-image native macOS/private-GCP tests, Safari's full Hub journey, held
Windows/remaining cells and explicit full DASH-006 owner acceptance stay open.
Approved support-policy and scoped operations/load/recovery document decisions
remain complete.

Production exposure remains open pending verified remediation or withdrawal.
The recorded containment/risk-reduction deadline is2026-12-31T01:19:15Z and
verified-remediation deadline is2027-01-02T01:19:15Z unless an earlier receipt
applies. A code merge does not close the finding or extend either deadline.
Fresh bounded staging/physical-restore leases, concrete private manifest review,
protected owner approvals and actual deployed version/health/cleanup verification
remain necessary for production remediation.
