# TEAM-003: revision-checked source editing

Status: second slice implemented and locally verified, 2027-01-02.
Current-head CI, source review and deployed operating acceptance remain pending.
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


## Local qualification results

The saved unqualified prototype was narrowed to `source.write`; kernel/run/repo
capabilities are not accepted in this slice. Native proposal creation, exact human
approval, action claims and receipts were repaired and verified before exposing
HTTP/CLI/MCP. New work stays separate from inspection PR #205.

- PostgreSQL 16 final agent/project suite: **107 passed, eight explicit Linux
  fixture cases skipped**, using the final reviewed parent and built wheel.
- PostgreSQL 17 final merged suite: **140 passed, eight explicit Linux-fixture
  cases skipped**, including all agent/project contracts and adjoining native
  record/workspace regression tests. The standalone agent/project subset passed
  earlier as well; overlapping counts are not additive.
- Concrete Linux/ext4 fixture: **14 passed**, including actual notebook/text
  replacement, exact retained checkpoints and committed receipts, conditional-file
  conflict/link/ownership checks, interruption after rename, expired held intent,
  lost success reply, active-writer recovery fencing, native restart-trigger denial
  and the built CLI outside the checkout using real HTTP/native SQL/filesystem.
  Only synthetic HTTP identity injection is used; this is not PAM/OIDC/proxy
  operating acceptance.
- Real stdio/CLI tests exercise a private stable edit intent, exact proposal replay,
  capability-filtered tools, agent approval denial, current human review/approval,
  one effect and the human's retained post-save receipt. Token/source-body privacy,
  XSRF, wrong scopes/principals, unsupported modes and unsafe file paths remain
  covered. Existing inspection policy wire shapes/hashes stay compatible.
- Native negatives cover grant/policy/expiry/source changes after approval, current
  data-disclosure revocation before applying and during human materialization,
  changed retry IDs/bodies, concurrent claims and no privileged helper/table access.
- Pending publication holds cover original source references; terminal confirmation
  releases only the action's pending hold. Publication/study-only backup refuses
  incomplete agent authority. Isolated component metadata restore preserves exact
  pending intent and referenced checkpoints, rotates/disables restored control,
  denies old grants even after re-enable and keeps workspace admission fenced.
  It does not restore or qualify a deployed filesystem/identity environment.
- Ruff and mypy passed **187 source files**; generated API contract and offline
  built-wheel checks passed. API 1.8.0 publishes exact human and agent operations;
  editing selects adapter 1.1.0, with unchanged Codex CLI 0.180.0 reference.

The declared three-pass reassessment retained native authority/retention as the
service boundary and added only evidence needed for actual filesystem effects,
unknown-outcome recovery, protocol/package compatibility and parent delivery
regressions. No real research/model call, paid cloud deployment or external broker
write was used. At most two task-labelled databases and one bounded Linux fixture
were active. Their cleanup remains mandatory before closing this work.

## Remaining delivery

Hosted CI follow-up: the dashboard quota test double now models the optional
agent admission-function lookup. A requested checkpoint joins an already active
periodic checkpoint using the existing five-second registry lock timeout and
the original operation deadline, then rechecks current session state. Native
tests verify joining, stopping during the wait, bounded contention and no file
effect when denied. The repaired dashboard/workspace subset passed 66 tests on
PostgreSQL 16 and 17. Hosted Linux qualification must rerun on this final head.

Source/security/data/operations owners retain approval roles. Stage the matching
schema/controller/client artifacts, keep current permissions and synthetic-only
policies explicit, and qualify deployed identity/proxy/client behavior and full
backup/restore when access is supplied. Current required CI applies to #203/#205;
no failing gate or repository policy is bypassed. The next capability is separately
approved kernel execution, followed by durable-run submission and repository/PR
proposals with concrete bounded backends and non-replaying receipts.
