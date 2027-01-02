# Approved source editing: TEAM-003

The second slice adds revision-checked edits to existing approved notebook/text
files in an owned **stopped** managed workspace. The selected client remains local
Codex CLI 0.180.0. Editing policies explicitly select adapter contract **1.1.0**;
inspection contract 1.0.0 remains compatible. All policies remain synthetic-only
with `model_access: disabled`. This does not add kernel execution, durable runs or
Git/GitHub effects.

An agent retains an exact proposal. The current human reviews its source and
approves its SHA-256. Applying rechecks current native project/identity/evidence
permissions, the exact workspace/session/checkpoint binding and observed file
version, then conditionally replaces that file and retains a complete new checkpoint.
The operation receipt and checkpoint commit together. No receipt claims success
without its retained matching source checkpoint.

## Provisioning and migration

Use the existing [inspection setup](agent-connection.md), matching trusted Linux
Hub/controller artifacts, stopped-workspace lifecycle and private quota-backed
ext4 homes. Owner commands require the existing private owner connection settings;
never give schema-owner/controller credentials to a harness.

For a fresh installation, `python -m jobs.common.agents.admin install` installs
both inspection and editing authority. An existing inspection installation uses:

```sh
python -m jobs.common.agents.admin editing
python -m jobs.common.agents.admin controller REGISTERED_CONTROLLER_LOGIN
```

Run the editing migration once while the controller is drained; it is an atomic
owner migration. It adds the forced-RLS `agent_action` table and scoped functions,
extends retained-publication kinds and upgrades the grant binding limit to 64 KB
for complete runtime inventories. Existing inspection policy shapes and hashes
remain unchanged. The adapter flag still defaults off.

Newer runtime artifacts also include the separately opt-in
[designated-kernel capability](agent-kernel.md). Existing editing policies and
upgrade flows remain supported without enabling that capability.

A native workspace-session admission trigger prevents starting/resuming a workspace
with a running or uncertain source action, including through an older client or
with adapter routes disabled. Registered controllers receive only the scoped
quiescence check, not agent table access. Future controller provisioning retains
that check when installed. Deploy matching workspace/controller code before
approving editing policies; do not remove this trigger or drop journal tables to
work around an unresolved action.

Create a new immutable owner-approved policy ID using the inspection policy shape
and exact currently retained synthetic checkpoint, plus:

```json
{
  "adapter_version": "1.1.0",
  "capabilities": ["inspect.context", "inspect.source", "inspect.evidence", "source.write"],
  "retention_policy": "approved_active_policy",
  "max_retained_bytes": 16000000
}
```

These are additional fields, not a complete policy. The retention policy must be
active and match the project/environment. Review the complete source and evidence
as synthetic before provisioning. A grant has at most 16 retained proposals; the
project's retained proposal bytes also have an explicit policy bound. Only exact
existing approved source paths can be edited. Stop the workspace and capture its
latest checkpoint before preparing the policy/grant; changing either invalidates
a prior binding.

## Propose and approve an exact edit

Connect using the existing human issuance flow with the new editing policy. Keep
connection, intent and proposed content files in an owned private directory; files
must be private regular files. Prepare the exact proposed file contents locally.
Notebook proposals are source-only: no outputs, execution counts or trust flags.

```sh
ctl projects agents prepare-edit CONNECTION study.py /private/proposed.py /private/edit-intent.json
ctl projects agents propose-edit CONNECTION /private/edit-intent.json
```

`prepare-edit` reads the currently approved exact source digest and writes a stable
private intent before submitting anything. `propose-edit` retains that same
intent. Preserve it for retries; reuse the operation ID. A changed proposal under
the same ID conflicts. Proposal submission never edits a file.

The human uses their own current Jarvis login/context:

```sh
ctl projects agents review-edit PROJECT ACTION_ID
ctl projects agents approve-edit PROJECT ACTION_ID --request-sha256 REVIEWED_PROPOSAL_SHA256
```

Review the full returned source proposal and its observed version before approving.
Approval is bound to that exact retained digest. Current human server scope and
XSRF protection apply; native permissions are checked again. The agent's bearer
credential has no approval or recovery authority. To reject an unapplied proposal:

```sh
ctl projects agents reject-edit PROJECT ACTION_ID --request-sha256 REVIEWED_PROPOSAL_SHA256
```

The approved agent may then request application:

```sh
ctl projects agents perform-edit CONNECTION ACTION_ID
ctl projects agents review-edit PROJECT ACTION_ID
```

The existing configured Codex stdio entry discovers three additional tools only
when the connection policy grants `source.write`: `jarvis_propose_edit`,
`jarvis_perform_edit` and `jarvis_edit_receipt`. There is no agent approval or
reconciliation tool. Proposals include an explicit stable ID and binding version;
never invent a new ID merely because a response was lost. MCP scopes constrain
this endpoint; separately restrict any other shell/filesystem/network tools in
the harness and keep human credentials inaccessible to it.

Saving checks the actual file's observed digest/identity through directory
file descriptors, rejects symlinks/hard links/foreign ownership and writes a
private temporary file before replacement. Native admission and home locks
serialize it against other managed source operations. This slice does not edit a
live kernel or browser buffer. Notebook and text source is never executed here.

A successful save creates a new checkpoint and invalidates the old source grant.
The human can always retrieve the receipt using current permissions; an old agent
binding cannot acquire fresh source access. Issue a new approved policy/grant to
continue on the new checkpoint. Downloaded content cannot be recalled by revocation.

## Conflicts and uncertain outcomes

A changed revision or known failure before any source effect records a failed
operation without overwriting the independent change. Concurrent apply attempts
claim one operation once. A running/uncertain operation is inspected, never
replayed by retries; another source operation cannot bypass it with a new ID.

If an effect may have happened, its retained intent and original source reference
remain held against purge and workspace restart stays blocked. A response lost
after a successful checkpoint commit leaves the committed receipt available to
the current human. An expired/revoked grant does not erase the operation or cause
an automatic retry.

For a still-running/uncertain operation, the current human first observes the
actual stopped home under the same native admission and filesystem locks:

```sh
ctl projects agents review-edit PROJECT ACTION_ID
ctl projects agents observe-edit PROJECT ACTION_ID
ctl projects agents reconcile-edit PROJECT ACTION_ID \
  --request-sha256 ORIGINAL_PROPOSAL_SHA256 \
  --observed-sha256 INSPECTED_ACTUAL_FILE_SHA256
```

Reconciliation rechecks both digests, retains the actual complete source checkpoint
and never repeats or reverses the proposed file write. Matching proposed bytes
confirm the source goal; original/other bytes record a failed action with the
observed checkpoint. If the observed source is unfamiliar, inspect it privately
as an authorized owner before acknowledging its digest. This recovery endpoint
returns hashes/status, not new source bytes through the old agent grant. It can
resolve an expired intent while the pending hold preserves its payload. It cannot
clear a still-active writer: native transaction/home locks fence that worker, and
an already-completed action cannot be reconciled as pending.

Unavailable homes, missing/linked files, changed ownership/policies or unresolved
locks remain blocked for explicit operator repair. Do not manually reset status,
replay the edit, restore over a nonempty home or restart around the native fence.

## Retention, recovery and remaining qualification

Proposals use retained publication payloads and reference the original checkpoint;
success/reconciliation also references the resulting checkpoint. Pending holds
remain until rejection or a confirmed terminal outcome. Events contain bounded
IDs/digests/statuses, never source bodies or credentials. Retain the journal and
its native authorities according to the approved environment policy.

Publication/study-only backup now rejects a project with agent actions rather
than silently omitting the journal. Full recovery needs native project/user/
workspace authorities, all five agent tables, publication closure, matching
artifacts and managed filesystem data. Restore in isolation with routes disabled,
rotate/disable restored agent control before exposure, reconcile current authority
and actual files, and issue new grants. Never replay external or source actions
from restored receipts. The local component restore test preserves exact pending
intent/checkpoint metadata and proves old grants remain fenced; it does not
qualify a full deployed filesystem/identity/proxy restore.

The source implementation remains separate from named security/data/operations
acceptance. Staging URL, test-access mechanism and resource limits will be supplied
later. Deployed login/proxy, supported clients, revocation and full-environment
backup/restore remain pending. Continue next with separately approved kernel
execution, durable-run submission and the scoped repository/draft-PR broker.
