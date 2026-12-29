# Live capture verified; publication409 blocks the500 diagnostic

**The active-capture canary passes in the actual GCP Hub. The diagnostic then
stops at owner publication HTTP409, before initial viewers; the original Chrome500
is not reproduced or diagnosed.** A later snapshot guard failure leaves remote
operation cleanup incomplete. The VM is independently stopped and original policy
restored. No qualification, application fix, complete cleanup or owner acceptance
is claimed. PR160 stays draft/unmerged/on hold.

## Exact run and active proof

Operation `e7581b60383445f2a980d2d0af9338e3` consumes the single approved
[active-capture start](../dash006-http500-active-capture-2026-12-29/owner-client-plan.json),
manifest `5aac02eb215b6d7532305834ad0a80ec6ec6129e355523cad3abe56d1e36f8d6`.
All50 exact-head checks pass at4e099c1. Initial and before-Chrome loaded proofs
match all five runtime hashes and live PID2096. [Live canary capture](live-canary-capture.json)
contains the expected synthetic CaptureCanaryError500, source frames and matching
observer SHA `afd130c4a1fe503828af9d0c8c3edf6d71cdb63bc536e74463d3000a6028a6a4`.
The real JupyterHub inherited error dispatcher is hooked; synthetic evidence is
clearly labelled and supplies no application500 reproduction.

Actual Chrome159.0.8154.113 launches normally with task-profile CA trust, normal
private TLS and sandbox. Its [reserved diagnostic window](client-window-reservation.json)
is240s/260s command/120s post-case, with548 test seconds remaining at launch.
The [controlled report](macos-chrome-controlled-result.json) records stage
owner_login_and_publication, AssertionError OwnerReleaseHTTP409 and no first500.
The phase budget has not expired. Publication does not produce a passing receipt;
initial viewers, widgets, update/rollback and revocation are not reached.
Source confirms the owner release POST maps WorkspaceError/psycopg.Error to409;
its precise underlying lifecycle/SQL cause is not captured. No cause is invented.
Page navigation events retain only allowed route/method/status labels; the owner
API assertion is the409 evidence. All four server collections contain only the
one labelled canary, with no real500 exception. Capture is collected before client
cleanup and again before operation cleanup. Normal failure/stop gates remain.

## Cleanup failure, safe state and evidence limits

[Final viewer cleanup](final-owned-cleanup.json) records unpublished state, zero
viewer containers/networks/home images and zero live native sessions. Browser
closes and local HOME/profile/CA/config/relay/socket are removed; no operation-
scoped local process remains. The candidate override is removed. [Independent VM](
independent-stopped-vm.json) confirms TERMINATED, original1800s STOP/no automatic
restart. [Partial-cleanup proof](independent-partial-cleanup.json) deliberately
keeps overall_cleanup_verified=false.

The ordinary snapshot command raises AssertionError at provider_backup.py:63,
`assert 0 < len(result.stdout) <= 50_000_000`. The exact statement is verified
from the task traceback; only [sanitized metadata](snapshot-failure-metadata.json)
is retained publicly. The previous successful SQL dump was49,477,113 bytes at
18:46:56Z; the current size is unknown, so no exact size/oversize result is inferred.
No private backup is opened/read/downloaded/parsed, and the50MB guard is unchanged.
The failure occurs before a new archive is created. Because snapshot and task
removal share one try block, operation-directory/marker/label cleanup is skipped;
no final client-cleanup receipt exists. That is a confirmed cleanup ordering gap.
Existing databases and backup retention stay unchanged. Full cleanup/fresh snapshot
must remain unresolved rather than being treated as success.

The run uses213 conservative seconds: **8284/9000s**, USD2.35 unchanged. Twelve
starts are consumed; no approved start remains. The next [concrete recovery](
../dash006-cleanup-recovery-2026-12-29/REVIEW.md) is cleanup plus read-only failure/
size metadata, not another browser/publication retry. It requires one new start
approval. Preserve the complete earlier exact-candidate Firefox pass, the prior
Chrome500 and this new409/cleanup failure as separate subjects. Windows held,
Safari automation Disabled; no automatic retry, merge or full owner acceptance.
