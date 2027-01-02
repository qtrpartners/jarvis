# TEAM-003: agent connection and repository integration

Status: inspection slice implemented and locally verified 2027-01-02; review/CI
and deployed qualification pending. TEAM-003 as a whole remains in progress.
Based on TEAM-002 / PR #203, including the current-main integration.
Implementation owner: Codex for Josh; platform maintenance and operating approval
remain with the Jarvis project owner. Source/security and deployed acceptance are
separate from this local implementation.

## Selected client and outcome

Reference harness: locally installed Codex CLI 0.180.0, verified by its version and
MCP help commands. The Jarvis adapter is version 1.0.0, a local stdio MCP process
using an approved remote managed Hub/workspace. No Mos or other repository changes
are required. Codex setup follows the official MCP guide; configuration contains
private credential file paths, never credential values. No existing user Codex
configuration is modified during tests. Real model-data disclosure remains disabled
until an owner-approved endpoint/policy exists; local qualification uses synthetic
content and deterministic protocol clients without paid model calls.

The initial connection lets a human explicitly delegate bounded inspection of one
current authorized workspace/source revision and exact native run/report context.
Permission revocation and source/session/policy changes invalidate access. Editing,
interactive execution, durable-run submission and repository/PR proposals remain
subsequent milestones. The inspection policy, HTTP and MCP interfaces reject
those capabilities. An unqualified action-proposal prototype is preserved only on
local WIP branch `wip/team003-action-proposals-20270102` (`c375ceb`); it is excluded
from this source delivery and built package. Its failing native action tests must
be resolved before any later action capability is proposed for delivery.

## Invariants and blocking rubric

- Bind an expiring grant to current human identity, Hub/project/environment,
  workspace/session, source revision, image/profile/policy and named client version.
  Recheck native authorities for every operation. Do not accept actor/URL overrides,
  inherited broad Hub credentials or stale grants. Deny unknown capabilities.
- Agent tokens are opaque secrets delivered through private files, stored as hashes
  and never logged. No cloud, model-provider, GitHub or unrelated workspace token
  reaches the agent. Product data never becomes operational or sampling metadata.
- Treat source/notebook/report/evidence text as untrusted content. Strip outputs
  where appropriate, preserve exact digests and current disclosure rights, bound
  sizes/deadlines/admission and prevent arbitrary filesystem or URL access.
- Save using observed exact versions and recover from conflicts; execution and
  durable runs retain native identity/resource/production restrictions. Repository
  proposals are limited to approved repository/base/path/branch scopes; no approvals,
  merges, release or production promotion capability belongs to an agent grant.
- Prove two-principal isolation, wrong/revoked/expired/stale tokens, current project/
  source/session/disclosure denial, idempotency/conflicts, credential/log privacy,
  protocol/package contracts and cleanup with synthetic native fixtures.
- Review/merge TEAM-001/002 only after current-main conflicts and relevant CI gates
  clear. Keep existing owner operating acceptance distinct. Staging deployment and
  full login/proxy/client/restore checks require the selected URL/access/limits.

## Budget and stopping rules

Reassess after three evidence-changing passes or one engineering day. Local fixtures
only: at most two labelled PostgreSQL containers and one bounded Linux runtime
qualification fixture at a time; no paid cloud or model calls, real research data,
production writes or unrelated repository changes. Stop on unauthorized disclosure,
lost versions, privilege expansion or unresolved cleanup. Do not weaken a gate to
pass. Rollback disables the opt-in adapter and revokes its grants while retaining
immutable references and audit/recovery metadata.

## Verification results and dispositions

Only labelled task-owned PostgreSQL 16/17 fixtures, a loopback synthetic Hub identity/
XSRF fixture and deterministic stdio clients were used. No real research, paid model,
cloud resource, production grant or external repository action was exercised.

- Final PostgreSQL 16: **84 passed**, including the entire inspection suite,
  generated API/Hub contract and project-client tests.
- Final PostgreSQL 17: **84 passed**, same final source and built adapter.
- Earlier PostgreSQL 16 adjoining record/workspace run: **115 passed**, including
  the then-current agent/project suite; the later two model/file-boundary tests
  increased the focused final suite. Counts from overlapping runs are not additive.
- Native negatives cover Bob/Alice isolation; project/user/research-identity/policy/
  epoch/session/source/expiry/revoke changes; disable/re-enable invalidation;
  exact source and view digests; notebook output/metadata removal; approved exact
  report/run context; current data-disclosure revocation; and revocation between
  discovery and final return.
- Concurrent native tests prove the call limit and four-active-grant admission
  limit atomically. SQL negatives deny individual scoped-function access and
  controller table reads/writes. Immutable policy-body hash mismatch and changed
  issuance retries fail closed.
- Real HTTP tests separate human server/read scopes and signed XSRF from opaque
  agent bearer authority, reject cookie/human-token fallback and actor/URL/path
  overrides, and verify private error/access logging without request bodies/tokens.
- CLI/stdio journeys exercise native issuance, private file persistence, exact
  notebook source, native revoke and continued denial in the already-running
  adapter. The built wheel is replayed from an empty directory with isolated
  Python import paths. Symlinks, hard links, public file/parent modes and changes
  to active credential files are rejected; POSIX creation and reads use directory
  descriptors and no-follow flags. Human revoke remains available after policy
  disable without requiring a still-valid source binding.
- The actual installed Codex CLI 0.180.0 parses a command-local fixture MCP entry.
  No global configuration is modified or unrelated MCP entry enumerated. This
  configuration check plus deterministic stdio replay is not a live-model or
  deployed-client acceptance receipt.
- Ruff passed; mypy passed **183 source files**; generated API/Hub schemas matched;
  the offline wheel build passed. Schema assembly rejects conflicting shared
  model names, preserving the existing research-record policy contract.

After merging the final TEAM-001/002 parent (`c532993`), the affected generated
contract, exact-route, diagnostic-safety and timing subset passed **60 checks**;
Ruff and mypy (183 files) passed again. Both labelled task-owned PostgreSQL
containers were removed and the task-label container query returned no entries.

## Existing stack and remaining gates

Current main's bounded registry/deadline settings were merged through TEAM-001/002
without removing the opt-in project/record flags. Native project/registry/host
regressions passed. Dashboard candidate probing, browser destination readiness and
widget timing collection now recognize exact session routes. The managed-dashboard
workflow passed on PR #198 at `0cd5c76`; the separate diagnostic expectation fix
passed its 14 local tests. A previous native 357-check dashboard/project run passed
with four explicit runtime-only skips. Failure-only native diagnostics retain
bounded phase/class counts, not exception text or query/results.

All delivery gates must apply to the current PR heads. At preparation, hosted
checks were still running. PR #203 is the normal protected merge point for all
eight included TEAM-001/002 source heads, whose commits were verified as ancestors;
dependency PRs now target main. A macOS Intel synthetic deadline fault failed before
its marker was entered and was rerun once with unchanged deadline/assertions.
Do not claim a passing source head or merge from an earlier receipt. No branch
protection or test bound was weakened. Source/security and operating acceptance
remain with their named owners, separate from the user's source-merge instruction.

Staging URL, test-access mechanism and resource limits will be supplied later.
Keep the opt-in feature disabled there until matching artifacts and owner policies
are installed. Qualify real login/proxy, the declared supported client, revocation
between every step, cleanup/capacity and isolated **full-environment** backup/restore.
A study/publication-only backup does not include the four agent authority tables.
Restored grants must be fenced by epoch rotation before any route is re-enabled;
see the [operating guide](agent-connection.md).

The next coding slice is revision-checked notebook/file editing with exact retained
human approval and reconciliation of uncertain effects. Kernel execution, bounded
durable-run submission and the scoped repository/draft-PR broker follow, each with
native permissions, retention, operation identity and concrete backend qualification.


## Current-parent integration follow-up (2027-01-02)

The inspection branch now includes TEAM-001/002 parent `f54b0b0`, which bounds
fresh dashboard authority retries on HTTP 503 and gives query-audit events stable
identities. Its native runtime/operations/timing subset passed 31 checks. Inspection
capabilities remain the original three; later editing code is in a separate branch.
Current-head hosted checks must rerun. A prior Chromium prototype timed out before
its slider appeared; other prototype browsers passed, and no timeout was changed.
No review or operating acceptance is inferred from these component results.

The review also measured 10,427 serialized bytes in the cached runtime profile
inventory (376 entries), already larger than the original 8 KB grant binding
limit. A freshly provisioned synthetic full-inventory test reproduced issuance
failure without changing an immutable user binding. The native binding ceiling is
now 64 KB; the same bounded test passes. Private credential files and HTTP replies
keep their independent existing limits. Existing installations receive the same
constraint upgrade with the separately delivered editing migration; no real
research or model endpoint was accessed by this metadata-size check.

A case-variant notebook filename could previously take the generic text path,
bypassing source-only output/metadata removal. A synthetic `study.IPYNB` regression
reproduced that boundary failure. Notebook recognition now follows the same
case-insensitive extension contract as approved source paths; both that negative
case and the full-profile regression pass. This review correction changes no
capability or disclosure policy and accesses no real research/model data.
