# Admission denial and qualification handoff

Candidate `46add404b976d3401d9ae0ba832802b66f2c1bb1` returns a bounded response
when a dashboard viewer cannot reserve native resources. A503 does not mean the
viewer started. Check current grants, native capacity, catalogue revision and
the actual environment's reservation ledger before another attempt.

| Viewer start response | Interpretation and next action |
|---|---|
|403|Current authorization denies access; do not treat another route or account as an access workaround.|
|429|The current dashboard/native capacity check is busy; inspect active native state and cleanup before retrying.|
|503|Startup/readiness or native resource admission is unavailable. Identify the denial; a completed session can still retain its full daily reservation charge.|
|500|Unexpected error remains; retain bounded request/status/exception metadata before task cleanup. A synthetic capture canary is only observer verification.|

For this retained deployment, GCP project naming does not determine the native
admission scope. Read `HubConfig.environment` and require native policy binding;
the measured value is `dev`. Use the real UTC day and registered base/managed
catalogues. On December29,94 small reservations charge172,020 CPU-seconds; a new
1,830-second reservation exceeds172,800. Cleanup releases concurrency and retains
the charge. The next native UTC day begins2026-12-30T00:00:00Z; no history reset,
refund, quota increase or environment switch is authorized. Re-read actual quota
before reserving a new journey rather than assuming availability at that time.

| Resume gate | Evidence / action | Owner |
|---|---|---|
|Exact candidate CI|All50 normal checks pass at46add40; original Chromium prototype failure and its single passing targeted retry remain. Standard macOS26 passes without a paid selector.|Maintainer|
|Admission budget|Require matching runtime catalogues, native environment and enough daily CPU/memory/concurrency for the entire declared journey.|Maintainer/operations|
|Snapshot readiness|Last measured dump51,289,857 bytes exceeds the unchanged50,000,000-byte guard. Existing backups/data remain. A fresh snapshot is not verified; review the strategy before a new publication run.|Joshua Myers/operations|
|Full client lease|8573/9000s used,427 remain,15 starts consumed and none approved. Freeze exact five module hashes and full client/cleanup windows before requesting another bounded grant.|Maintainer prepares; Joshua Myers approves|
|Client subject|Previous Firefox full GCP PASS belongs to4e099c1. New46add40 needs exact-candidate qualification; no current-head GCP pass is claimed.|Maintainer/reviewer|
|Owner acceptance|Complete remaining browser/OS/version cells and review load/recovery applicability, operating guide and normal merge review before an explicit named acceptance request.|Joshua Myers/release owners|

The VM is stopped with original1800s STOP/no automatic restart restored. Task
resources are cleared. No GCP start, publication, browser run, snapshot-limit
change, merge, rollout or owner acceptance is granted by this handoff. Windows
remains held and Safari remote automation remains Disabled.
