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

Fresh exact-head CI is running. The earlier eb15fc0 set of50 passing checks used
base b27290f and test merge86007f5; it does not establish current-main integration.
Require all50 current-head checks and all12 PR workflows, including no rejected
workflow outside check counts, and verify the tested merge tree equals the
reviewed tree. No current-head all-pass claim or exact merge approval is made.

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
