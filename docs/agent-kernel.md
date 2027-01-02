# Approved synthetic kernel execution

TEAM-003's third slice retains Codex CLI 0.180.0 and adds adapter **1.2.0**.
Real research and model access remain disabled. Source editing retains its
stopped-workspace contract. Execution requires one owner-designated kernel UUID
in a dedicated synthetic workspace; it does not create a kernel or assume that
an arbitrary interactive session is safe to interrupt.

Deploy matching schema, controller, client and workspace image. The runtime
installs the fixed root-owned worker at
`/usr/local/libexec/jarvis-agent-kernel.py`; the controller invokes it with
isolated Python as the approved workspace UID. Keep controller source directories
private. An existing editing installation uses the owner-only migration once:

```sh
python -m jobs.common.agents.admin kernel
python -m jobs.common.agents.admin controller REGISTERED_CONTROLLER_LOGIN
```

Fresh installation includes the schema but grants no execution capability by
default. Existing inspection/editing policies and hashes stay compatible. Create
a new immutable policy selecting adapter 1.2.0, active project retention,
`kernel.execute`, the exact retained synthetic checkpoint and source paths, plus:

```json
{
  "kernel": {
    "id": "OWNER_DESIGNATED_KERNEL_UUID",
    "dedicated_workspace": true,
    "stop_on_unconfirmed_cancel": true
  }
}
```

These are additional policy fields. The owner must verify that stopping this
workspace cannot interrupt unrelated work. Start that dedicated workspace and
kernel through existing authenticated notebook controls before issuing its
current grant. No kernel token, connection file, Docker socket or controller
credentials go to the agent.

```sh
ctl projects agents prepare-kernel CONNECTION study.py /private/intent.json --seconds 10
ctl projects agents propose-kernel CONNECTION /private/intent.json
ctl projects agents review-action PROJECT ACTION_ID
ctl projects agents approve-action PROJECT ACTION_ID --request-sha256 REVIEWED_SHA256
ctl projects agents perform-kernel CONNECTION ACTION_ID
```

For notebooks, select one exact code cell with `--cell INDEX`. Approval covers
the complete source digest, cell, exact code, designated kernel and duration.
Durations are bounded to 1–15 seconds. Current native project, identity, evidence,
grant and source permissions are checked before execution and while waiting.
The worker also checks the actual source digest, UID-owned private connection
file and local kernel endpoint. Receipts retain execution identity, status and
output digest; they do not expose kernel output or exception text.

The operation is claimed once before execution. Inspect its receipt instead of
replaying an unknown request. Time/output limits trigger interruption; unconfirmed
cancellation or transport/authority loss stops only the exact dedicated owned
workspace. Cleanup failure leaves the action unresolved. Pending retention holds
remain until a confirmed terminal result or human resolution. After checking the
native stopped workspace and reviewing the exact retained proposal, the human can
close an uncertain action without claiming execution success or retrying it:

```sh
ctl projects agents resolve-kernel PROJECT ACTION_ID --request-sha256 REVIEWED_SHA256 --confirm-stopped-session
```

This does not roll back side effects of executed code. Inspect the stopped
workspace before deciding on a new action. Deployed identity/proxy/client and
full backup/restore qualification still await the supplied staging environment.
See the [verification record](team003-kernel-verification.md).
