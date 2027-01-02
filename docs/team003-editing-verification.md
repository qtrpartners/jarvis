# TEAM-003: revision-checked source editing

Status: implementation and synthetic qualification in progress, 2027-01-02.
Owner: Codex implements for Josh; Jarvis project/security/data/operations owners
retain source review and deployed operating acceptance. This builds on #205.

## Objective and invariants

An approved agent proposes an exact edit to an existing approved source path in its
owned **stopped** workspace. A current human reviews the retained exact proposal
and approves its digest. Applying checks current native permissions, grant, source
checkpoint and observed file digest again, conditionally replaces the file, retains
a complete resulting checkpoint and records a stable operation receipt.

- Inspection grants never imply mutation. Only explicitly owner-approved synthetic
  editing policies, exact paths/checkpoints and active retention are accepted.
- Human scope/XSRF and current project/source/disclosure authority are required for
  review/approval; the agent cannot approve or reconcile its own action.
- Serialize against workspace admission and other source actions. A stopped
  workspace cannot restart while an effect is running or unresolved, even if the
  adapter route is disabled. Reject symlinks, hard links, foreign ownership and
  changed observed source; never extract an archive over a live home.
- Commit intent before any filesystem effect. Claim once, preserve immutable
  proposal bytes/hash and native retention references. Retry only inspects the
  same operation; unknown outcomes require explicit human reconciliation.
- A receipt remains discoverable by its current authorized human after an edit
  invalidates the old grant. No stale agent binding grants fresh source access.
- Reconciliation inspects the actual file/checkpoint under the same admission and
  filesystem locks. It never replays the write. Recovery must fence a possibly
  running worker before clearing an uncertain operation or resuming a workspace.
- Content belongs only in retained product payloads. Audit/diagnostics use bounded
  IDs/digests/statuses, never source bodies, prompts, credentials or exception text.
- No real research/model calls, cloud resources, production effects or external
  repository writes. Kernel/run/repository capabilities follow only after their
  own source implementation and backend qualification.

## Verification rubric and budget

Before delivery prove native PostgreSQL 16/17 ownership/current permissions;
exact retained approval and expected revisions; concurrent claims and changed
retries; filesystem race/link negatives; confirmed source/checkpoint receipts;
failures before/after rename and after checkpoint commit; no automatic replay;
current-human reconciliation and workspace restart fencing; HTTP/XSRF/agent
separation; CLI/MCP and built-wheel behavior; retention/hold/restore boundaries.
Use deterministic synthetic data. Test the concrete Linux controller with one
bounded task-labelled fixture, plus at most two task-labelled PostgreSQL fixtures.
No paid cloud/model calls. Reassess after three evidence-changing passes or one
engineering day; stop on permission expansion, lost source, unbounded resource
use or unresolved cleanup. Do not weaken existing CI/branch protection gates.

## Delivery dependencies

Review/fix and merge #203 and #205 when their current required checks clear.
Repository auto-merge is disabled; never bypass protections. Staging access will
be supplied later; real login/proxy/client and full-environment restore remain
separate pending deployed gates.
