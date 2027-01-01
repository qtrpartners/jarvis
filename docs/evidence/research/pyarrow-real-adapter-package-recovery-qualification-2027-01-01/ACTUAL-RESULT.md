# Actual result: runtime and cancellation pass; frozen verifier fails

**Overall qualification FAILED. The frozen watcher did not complete verified containment.**

The approved phase began 2027-01-01T03:51:21.187863+00:00 with source
`5cff5d82a5fd035af8729c470478221896e61c15` and all fifty exact-head checks passing. All four new VMs/boots,
twelve grants, three package/mask/image bootstrap proofs, initial STOPs, exact
scope constructor, one key registration and independent watcher arming passed.
All nine package transfers used one attempt with their original pinned checksums;
the package timeout-recovery path remains fault-tested locally.

## Actual native journey and worker-loss fault

All three strict native authentications and all **twelve native actions** passed.
Every role was prepared before activation; actual isolated containers on control,
feed and notebook reported **Airflow3.3.2, PyArrow26.0.1 and Arrow C++26.0.1**.
Application units remained masked. These were isolated version containers, not
original production application activation. One image-preserving job PATCH and
one probe submission completed. The durable scoped fault trigger was collected;
the single worker exited−9 by intentional SIGKILL and was never relaunched.

The independent watcher detected `worker-heartbeat-expired`, stopped all three
roles and sent exactly one owned-execution cancel request (HTTP200). The known
PATCH/submission/cancel operations are DONE/error-free. The execution's explicit
Completed/CANCELLED transition occurred **50.429916 seconds after creation**,
inside the configured120-second task limit. No startTime was reported: this is
evidence for canceling the submitted **queued execution**, not a running-task
cancellation or successful probe. UID, token and image matched the scope.
[Timing](CANCELLATION-TIMING.json).

## Confirmed source verifier bug

Cloud Run returned generation=observedGeneration=2, taskCount=cancelledCount=1,
no running/succeeded/failed tasks, and `Completed=CONDITION_FAILED` with
`executionReason=CANCELLED`, while omitting completionTime. Its older Started
condition remained RECONCILING. The frozen `active()` predicate used the absent
completionTime and kept calling that execution active. The watcher timed out
waiting for inactivity and then rejected readback. Its retained result is
**containment_verified=false**, errors `owned-probe/TimeoutError` and
`readback/RuntimeError`, observation=null. No real180-second watcher observation
window completed. It is not relabeled as passing.

All **two trace parts / 1,896 records** were scope/hash verified. The actual
resource reproduces old active=true/new active=false in the
[recorded regression](RECORDED-STATUS-REGRESSION.json). Google documents FAILED
as terminal and CANCELLED as user cancellation in
[Condition](https://docs.cloud.google.com/run/docs/reference/rest/v2/Condition),
with generation, conditions and canceled task counts on
[Execution](https://docs.cloud.google.com/run/docs/reference/rest/v2/projects.locations.jobs.executions).

Candidate `b8f264ec0cc80ebcc4b18b50e6ffdc9024e83aa5` recognizes only explicit
terminal cancellation with one Completed cancellation condition, current matching
positive generation, no reconciliation/running/success/failed tasks, and all
desired tasks canceled. Unknown, partial, stale or malformed evidence stays
active. Ownership and operation checks remain; a canceled probe still cannot
pass the successful-probe gate. **150 focused source tests/27 new regressions**
and Ruff pass. This source correction is not GCP-qualified by the failed run.

## Separately established cleanup

A separate read-only observer using the corrected local status reader verified
exact owned cancellation, stopped roles and resolved Run operations for
**255.126619 real seconds / 10 samples**. This was
manual cleanup evidence; it did not replace the failed independent GCE verifier.
Only task-owned masters were closed without fallback. The exact registered key
was removed once, other keys preserved; three known-host files, the keypair and
three empty socket directories were removed. No task native/IAP process remains.

All twelve grants, including both staged readers, were removed with the managed
identity/role/baseline preserved. All four VMs/auto-delete boots, exact owned
terminal execution/job, 151 generation-bound state objects/bucket and three
task accounts were deleted. Four custom roles remain inactive in retention.
All **22 known provider operations** are DONE/error-free:17Compute and5Run.

Two independent absence windows hit Resource Manager read429s (2,400
reads/minute/project). Their partial samples were retained. A third read-only
observer uses sixty-second sample spacing, resets the entire stable window after
any429 and requires ten fresh passing samples including all IAM checks. There
was no workload or mutation replay, quota change or check omission.
Final independent cleanup passes **581.211579 real seconds /
10 samples**, at 2027-01-01T04:43:19.996086+00:00, confirming task resource/grant/key/
local absence, inactive roles and stopped/protected/unchanged originals with idle
batch. [Structured evidence](ACTUAL-RESULT.json).

The phase is consumed. USD1.50phase/USD20.50cumulative bounds remain the old
authority; all worst cases USD19.3326468650 stay retained, without reclaim or
final-bill claim. The [corrected-status fresh lease](../pyarrow-real-adapter-cancel-state-qualification-2027-01-01/REVIEW.md)
needs a separate owner/cost decision and all new exact-head CI checks. No
replacement is approved. FindingOPEN/deadline2027-01-02T01:19:15Z unchanged.
No source merge, image publication/promotion, original production boot/write,
deployment or full DASH-006 acceptance. Original physical repair, production
registry route, patched clients/Safari full Hub and held/required Windows remain.
