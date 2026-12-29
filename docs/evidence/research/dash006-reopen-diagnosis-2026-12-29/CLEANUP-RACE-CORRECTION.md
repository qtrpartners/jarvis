# Cleanup race correction: third evidence-changing pass

The second candidate's first Firefox attempt fails during initial login, before
any viewer. One unchanged job replay passes login and reaches a managed GET409
while update cleanup changes the spawner state. Both old native sessions return
forbidden403 and both old routes return403. The full load and release transaction
cases pass and cleanup is verified. Both attempts and their exact archive digests
remain retained; neither failed functional case is counted as passing.

The first correction deliberately rejects a changing readiness snapshot to avoid
stopping a replacement session. That409 must not escape a read-only managed GET.
GET now returns the existing form on a changed snapshot. Authorized POST waits
for a background stop, then rechecks current native readiness before deciding
whether to reuse, stop or start. A concurrent start/replacement remains guarded;
authority outage and foreign binding remain fail closed. All cleanup, waiting
and startup share the original cold-readiness deadline. Grants are rechecked
while waiting and before returning a route.

Shared Hub reconciliation now claims `_stop_pending` before its first asynchronous
proxy deletion. This matches the maintained stop lifecycle's ownership ordering
and closes the opportunity for a request to race its stop or spawn against an
unclaimed reconciler. The claim is released even when proxy cleanup fails.

Three controlled GET race cases fail on the prior source and pass after this
correction. Integrated unit cases exercise a request waiting during real async
proxy cleanup, bounded timeout, revocation and failed-claim release. Combined
local dashboard/workspace/collaboration tests pass190, with65 fixture skips.
Ruff and `mypy jobs ctl` pass. Source hashes and the new candidate's validation
are bound separately in `candidate-validation-v3.json`; earlier provenance is
unchanged. Fresh native CI is required. No new GCP start or qualification rerun
occurs, and no owner acceptance is inferred.

This is the third correction pass. Any further unexpected native failure must
be reassessed against the preserved first failures before another correction or
provider run. No blind retry, time extension, relaxed gate or automatic approval
is supplied by this record.
