# Research Git/GitHub broker delivery plan

Status: selected design; implementation not started. Updated 2026-12-20.
Owner decision: [ADR 0003](adr/0003-external-research-github-broker.md).
Planning owners: Jarvis platform maintainer and research owner; name implementation
and review assignees before each milestone. This extends P5.8 and JPR-031–034.
The [Git/GitHub options survey](git-github-survey-2026-12-20.md) records the
alternatives considered; ADR 0003 supersedes its initial placement recommendation.

## Outcome and boundary

A researcher inspects and commits local notebook source, then authorizes a bounded
request to publish the reviewed source to a selected private research repository
as a draft PR. GitHub credentials remain exclusively in an external broker.
Jupyter, marimo, their kernels, candidate workers and Mos receive no GitHub token,
signing key, forwarded agent, credential helper or generic GitHub proxy.

Keep existing Git for local status, diffs, branches and commits. Add repository,
PR and CI metadata reads and a specific approved-snapshot publication API.
Do not promise direct `git push/pull` from notebooks in the first slice. A future
checkout refresh/fetch needs its own conflict-aware source synchronization design;
opening a PR does not automatically switch or update the live research checkout.

Flow: reviewed source snapshot → human host client freezes action and content →
independent human authentication/authorization → external broker validates scope →
short-lived research App token → broker-owned branch/commit/draft PR → bounded
result returned to client. Mos's existing source integration decision still applies
before this separate GitHub publication operation.

## Credential and deployment placement

- Dedicated research GitHub App; selected private research repositories only.
  Read operations request only necessary read permissions. Publication requires
  contents and pull-request write; no workflows, administration, merge/bypass or
  deployment permission. GitHub repository permissions are not path restrictions;
  enforce path/branch restrictions in broker code as well.
- App signing key in the cloud secret store with a dedicated broker workload
  identity. Only that identity may retrieve it. Tokens remain in broker memory;
  no `.env`, rendered policy, notebook volume, image layer or public evidence.
- GCP-first broker on a separate service/host identity outside the notebook VM,
  with authenticated private ingress. Select and qualify its concrete service,
  identity provider and deployment packaging in JPR-035. A host development process
  must use a distinct OS principal and document its weaker host-admin boundary.
- No shared Docker socket, notebook filesystem mounts or source execution in the
  broker. Transfer only the bounded selected source needed for the operation.
  The broker is not a new compute role in Jarvis's shared notebook runtime image.
- Keep existing CI reader and production release App contracts unchanged. This
  intentionally adds an interactive research broker identity; it does not put
  GitHub credentials into scheduler, feed, batch or notebook workloads.

## Authentication and operation contract

The first client runs in the human host session, outside notebook processes.
Broker requests authenticate that human using an independently verified identity;
repository names, claimed usernames, notebook tokens and cloud notebook identity
do not establish human authorization. Bind a short-lived operation approval to
the authenticated principal, exact repository/base, paths/content hashes, branch
intent and operation ID. Keep authentication material inaccessible to notebook UID
50000. Show the actual change and target before authorizing publication.

A browser UI may submit an inert proposal, but only a separately authenticated
host/approval relay can turn it into a permitted operation. Define CSRF, origin,
session isolation, expiry and revocation checks before enabling that adapter.
Never issue a reusable broker-write bearer token into a kernel, tool environment
or shared notebook service session. First-slice host approval avoids depending on
Jupyter's current token-disabled tunnel boundary as a user identity provider.

Use typed, versioned requests for:

| Operation | Scope |
|---|---|
| Repository/PR/check status | Selected repo and bounded response fields; no unrestricted search or source export |
| Publish reviewed snapshot | Explicit base commit, bounded file manifest/content, exact paths, approved change identity and broker-owned branch namespace |
| Inspect publication | Owner-scoped operation ID and resulting branch/commit/PR identity, including uncertain outcomes |

Reject arbitrary shell/Git commands, user-selected URLs/hosts, raw API passthrough,
force pushes, branch deletion, main/protected-branch writes, workflow files and
administrative actions. Pin the GitHub API destination and account/repository IDs.
Use fixed GitHub API operations; never execute submitted source, hooks or build
scripts. Choose file-count/byte limits, deadlines, rate limits, queue depth and
concurrency in JPR-035; excessive input fails before credential use.

The broker creates a branch from the expected base and commits exactly the approved
file manifest, preserving required attribution. A new remote commit may have a
different SHA from the user's local commit; return both the source content identity
and actual remote SHA rather than claiming Git-history identity. Enforce compare-
and-set on broker-owned branch updates and a clear base-change refusal policy.
Bind PR metadata as well as file content so approval cannot be reused for a
different repository, change or PR. Deny publication without the approval record.

Write operations have stable IDs and a durable state journal. Duplicate requests
return the known result. Cancellation after dispatch or a lost GitHub response
becomes uncertain; inspect the exact branch/commit/PR before reconciliation. Never
blindly repeat a remote create or clear uncertainty by deleting the journal.
Read-only status remains available during recovery. Credential expiry or broker
outage leaves local source/commits intact and does not trigger a direct-token fallback.

## Threat model and acceptance

Assets: App key/tokens, private research source, human operation authorization,
remote branches/PRs and operation history. Actors: researcher, notebook code,
Mos controller, broker identity, GitHub and privileged service operators.
Trust boundaries: notebook/host client, human identity/broker, secret store/broker,
and broker/GitHub. A compromised broker remains capable within App permissions;
the platform owner must review that residual risk at implementation acceptance.

| Failure/abuse case | Required evidence |
|---|---|
| Notebook code calls broker directly or claims another user | Notebook VM/service identity and forged/expired human identity denied; notebook token alone grants no operation |
| Stolen/reused approval expands the action | Wrong owner/repo/base/path/content/branch/PR metadata or expired approval refused before a write |
| Repository URL, path or source injection | Fixed host and repo-ID checks; traversal, symlinks, executable hooks, workflow files and oversized input refused; no submitted code runs |
| Credential leaks via output, crash or restart | Synthetic credential canaries absent from responses, logs, source volumes and retained evidence; key/token never returned to clients |
| Duplicate create, cancellation or lost acknowledgement | One operation journal, remote identity readback, no duplicate PR or blind write replay after restart |
| Concurrent edit or remote branch update | Frozen source identity and expected base/branch enforced; live notebook files never overwritten by PR publication |
| Token revocation, unavailable secrets/GitHub, overload | Bounded failure/backpressure; no credential fallback or quota-reset behavior; local work preserved |
| Research access reaches production | Existing reader/release scopes unchanged; research App cannot access `jarvis-live` or deployment APIs |

## Ordered implementation backlog

All milestones are not started; selection of the architecture is not runtime acceptance.

| ID / dependency | Deliverable | Exit evidence | Owner |
|---|---|---|---|
| JPR-035 / none | Freeze broker hosting, human identity/approval mechanism, App scope, secret custody, API schema and resource limits. | ADR/threat model reviewed; exact repository policy; notebook access denial and authentication fixtures; separate research App design. | Platform/security maintainer + research owner |
| JPR-036 / 035 | Implement external broker, typed read operations, protected secret access and host client using fake GitHub/secret services first. | Owner/repo isolation, expiry/revocation, redaction, bounded requests, no notebook socket/credential exposure and no source execution. | Broker maintainer |
| JPR-037 / 036; coordinate JPR-031,032 | Implement approved snapshot → branch/commit/draft PR with durable operation identity. | Synthetic fixture PR with exact content, stale-input refusal, protected-path denial, duplicate/concurrent requests, cancellation and uncertain remote-write recovery. | Broker + research-workspace maintainers |
| JPR-038 / 037; coordinate JPR-033 and Mos MJI-004,005 | Add thin Jarvis host-client commands and optional Mos adapter; qualify notebook-aware checks. | Local diff/commit → reviewed publication → draft PR/check status works without GitHub credentials in notebooks/Mos; human approval binds exact operation. Browser relay remains disabled until independently qualified. | CLI + Mos maintainers |
| JPR-039 / 038 | Qualify protected deployment, real scoped App operation, monitoring, key rotation, journal recovery and revocation drills. | One approved private fixture PR; no production authority; restart/reconciliation, failed auth, outage and revocation pass; operator can disable ingress/revoke App without source loss. | Release maintainer + operator |

JPR-031–034 can still deliver local notebook editing without GitHub publication.
Their acceptance must not be reported as broker acceptance. JPR-038 adds GitHub
publication to that shared fixture; browser Git and generic transport remain
separate capability decisions.

Rollback: disable broker ingress/client adapter, revoke the research installation
or tokens, and preserve the operation journal for reconciliation. Local Git and
durable research files remain usable. Do not delete remote branches/PRs or restore
an old journal automatically; inspect outstanding operations first. Key rotation
and service-version rollback must preserve authorization and operation identities.

This planning change installs no service, requests no secret, creates no App/PR
and performs no live operation. Documentation links/diff consistency are its
verification scope. Existing survey options are superseded for the selected
research integration by ADR 0003; alternative placements are not silent fallbacks.
