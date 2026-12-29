# Actual Chrome reaches GCP; initial viewers fail with HTTP500 observed

**Chrome's corrected bootstrap, normal private TLS, owner login/publication and
third-actor denial pass. The full client journey fails at initial_viewers with a
TimeoutError; Bob's browser context records one HTTP500 and no opened websocket.**
The original400s phase budget has not expired. This is a failed qualification,
not a pass or evidence that a longer client window is needed. PR160 stays draft,
unmerged and on hold. The complete [native default Firefox pass](
../dash006-five-module-gcp-result-2026-12-29/REVIEW.md) retains its exact subject.

## Subject and observed failure boundary

Owner-approved single operation `5d80e91105d345ee8e12b0923d9cd290` uses manifest
`1fe4f498c6cf234aa331c1c705a08f5b882476f9b369e58cdd544143d067569c` and candidate
`4e099c1d1b7a6d2f06b686be180afa36b0a27664`. All50 exact-head checks pass before
start. Initial and before-Chrome loaded proofs match all five exact runtime hashes
and live controller PID2199. No after-success proof is fabricated.

Actual Chrome159.0.8154.113 on macOS15.1 ARM64 launches with sandboxing, normal TLS
and task-profile CA trust. The [helper receipt](profile-trust-receipt.json) proves
the existing-HOME integration fix works. The [window reservation](client-window-reservation.json)
provides400s child/420s command and120s post-case reserve, with756 test seconds
remaining at launch. The [controlled result](macos-chrome-controlled-result.json)
records verified chain/hostname/exact leaf and rejected untrusted CA for all three
private origins. Owner publication passes in31.454s. Third-user denial passes.

At initial_viewers, Alice's context records6 opened/6 closed websockets and25
received frames; Bob records0 websocket opens and one500. The report stores no
complete cold-pair timing because the list assignment never completes. It does
not retain the failed request's exact route, so the500 cannot be confidently
attributed to managed GET, Open POST, OAuth, an asset or another handler. No
specific server exception, native-state cause, browser defect or application fix
is claimed. Update/rollback reopening, independent widget qualification, both
revocation observers and normal journey unpublish are not reached. Cleanup's
unpublish is separate from the journey acceptance gate.

## Confirmed observation gap and local correction

The server exception observer source is frozen/uploaded, but candidate_hub installs
it only when manifest.exception_observer is true. That flag is absent from the
executed manifest, so the observer is inactive. The old observer also wraps only
DashboardPage.post, leaving GET/OAuth/fallback500s unobserved. Initial viewer calls
do not request the optional navigation diagnostic. The cleanup correctly removes
the operation directory, including its private server log; no controlled exception
receipt exists. Backups are not opened to recover missing evidence.

The [offline observation correction](observation-preparation/README.md) rejects a
missing/false/malformed activation flag and observes sanitized actual Tornado500s
from GET and POST without changing original HTTP responses. Five local tests and
Ruff pass, including privacy and record-count bounds. It is **offline preparation
only**, not applied to the immutable executed bundle or production candidate,
and has no cloud receipt, claim or run. A future diagnostic must also verify
observer readiness before browser launch and collect bounded initial navigation
route/status/phase evidence before cleanup. Do not rerun unchanged qualification
or treat this observation fix as the cause/fix of the application500.

## Independent cleanup and accounting

Final cleanup unpublishes and verifies zero owned viewer containers/networks/home
images and native sessions; client resources and the operation directory are
removed. Browser closes; task profile/HOME/CA/config, relay/socket and candidate
override are removed. [Independent VM](independent-stopped-vm.json) and [local](
independent-local-cleanup.json) readbacks confirm TERMINATED, original1800s STOP/
no automatic restart, zero scoped processes and no client-store residue. Existing
approved server-side snapshot metadata is retained privately; no private backup
contents are read/downloaded/parsed.

This attempt uses395 conservative seconds: **8071/9000s aggregate**, leaving929s.
The total incremental client-plan cap remains **USD2.35**; costs use the retained
quote model, not invoice reconciliation. Eleven plan starts are consumed and
**no approved start remains**. No automatic retry, merge, waiver, rollout or full
owner acceptance is authorized. Windows remains owner-held, Safari automation
Disabled; other required declared client/version cells stay open. See the
[owner-readiness matrix](../../../dashboard-gcp-owner-acceptance-readiness-2026-12-29.md).
