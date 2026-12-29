# Full native qualification attempt: update old-route denial failure

Status: **approved one-start attempt completed; qualification failed; cleanup
verified**. Reviewed 2026-12-29T15:07:24.127119+00:00. Implementation/review: Codex. Accountable
research/security/data/operations owner: Joshua Myers. PR160 remains draft/unmerged;
all 50 current-head checks still pass. No further provider start is authorized.

## Result and exact failure boundary

The owner approved the [frozen full-qualification integration and fresh lease](
../dash006-persistent-qualification-2026-12-29/REVIEW.md), including the increases
to 7400 aggregate seconds and USD2.10 total incremental client-plan cap. The single
approved operation `fc7bc96cd07140d8bbe28e9c6fe37b41` stopped at the first required failure, before either
persistent group/source observer was invoked. Chrome was not started.

Native macOS15.1 arm64 Firefox146.0.1 passes normal private TLS/login/publication,
both initial viewers, independent actual widget state, third/copied-route denial
and reconnect. Initial cold opens are33.672/32.673s; widget checks0.868/1.720s;
reconnect4.932s. The current-session lookup succeeds over the owned SSH master.
Both current native sessions return200 before the update. Update publication
receipts pass in19.482s. Afterward, native authorization returns403 for both old
session IDs, but Alice's old route does not meet the independent exact-denial gate.

| Post-update check | Observed result |
|---|---|
| Alice old native session |403; native rejection established |
| Bob old native session |403; native rejection established |
| Bob old route |403 at0.159s into route polling; combined check0.313s; pass |
| Alice old route |12 HTTP302 replies and one request timeout; no required403/503 |
| Alice combined native/route gate |**ActiveDenialExceededFiveSeconds at5.001246s; fail** |
| Update/rollback reopening |Not attempted after the prior required denial fails |
| Group/source revocation observers |Not reached; full-journey GCP integration unqualified |
| Native actual Chrome |Not started; first required Firefox failure stops the phase |

Alice's first retained302 is3.105s into its route poll and last4.737s; these are
relative to that poll, not the shared five-second clock. One request times out.
Native403 before the route poll is recorded separately. No elapsed value is rounded
down, redirect followed or302 accepted to turn this into a pass. The report's
overall400s browser budget did not expire: the five-second assertion failed.
See the [controlled report](native-run/macos-firefox-controlled-result.json) and
[boundary analysis](update-denial-boundary-analysis.json).

Redirect destinations, route kind at capture and cookie-presence/expiry metadata
were not retained. The evidence therefore establishes native rejection plus an
unaccepted old-route redirect sequence, not its authentication/route root cause or
a demonstrated unauthorized data response. No production fix or relaxed denial
predicate is justified by this record alone. Persistent revocation instrumentation
was not executing when this earlier gate failed; this run cannot validate it on
GCP or attribute the302 to it.

## Exact subject and retained evidence

The [manifest](native-run/candidate-manifest.json) SHA256 remains
`cfaaabe2a8911ed7cda60afea5db0441cf32feb48bda291bdc0758d30ef9dd7f` and all 43 frozen
files match. Firefox uses the prepared BrowserProbe SHA256
`6018b33d2d31d63a33526120a5414e1b6fb6565df422c60705350a33ee5fe3e2` with normal TLS/CSP, task-only CA/profile and default
network preferences; the observed network.notify.changed override is false.

Controller `dc6188a9fab4e2c865299c7326d9213b2dfba563` and all four loaded hashes match the
reviewed candidate initially and immediately before Firefox, with live MainPID2120.
An after-client module/PID proof is not reached because the required case fails.
The app source `d50690b`, immutable image/profile/lock and unrelated remote payload
remain fixed. This run adds no production source, performance/load or physical
replacement recovery acceptance. The [review index](result-review.json) binds
the retained structured execution, approvals and cleanup reports.

[Both complete Linux journeys](../dash006-qualified-clients-2026-12-29/REVIEW.md)
remain passing on this four-module controller. The [earlier native run](
../dash006-native-result-2026-12-29/REVIEW.md) passed update/rollback reopens then
failed group-cleanup observation. Its historical cleanup instant remains unknown.
The separate [fresh group timing diagnostic](
../dash006-timing-diagnostic-result-2026-12-29/REVIEW.md) observed timely cleanup,
without retroactively reclassifying that failure. Local integration's218 tests and
two subtests remain passing; no source changed during this attempt. These scopes
remain separate from the failed full native journey.

## Cleanup and resource accounting

The coordinator stops on the Firefox failure, closes the browser and removes task
profiles, CA/config/HOME, relay/control socket, helper/override/operation directory
and owned client resources. Operator cleanup unpublishes separately and verifies
zero native registry sessions, owned containers/networks/home images. It does not
retroactively satisfy any failed client assertion. Existing server-side final
backup routines run; only structured cleanup evidence is copied, with no private
backup access/download/parse or raw private logs/configuration in this packet.

The VM is **TERMINATED**, and original1800s STOP scheduling is restored and checked
independently: [VM readback](independent-final-stopped-vm.json). A separate
[local readback](independent-local-cleanup.json) finds zero operation-scoped browser,
observer, relay or SSH processes and no task control socket.

The conservative lease is **317 seconds**. Usage is now **6,529 / 7,400 seconds**,
leaving **871 seconds**; the **USD2.10 total incremental client-plan cap** is binding.
The USD11 GCP, USD25 combined and USD5 cleanup allocations are unchanged. All seven
plan starts are consumed. Remaining time is not start authority, and another
1000s lease plus120s stop/readback reservation would exceed the remaining871s.
No automatic retry, merge or full owner acceptance is included.

## Next diagnostic and acceptance boundary

Before another qualification attempt, identify the302 path with privacy-bounded
metadata: captured old-route kind; redirect scheme/host/path categories with no
query or raw session identifier; current exact native authorization; and cookie
presence/expiry booleans, never cookie values. Keep max_redirects=0, the original
five-second clock and exact403/503 old-route predicate. Follow-up source or local
replay should distinguish a genuine auth redirect from stale/wrong route handling
before proposing a confirmed fix and new bounded provider lease. The present
record is insufficient to choose that cause. No new diagnostic start is authorized
by this handoff, and private backups are excluded from diagnosis.

PR160's exact source/CI and previous Linux results are ready for ordinary review,
but native qualification stays blocked. macOS Chrome's full journey is unattempted;
Safari's strict certificate/editor gate and macOS Intel browser cells remain open.
Safari automation stays Disabled, Windows stays owner-held and full research/
security/data/operations acceptance remains pending. No client waiver or JPR030
editor acceptance is supplied.
