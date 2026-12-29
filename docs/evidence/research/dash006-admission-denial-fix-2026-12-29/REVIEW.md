# Dashboard resource denial returns503 with native policy intact

**Final CI clearance: all50 checks pass at46add40.** The single targeted standard
Ubuntu Chromium prototype retry passes without a source/timing change. Its original
slider timeout and zero-container cleanup evidence remain. Standard macOS26 passes
without a paid selector. [Exact-head clearance](CI-CLEARANCE.json),
[retry job](prototype-retry-job.json). No new GCP run or merge is authorized.
The earlier progress/blocked-retry account below is historical.

PR160 candidate46add404b976d3401d9ae0ba832802b66f2c1bb1 catches the native
ResourceError alongside WorkspaceError at dashboard startup. The current grant
and cold-capacity rechecks still decide403/429 where applicable; an unavailable
resource reservation returns503. No native policy, quota, refund, reservation
history, environment, authentication, TLS or deadline changes. Only dashboard
Hub and regression tests change; all five runtime module bindings are recorded.
The [native read](../dash006-admission-scope-result-2026-12-29/REVIEW.md) confirms
daily quota exhaustion; the [earlier local HTTP proof](
../dash006-admission-denial-diagnosis-2026-12-29/REVIEW.md) reproduces500 before and
503 with the typed catch. The original GCP500 has no preserved stack/exact route.

**83 focused tests pass in3.33s,3 disposable-PostgreSQL cases skip; Ruff passes.**
New regression tests drive actual native SQLite quota exhaustion through immediate
and deferred spawn failure, verify503, exact retained attempt/CPU totals and zero
new running allocation. Grant revocation still yields403 and capacity denial429.
The suite includes reopening/readiness, Hub handling, retired-route HTTP denial
and native resource contention/termination controls. The first sandboxed run
passes74 cases but blocks8 localhost HTTP tests and1 ps-based descendant check;
the authorized local rerun passes all83 executable cases. No cloud or paid runner
is used by these tests. [Test output](local-test-result.txt), [patch](runtime-fix.patch).

The fix is pushed for normal CI; **previous all50 PASS applies to4e099c1, not this
new candidate**. No paid macOS selector is recreated. PR remains draft/unmerged.
The complete native Firefox private-GCP pass is retained at4e099c1; current46add40
has no loaded GCP/client proof yet. Chrome and other required cells stay open.

Next gates are exact-head CI, a fresh usable native UTC-day quota, an owner-reviewed
snapshot strategy under the unchanged50MB guard, and a new bounded full-client
lease. Only427 seconds remain and all15 approved starts are consumed, so no
400-second client window plus cleanup can be silently reserved. No automatic
retry, quota/history reset, backup change, merge, rollout or full owner acceptance.
Windows held, Safari automation Disabled. No new lease is requested prematurely.

CI progress:50 checks are registered. The standard macOS26 job passes on an actual
macos-26 runner, with no paid-selector recreation. Tested merge f024415 has the
same c0286ad tree as candidate46add40. One standalone Chromium Marimo prototype
fails waiting60 seconds for a slider; its controlled artifact confirms zero owned
containers. This direct-Marimo prototype does not invoke the changed Hub path;
the Chrome/Firefox prototype variants pass. No exact timeout cause is established.
One targeted standard-Linux rerun request is rejected by GitHub because the parent
workflow is still running, so no retry starts. Retain this failure and wait for
workflow completion before the single targeted retry; no timing/source relaxation,
GCP restart or paid larger runner is included. [Status](ci-failure-and-retry-status.json).
