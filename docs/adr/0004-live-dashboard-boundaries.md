# ADR 0004: Proposed live dashboard trust boundaries

Status: proposed; DASH-001 and owner acceptance remain open.
Date: 2026-12-27. Implementation preparer: Codex under the REX-008 instruction.
Research/security/data/operations reviewer: Joshua Myers, explicitly assigned
for synthetic staging in this task. Dashboard-specific design, numeric targets
and final acceptance remain separate decisions.
Authority: [dashboard plan](../marimo-dashboard-project-plan.md).

## Proposed initial service

Use the exact locked provider/core image and Marimo 0.26.1 `run` command for a
reviewed immutable application. The installed command defaults to **no token**;
explicitly enable authentication, quiet output, a private token through stdin,
no sandbox installs, a fixed base path and a bounded disconnect TTL. Omit
`--include-code`, remote notebook URLs, file watching and user-selected executables.
The [installed CLI contract](https://docs.marimo.io/cli/) and
[authentication guidance](https://docs.marimo.io/guides/deploying/authentication/)
are reference inputs; exact-image functional/negative tests decide support.
This proposal is not an implemented or qualified application launcher.

The stable app URL is a protected Hub management route. Native current user/group
membership and release/data grants select one separately isolated viewer backend.
Use a distinct app origin/cookie scope; preserve the individual Hub identity through
trusted server bindings, strip untrusted forwarded identity headers, and never
place a bearer grant in the URL. The public gateway checks every HTTP request and
WebSocket handshake, and closes active sessions on grant/membership/identity loss.
A URL, browser login claim or the author's private server scope cannot authorize
an app. No arbitrary proxy, terminal or editor/kernel-control route is available.

Allocate a separate UID, bounded home/scratch/container and Python execution state
for each active viewer/app release, through the existing trusted workspace
controller. Reuse admission, immutable image policy, quotas, watchdogs, original
lease deadlines and retained charges. Qualify actual direct-backend/metadata/peer
network denial. Do not represent Marimo's session ID or a hidden editor as process,
file, cache or data isolation. Trusted reviewed app code is part of the trust
boundary; this does not sandbox an approved malicious publisher or administrator.

Provision an app-specific read-only native data identity and narrow approved
views. It receives no author, controller or VM metadata credentials. A separate
source-owner audience/disclosure decision must cover the displayed data, with
current classification, licensing and export restrictions. Bind cache keys and
audit to release, viewer scope, data policy, parameters and immutable input
revisions. An app-view grant cannot manufacture data or group-management rights.
The initial engineering fixture uses synthetic publications only; real source
approvals cannot be supplied by this ADR or an agent-created test role.

Seal source/image/lock, provenance, input/data policy, audience envelope, resource
policy and retention in a native immutable release with an independent reviewer.
Use expected-version/idempotent activation, authenticated readiness before switch,
explicit old-session drain/reset, current-grant rollback and owner-controlled
unpublish. Protect release/source closure against expiry and verify independent
registry/host recovery at the same URL and exact retained release.

## Proposed acceptance budgets requiring owner ratification

The delivery plan proposes 10 viewers, one active query per viewer, 120-second
cold readiness, p95 warm widget response within 2 seconds, 30-second query timeout
and active-session revocation within 5 seconds. Retain these as proposed targets;
operations must choose the schedule, fixture/load duration, RPO/RTO, retention,
on-call ownership and cost ceiling before the pilot. Do not infer those choices
from editor component evidence. The current task's combined cloud cap is USD 25,
including failures and cleanup, with USD 5 reserved for cleanup.

## Required next evidence and release decision

1. Assign the named research/security/data/operations reviewers, ratify audience/
   identity/disclosure and numeric operating targets for the synthetic pilot.
2. Prove the proposed maintained run-mode API/flags, widgets, HTTP/WebSocket base
   paths and chosen per-viewer execution model in the exact frozen image.
3. Implement and qualify DASH-002–005 native releases, group authority/gateway,
   governed data reads and lifecycle/recovery under the approved decisions.
4. Complete DASH-006's actual five-working-day staging pilot, then independent
   GCP/AWS/Azure expanded acceptance as required by REX-008.

No provider rollout, real-market access, security-default weakening or milestone
waiver is approved by this proposed decision. Private editors, reports and the
frozen JPR-030 pilot retain their existing scope. The source-controlled plan and
accountable owner acceptance, rather than the implementer's tests, govern closure.
