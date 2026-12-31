# Proposed operator readiness controls — not an execution lease

Status: unexecuted preparation bound to PR172 head0dc2add and its prospective
normal merge tree17ff50d. No owner execution approval file exists in this directory.
No cloud resource or source notebook has been started/stopped by this proposal.

The observer's pending-clone read now supplies mandatory --instance for every
known SQL instance and includes the exact-run requested clone target even when
it has not appeared in inventory. Missing logs, an unreadable operation list,
multiple targets or a changed source stop the check. Deletion ownership guards
remain in place. This fixes the confirmed read-only query defect; live cleanup
of the consumed attempt used the separately retained read-only verifier.

The pure pre-dispatch guard requires fresh exact-source approval, an unused
recovery dispatch, the same staging notebook, a completed TERMINATED readback
and a request timestamp after that readback and before the approved cutoff.
It rejects production, changed identity, RUNNING/STOPPING state, missing approval,
consumed dispatches and reversed/naive timestamps. It performs no cloud call.

All40 offline controls and Ruff pass. These are component controls. Before a
fresh lease is reviewable, integrate the guard with a bounded pre-dispatch pause/
restoration supervisor and actual one-use dispatcher, verify the source/IAM
baseline, and freeze the complete lifecycle and budget. The older post-dispatch
pause sequence must not be reused. Live IAM apply, new starts and production
restart remain unauthorized by this preparation or by PR172's source proposal.
