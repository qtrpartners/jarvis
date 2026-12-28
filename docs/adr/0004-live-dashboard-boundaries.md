# ADR 0004: Synthetic live dashboard trust boundaries

Owner amendment — December 28, 2026: [both mandatory five-day pilots withdrawn](../pilot-requirement-removal-2026-12-28.md).
JPR-030 and DASH-006 require technical qualification and explicit owner acceptance,
with no mandatory duration or dated observation calendar. Earlier pilot scheduling
references below are historical; cleanup, retention and technical targets remain.

Status: synthetic design/targets and the exact isolated GCP deployment/hostname/TLS
reference are approved. Fixed-host engineering qualification passes. Both mandatory
five-day pilot requirements and calendars were withdrawn by Joshua Myers on
December 28; remaining technical gates and final owner acceptance remain open.
See the [measured GCP record](../dashboard-gcp-qualification-2026-12-28.md).
Date: 2026-12-27. Implementation preparer: Codex under the REX-008 instruction.
Research/security/data/operations reviewer: Joshua Myers, explicitly assigned
for synthetic staging in this task. Synthetic dashboard design and numeric targets are approved; implementation
qualification and final acceptance remain separate decisions.
Authority: [dashboard plan](../marimo-dashboard-project-plan.md).

## Approved synthetic service design

Use the exact locked provider/core image and Marimo 0.26.1 `run` command for a
reviewed immutable application. The installed command defaults to **no token**;
explicitly enable authentication, quiet output, a private token file,
no sandbox installs, a fixed base path and a bounded disconnect TTL. Omit
`--include-code`, remote notebook URLs, file watching and user-selected executables.
The [installed CLI contract](https://docs.marimo.io/cli/) and
[authentication guidance](https://docs.marimo.io/guides/deploying/authentication/)
are reference inputs; exact-image functional/negative tests decide support.
The launcher and gateway have a partial native implementation; an actual
two-human Hub/widget slice passes at `1552d41`. The full service is not yet
qualified.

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

## Approved synthetic design, targets and bounded pilot

Initial app: `rex008_dashboard_fixture`, with reviewed source closure and a private
synthetic staging policy. Use only owned `ohlcv_hourly` and `positions` fixture
publications, labelled `synthetic_fixture_only`; no market, production or
researcher's private data. The app data login can SELECT only the approved read-only
views. Approved display is the fixture's aggregate metrics and actual input
revision/freshness; no raw download, external calls, writes or job submission.

Audience: three individually authenticated owned synthetic users. One receives a
direct `view` grant; the second receives `view` through one owner-controlled demo
group; the third remains ungranted. Test direct/user-group removal and source-policy
revocation during actual use. Source/data-policy and release/audience widening
require a new exact independent review. Native provider ingress/identity bindings
must be reviewed for their actual names before rollout.

Proposed pilot schedule: one bounded 60-minute observation window on each of five
explicitly approved working dates, with at most 15 minutes at the declared
10-viewer load per window; stop owned viewer processes between windows. Use
120-second cold readiness and viewer idle expiry, a 15-minute viewer absolute
lease, at most 1 CPU/2 GiB/128 PIDs per viewer and transactionally enforced
host/project caps. No always-on compute commitment follows from a stable URL.
Keep immutable source/releases, input references and controlled audit under
the original retention horizon and any hold; source-owner policy may require
longer retention. The duration withdrawal does not shorten scheduled retention. Proposed registry/release RPO is 5 minutes and service RTO 15 minutes;
qualify them under an actual independent restore, including full provisioning time.
Viewer widget state is ephemeral and explicitly resets on backend replacement.
The measured host profile and per-run regional cost upper bounds
must fit the approved USD 25 cap before launch. None of these targets is measured
or accepted merely by writing it here.

## Approved engineering targets; measurements remain required

The owner-approved targets are 10 viewers, one active query per viewer, 120-second
cold readiness, p95 warm widget response within 2 seconds, 30-second query timeout
and active-session revocation within 5 seconds. The synthetic fixture,
recovery/retention targets and Joshua Myers as reviewer remain approved. The
previous December 28–31 / January 4 calendar and five one-hour windows were
withdrawn on December 28. No minimum duration or dated observations are required;
technical qualification and explicit owner acceptance remain separate scopes for
editor and dashboard. The isolated GCP regional cap remains USD 11, preserving
USD 5 cleanup and USD 9 uncommitted within USD 25. The
[revised estimate](../dashboard-pilot-cost-readiness-2026-12-28.md) is USD 7.9835
with five unused compute/IP hours removed; original retention remains unchanged.
The approved private hostname is `dash005.jarvis.internal`; the
[public TLS reference](../evidence/research/dash005-gcp-2026-12-28/tls-reference.json)
pins its dedicated certificate and scoped client trust. No public service
ingress or global trust change is approved. Editor component evidence
does not establish dashboard measurements. The current task's combined cloud
cap is USD 25,
including failures and cleanup, with USD 5 reserved for cleanup.

## Required next evidence and release decision

1. Joshua Myers is the assigned research/security/data/operations reviewer and
   approved the synthetic design and targets in this task. Retain cost/deployment
   approval and final acceptance separately from the duration withdrawal.
2. The first maintained run-mode prototype passes in the exact frozen image:
   [workflow 52191165659](https://github.com/qtrpartners/jarvis/actions/runs/52191165659),
   [controlled receipt](../evidence/research/rex008-preparation-2026-12-27/run-mode-prototype.json).
   It proves authenticated widgets, base-path/WebSocket operation and independent
   state in two constrained backends, with zero owned-container residue. Actual
   The later [two-viewer Hub receipt](../evidence/research/rex008-preparation-2026-12-27/dashboard-two-user-qualified.json)
   proves a native individually authenticated direct/group slice. Complete abuse,
   lifecycle/load/recovery and provider qualification remain required; neither
   receipt supplies final service acceptance.
3. Implement and qualify DASH-002–005 native releases, group authority/gateway,
   governed data reads and lifecycle/recovery under the approved decisions.
4. Complete DASH-006 technical integration/operating evidence and explicit owner
   acceptance without a duration gate, then independent GCP/AWS/Azure expanded
   acceptance as required by REX-008.

No provider rollout, real-market access or security-default weakening is approved
by this synthetic design decision. Only the separate owner amendment withdraws
the pilot duration/calendar gates. Private editors, reports and JPR-030 technical
acceptance retain their scope. The source-controlled plan and
accountable owner acceptance, rather than the implementer's tests, govern closure.

### Native identity refinement

The existing workspace owner registry rejects shared SQL identities or credential
references. Preserve that boundary: use distinct per-viewer, app-scoped read-only
SQL logins/secret references with the same narrow app disclosure policy, instead
of weakening it to share a single login across viewers. They remain app data
identities, never personal researcher/controller credentials. Native permission,
peer and audit tests must qualify this narrower identity arrangement before rollout.
