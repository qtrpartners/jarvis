# Actual result: false heartbeat denial; independent containment passes

**Qualification FAILED at prepare/feed. Intended worker-loss/job-cancel case NOT REACHED.**
Owner-approved source775c7c3f/lease5e791343 began 2027-01-01T01:30:24.976200+00:00.
The120-second VM-create reply correction worked; all4VMs/clean boots were created
with bound IDs and terminal operations. All3role bootstraps cached fixedF460,
started0containers and proved10masks. All12scoped IAM grant readbacks passed.
Initial3role stops completed; absolute schedules persisted. Childscope passed
the exact CloudAdapter constructor. One1h task key registered; all3strict native
authentications and inhibited checks passed. Control preparation passed.

Before feed's remote prepare action,the post-intent liveness check raised
**Independent supervisor heartbeat missing/stale**. No feed prepare command was
dispatched; no action/authentication was repeated. No activation,actual version
verification,jobPATCH,submission/execution or intentional workerSIGKILL occurred.
The worker exited1 after its own verified containment,not the expected−9.
[Structured actual result](ACTUAL-RESULT.json).

## Confirmed clock/slot false negative

[Recorded timing](HEARTBEAT-TIMING.json), UTC January1:

| Event | Time | Observation |
| --- | --- | --- |
| Previous heartbeat read | 01:50:23.855 | slot643 record age8.855s accepted |
| Feed prepare intent written | 01:50:24.345 | no remote action yet |
| Original current-slot read | 01:50:25.224 | slot644 returns404 after boundary crossing |
| Supervisor publishes new slot | 01:50:25.427 | slot645 available |
| Worker reads frozen older slot | 01:50:25.671 | slot643 age10.671s;slot645 never looked up |

The reader selected its original slot pair before the RPC crossed the boundary.
The supervisor was alive and had published the new slot before the second read.
Pulse timestamps were also rounded down to slot start: slot643's stored01:50:15
was only published at01:50:19.131. Network/admission-delay diagnosis from the prior
attempt remains separate; this failure has a deterministic source-level cause.

The exact separate GCE supervisor independently contained the preparation failure:
**200.661154 real seconds / 10 samples**,
all3roles stopped,job idle,known operations resolved,errors empty. Its own metadata
credential and bound VM identity were used; no operator SSH/key dependency.
Complete export:5parts/1480records,all scope/part hashes verified. This proves
the ordinary preparation-failure containment case,not the intended worker-loss
and actual owned-cancellation case. The worker also reports containment true.

## Cleanup and remaining authority

All4taskVMs/auto-delete boots, idle same-UID job,162generation-bound stateobjects/
bucket and3taskaccounts deleted;4customroles inactive in provider retention.
All12task grants removed,including the2staged readers;existing managed identity/
role/preexisting baseline preserved. All19provider operations (17Compute/2Run)
DONE/error-free. The215HTTP-accepted manual mutation receipts are a **subset**:
worker/supervisor/arming traces and one key add/remove are retained separately.

The exact registered key was removed once,other OSLogin keys preserved. Owned
masters/IAP processes absent;keypair,3known-host files and3empty control dirs removed.
Independent cleanup passes **221.944553 real seconds / 10 samples**
at 2027-01-01T02:10:10.233089+00:00,including all taskresources/grants/access absent,
managed baseline preserved,originals stopped/protected/unchanged and sameidlebatch.
No resources/processes from this phase remain active.

The phase is consumed; USD1.50phase/USD16cumulative stays approved and all worst
cases15.6989480450 retained,not reclaimed or called a bill. No automatic retry.
The [corrected heartbeat candidate and separate lease](../pyarrow-real-adapter-heartbeat-qualification-2027-01-01/REVIEW.md)
require fresh exact-head CI and one-phase/cost authority. FindingOPEN; original
2027-01-02T01:19:15Z deadline unchanged. No original repair,merge,deployment or full DASH-006 acceptance.
