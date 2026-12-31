# One recovery-only replacement lease

Status: prepared; **not approved and not started**. The previous lease expired at
08:00Z December 31. Both of its dispatch starts and its staging pause are consumed.
This review grants nothing until the owner explicitly approves it.

## What happened

[Recovery 52907930195](https://github.com/qtrpartners/jarvis/actions/runs/52907930195)
was canceled after its supervisor lost a GitHub run-metadata read at 06:35:38Z.
GitHub records no named staging approval and a completed canceled job with **zero
steps**. No credentials, image verification or restore exercises ran. The original
control-call stderr was not retained, so its underlying cause is unknown.

The supervisor issued cancellation and attempted source restoration. Its start
command returned nonzero, but GCP's same-target start operation completed
successfully at 07:08:48.510Z. A fresh same-ID RUNNING readback was retained at
13:12:06Z; no additional start was needed. Do not substitute the failed command's
response time for server operation timing or claim a contemporaneous RUNNING
readback that was not retained. [Diagnosis](CANCELLED-RUN-DIAGNOSIS.json).

[Read-only cleanup](CANCELLED-RUN-CLEANUP.json) independently confirms no matching
drill resources or pending clone operations across 202.318 seconds and six
observations. Missing logs were not treated as empty logs: exact completed-job
metadata proves there were no executed steps. The source remained same-ID RUNNING.
This is cleanup evidence, not a physical recovery pass.

## Requested authority

Approve **one new physical-recovery dispatch**, using unchanged main harness
`930e52366ae4a17515d07bbf91c2f188c06c8fc3`, followed by cleanup and restoration.
No new integration, IAM apply, publication, image rebuild or automatic retry.
Apply no additional repository grant: the existing scoped Reader is freshly
verified. All 50 exact-main checks/all 12 first-attempt push workflows pass.

Reuse [integration 52905697927](REUSED-INTEGRATION-RECEIPT.json), which passed the
trusted actual-artifact consumer, success output, controlled failure, remote logs,
workflow cleanup and 214.760 seconds of independent repeated absence checks at
this exact same harness. Revalidate its retained immutable artifact with the
trusted consumer before pausing the source. The repaired local operator changes
neither its application harness nor its frozen image.

Dispatch and actual first protected job step must occur before
**2026-12-31T16:00:00Z (11:00 a.m. Indianapolis, December 31)**. The run gets at most
180 minutes from its actual first job step, with 30 minutes cleanup/readback reserve.
Cancel an unstarted task run at the cutoff. A started phase retains its bounded
window. A separate actual **named GitHub staging review** remains mandatory.
Approve this lease only when available to complete that review promptly.

Approval includes one graceful stop of staging notebook
`research-stage-notebook`, original identity `1655388099525320374`, and restoration
of its original RUNNING state. Active staging sessions can be interrupted.
Verify TERMINATED **before dispatch**, with the restoration supervisor already
armed. Obtain a confirmed dispatch within ten minutes after pause verification.
Approval wait counts toward the source-pause bound: cancel after180 minutes from
pause request, reserve 25 minutes cleanup and five restoration, at most 210 minutes.
Late review shortens available test time. No production VM may be started.

## Frozen subject and resource limits

Keep image
`us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base@sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d`,
source/config `b36741c9100ec5fb2f7cc23d29caa75add1e18da`, tree
`55a9961ae1444d92b07d6fc8c0d3227e64458ae8`, Airflow 3.3.2 and
PyArrow/Arrow C++ 26.0.1. Retain original failed publication 52795592386 and
successful verifier 52819616152/artifact 18269616400. Fresh standard signature
verification is mandatory; no identity or verification bypass.

Only qtr-jarvis-stage/us-central1/us-central1-a. One PostgreSQL 16 db-g1-small/
10GiB SSD PITR clone; one snapshot of the 200 GiB notebook data disk; one 200 GiB
restored disk; one private n1-standard-1 replacement with 20 GiB boot disk, no
public address, attached service account or scopes. Beyond existing grants, the
recovery identity may receive only the previously reviewed replacement-instance-
local OS Admin Login binding. Keep databases, source disks, existing backups,
project IAM, networking, billing and retention policy intact. Restore/delete
only unique task object/state generations. Refresh identities, current source
state, sizes, PITR, managed snapshot schedule and retention bounds before acquisition.

Require all five recovery exercises, all four cleanup results, a fresh physical
SQL/Airflow restore validated with the exact image on a separate runnable target,
RPO 300/RTO 7200 seconds, trusted actual-artifact validation, independent repeated
resource absence for at least 180 seconds, and same-ID source RUNNING restoration.
First required failure blocks progression. Preserve ownership/immutable-ID guards;
failed metadata reads never become empty lists. [Original detailed resource and
evidence boundaries](https://github.com/qtrpartners/jarvis/blob/2c1171c47bd2873c5d3eb7358d0e061123e7979e/docs/evidence/research/pyarrow-maintenance-registry-ready-qualification-2026-12-31/REVIEW.md)
remain unchanged except the explicitly replaced start/deadline and local controls.

## Confirmed operator fixes

[Failed-call diagnostics](operator/control_diagnostics.py) now retain bounded
stderr/stdout tails, full-value hashes, exit/timeout and control-call duration in
a local mode 0600 file. It is private and must never be published. Commands are
issued once; read or control errors do not trigger automatic retries.

[Restoration](operator/staging_pause.py) now checks fresh same-ID server state
even after a nonzero/timeout start response. It never repeats start, never accepts
a different identity or non-RUNNING state, and explicitly retains the command
error alongside any verified restoration. Start-command timeout is reduced to
240 seconds, leaving 30 seconds for each surrounding metadata read in the five-minute
restoration reservation. An unavailable readback still blocks a restoration claim.
The earlier supervisor-error guard still blocks full qualification after a lost
required read; this change does not convert a failed recovery into a pass.

All 76 offline safety tests and Ruff pass. Full controls and tests are frozen under
[operator](operator/); they have not executed a new live pause or dispatch.
The operator machine must stay awake and connected through cleanup/restoration.
Observers, workflow cancellation and budget alerts are not provider billing kill
switches; API/ownership/cleanup uncertainty requires escalation and no additional work.

## Cost and production boundary

Keep **USD 5 total incremental across all prior and proposed maintenance attempts**,
not an additional USD 5. [Cost model](COST-MODEL.json) stays USD 4.969357485, rounded
up to 4.97. It retains full CPU/memory allocations for both completed integrations
and the prior failed-start allowance. Canceled recovery 52907930195 had zero steps
and no drill resources, so its unused recovery resource reservation carries forward.
There is no ceiling increase and no new integration reservation.

Reserve 3.5 hours of clone/VM/disks, full 200 GiB snapshot live storage plus up to seven
days recycle retention, 20 GiB/30 days clone-backup contingency, and the retained
logs/network/evidence allowance. No final backup opt-in or source-backup changes.
Existing baseline, publication and client-plan caps remain separate; standard
public Ubuntu runner compute only. Cost rates and sources remain the dated inputs
in the linked frozen model, not a final provider invoice.

[Production containment readback](PRODUCTION-BOUNDARY.json) confirms the original
three VMs stopped and zero active batch executions. Manual invocation freeze
remains required; production's configured image is not repaired and the finding
is OPEN. No production restart, deployment, image copy, rollback/migration,
deadline extension, browser/VM start or full DASH-006 owner acceptance is included.
Windows remains held and required. Cold-host production startup/failure review
and separate production authorization remain necessary after recovery qualifies.
