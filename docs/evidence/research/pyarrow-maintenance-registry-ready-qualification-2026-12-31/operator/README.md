# Proposed frozen operator lifecycle — execution is not approved

Source PR #172 is integrated at 930e523 with all 50 main checks/all 12 first-attempt
push workflows passing. This directory contains a private reviewed Terraform plan
and unexecuted operator programs. No live IAM apply or new qualification start is
authorized by source integration or by these files. Runtime approval filenames
are absent until an explicit owner decision on the new frozen review.

The saved-plan apply guard verifies separate IAM approval, its exact plan hash,
source/main CI, deadline and unchanged canonical state generation. It permits one
apply command and verifies repository membership afterward. Raw plan/state and
private inputs stay in the mode0700 iam-plan-private directory and are never
published.

The one-use dispatcher requires the exact applied registry membership, fresh
source/main and membership checks, baseline and unused per-phase authority.
It records intent/counter before its one POST and resolves uncertain responses
using reads only. It automatically arms the actual-job-start/resource observer.

Before recovery exists, the source-pause supervisor verifies the same reviewed
staging notebook, stops it once, reads TERMINATED, and arms restoration. Dispatch
then requires a fresh supervisor heartbeat and the completed pause. Early external
GitHub review cannot race the source pause. The source pause includes approval
wait:180minutes until cancel,25minutes cleanup and five restoration, at most 210.
No confirmed dispatch within ten minutes causes restoration without another start.

The observer's SQL reads include mandatory instance scope and exact-run requested
targets that are not yet in inventory. Ownership and immutable-identity guards
remain. Failed reads cannot become empty lists. Observation durations are
monotonic and do not represent server cleanup time. The final recovery verifier
binds trusted qualification, independent cleanup, original source identity,
pre-dispatch pause and restoration chronology; supervisor uncertainty blocks a
qualification claim. GitHub whole-second timestamps are checked with the ordered
local dispatch intent.

All 69 offline controls and Ruff pass. Test providers/processes are mocked; these
checks are not a fresh live physical restore. The exact image/source/runtime,
retained verifier, standard signatures, actual separate named GitHub reviews,
first-failure stop and cumulative USD 5 lease boundaries remain mandatory.
No production restart, image copy/publication or full DASH-006 acceptance is
included. Windows remains held and required.
