# TEAM-003: scoped repository and draft-PR broker

Implementation brief, 2027-01-02. Owner: Codex for Josh; platform/security/data
and operations retain independent source/deployed acceptance. Reference: Codex
CLI 0.180.0, adapter 1.4.0 and GitHub App installation REST API 2026-03-10.
Development uses synthetic fixtures; real research/model access remains disabled.
No real App key, broker repository write or live operating qualification is used.

Status: implemented and locally verified; current hosted CI/review and deployed
acceptance remain. The resulting source contains the scoped capability sequence,
not a claim of full TEAM-003 operating qualification.

Invariant: an owner policy pins one native project repository, GitHub identity,
base branch/commit, existing/new file blob pins and exact retained source mapping.
Human approval covers the full proposed contents and current source digests.
Recheck current native grant/project/disclosure, exact checkpoint source and
GitHub collaborator rights before effects. Only private explicit App credentials
can mint a one-repository token with contents/pull-request permissions. No ambient
Git credential, hooks, checkout execution, arbitrary URL or caller-chosen branch.

Create immutable Git objects over the approved base, one fixed operation branch
and one draft PR. Never update an existing branch, force-push, merge, deploy or
expand token permissions. Check base identity before publication and verify exact
one-commit/file diff and PR identity. Retain operation/branch/commit/PR references.
An uncertain partial effect never retries or compensates. Human-only readback can
confirm one exact existing draft; absence or mismatch remains unresolved. Token
revocation is attempted once after use; its native expiry bounds an unresolved
revocation without handing credentials to an agent.

Rubric: native exact human approval and claim-once; wrong/revoked source, paths,
repository, profile, base, collaborator and installation permissions; scoped token
request and returned repository set; no retries/redirects/proxy fallback; bounded
HTTP and metadata-only errors; immutable tree/commit/new-ref/draft protocol;
lost replies at partial stages, changed diff and human-only readback; retention
holds, CLI/MCP/API/package and previous-policy compatibility. Reuse two synthetic
databases and existing bounded fixtures, no new cloud resources. Reassess after
three evidence-changing passes; stop on broad credential/branch authority,
unbounded provider work, guessed outcomes or unsafe cleanup.

Protocol references consulted: [installation tokens](https://docs.github.com/en/rest/apps/apps#create-an-installation-access-token-for-an-app),
[Git trees](https://docs.github.com/en/rest/git/trees),
[Git commits](https://docs.github.com/en/rest/git/commits),
[new references](https://docs.github.com/en/rest/git/refs#create-a-reference),
and [draft pull requests](https://docs.github.com/en/rest/pulls/pulls#create-a-pull-request).

## Local evidence and reassessment

- The complete PostgreSQL 17 native/project/client suite passed **146 tests**,
  with 18 explicit Linux/Docker cases skipped. PostgreSQL16 passed the preceding
  143-test complete candidate; the final focused security/compatibility additions
  passed in a **62-test** PostgreSQL16 repository/HTTP/CLI/MCP/package regression
  subset. Earlier slice counts overlap and are not additive.
- Nineteen repository/transport/HTTP cases cover exact source and notebook-output
  stripping, human approval and native claim-once behavior, current native and
  GitHub revocation between mutations, wrong source/profile/base/collaborator,
  expanded token repositories/permissions, token revocation, fixed private
  credentials/transport, old-policy wire shape and lost tree/commit/branch/draft
  replies. Missing or altered drafts stay unresolved; exact human readback can
  confirm an existing draft without repository changes, even after agent revocation.
- Actual Hub HTTP and CLI/stdio MCP prepare private stable intents, separate
  human review/approval and invoke only capability-filtered agent tools. The
  built wheel contains the owner migration and broker; API **1.11.0**, adapter
  **1.4.0**, Ruff and mypy over **203 source files** passed.
- GitHub transport is synthetic but exercises fixed REST paths/JSON, real JWT
  signing/verification with an ephemeral fixture key, one-repository token scope,
  immutable tree/commit/new-ref/draft behavior, exact regular-file diff checks,
  bounds and no redirect/proxy/credential fallback. It is not live App/SSO,
  branch-protection, repository-CI or provider failure-mode qualification.

Reassessment retained native grants, retained checkpoint views and the action
journal. A small shared source-view function keeps notebook disclosure consistent
between inspection and export. The broker uses fixed HTTP operations rather than
local Git execution. No extra containers, real research, paid model, cloud job or
live repository resource was added for these cases. The existing task-owned
driver/databases require cleanup at task completion.

The source also incorporates the [proxy authority follow-up](team003-proxy-authority-verification.md)
needed for shared dashboard delivery gates. Every current required main check and
the added agent/Linux checks must pass before merging the combined stack. Matching
Hub/runtime/client artifacts, existing staging login/proxy, supported clients,
revocation and full environment backup/restore remain required when staging access
is supplied; named owners retain operating acceptance.
