# Prepared instrumented qualification: owner time extension required

One additional start of the same stopped GCP VM, capped at 1,200 seconds with
provider-enforced STOP and automatic restart disabled. Tests stop at 1,050 seconds;
120 seconds are separately reserved for stop/readback. Default-profile Firefox
runs first; actual Chrome follows only with at least 500 test seconds remaining.
The existing 120/30/5-second readiness/query/revocation gates, TLS/CSP, two viewers,
identity and resource caps stay unchanged. Sanitized POST exception metadata is
collected before cleanup. The complete journey includes update/rollback reopening,
current denial and actual session removal, reconnect recovery, and unpublish/retry.
Any failure stops the phase; the earlier HTTP500 remains retained and unresolved.

Existing conservative usage is 3,394 of 3,600 seconds, leaving 206. A complete
attempt cannot fit. Proposed aggregate time ceiling: 4,800 seconds. One new
1,200-second lease plus 120 seconds reserve makes 4,714 seconds total. This is a
time-extension request, not a new USD2 allocation. Using the original retained
regional quote, the revised aggregate cost model is USD1.6186006613 including
10% contingency, below the unchanged USD2 cap. This reuses the existing quote
and egress/operations allowances; it is not a new price quote or invoice.
USD11 GCP, USD25 combined and USD5 cleanup reserve remain unchanged.

Runtime controller remains candidate `7bdae9e3ac9db59d4cd74c66d4d04287ed3b73da`.
Preflight requires its exact source hashes and all 50 PR checks. It first requires
an explicit owner time-extension receipt bound to this exact manifest. That
receipt is absent, no start is reserved, and no provider mutation executes while
it is absent. The receipt records a future owner instruction; it grants no
independent authority. All32 local checks and two subtests pass, including a
missing-approval check that fails before CI, cloud access or a start reservation.

The private executable bundle is
`/Users/josh/jarvis-dash006-client-qualification-2026-12-28/pending-instrumented-qualification`.
Its source archive and manifest are retained beside this review. No additional
run is currently authorized. No new VM, billing, IAM, firewall, system trust,
DNS/proxy change, Safari setting change, merge or full owner acceptance is included.
Windows remains held. Remaining macOS browser cells require their own completed
prerequisites and bounded resource disposition; this run does not accept them.
