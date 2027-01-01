# Optional Tailscale access backend

Status: planned, optional to enable; added 2027-01-01. Baseline: main `293f4e3`.
This plan adds a supported access option for terminal, console and workspace
connections under IDE-004/005, UX-001/002/003/006/009/012 and TEAM-005. TS-001–006
define delivery and qualification; adding this document does not implement or
enable Tailscale, Serve, enrollment, identity federation or any public endpoint.
The [production plan](../PRODUCTION_PLAN.md) owns current scope.

## Outcome and boundaries

One person can connect from authorized machines to the same remote Jarvis context,
and multiple individually authenticated people can reach only their allowed
services. Terminal, hub/console, notebooks, supported IDEs and approved agent tools
use the selected project's environment and access backend. The Airflow UI and
published dashboards remain protected by their existing application policies.

Tailscale is optional. Keep qualified SSH/IAP or other configured access paths
available without installing or enrolling in Tailscale. Resolve the backend from
explicit validated configuration and show it in the client; do not silently change
backend, environment, account or endpoint when a connection fails. No new research
workflow, minimum team size, method gate or pilot duration is introduced.

Use private tailnet connections and, where appropriate, Tailscale Serve for HTTPS
to approved gateways. Serve makes services available within the tailnet; Funnel
exposes services to the public internet. **Funnel is outside this private research
access contract:** setup/start/reconnect must not enable it or reuse a public
Funnel route. Qualification must verify private access without creating a public
Funnel endpoint. See [Serve and Funnel](https://tailscale.com/docs/features/tailscale-serve).

Network reachability does not grant a Jarvis principal, workspace, data role,
dashboard audience or Airflow DAG permission. Preserve application authentication,
current per-object grants, native database identities, resource/admission policy,
model-data disclosure and the production inspection/approved-run boundary. A
Tailscale route cannot enable arbitrary production SSH, shell, Git write or task
execution. Tailscale provides neither file synchronization nor shared interpreter
memory; reuse the existing Git/storage/checkpoint/backup and collaboration systems.

## Delivery and technical qualification

Platform/network coordinates. Identity/security owns identity/policy; developer
experience owns CLI/setup/diagnostics; web/workspace owns gateway/client adapters;
operations owns lifecycle/recovery. Assign named implementers/reviewers and pin
supported client/daemon variants, versions, deployment topology and feature
availability before implementation. Reuse existing IDE/XPL/TEAM/UX contracts once.

| ID / dependencies | Accountable owner and deliverable | Required technical evidence |
|---|---|---|
| TS-001 / IDE-001/004/005, UX-001/002 | Platform/network + developer experience: optional backend selection, trusted endpoint discovery and per-project/environment context | Explicit Tailscale and existing qualified backends resolve the correct actor, project, dev/stage/prod target and workspace. Missing/ambiguous configuration fails before mutation; no silent public/provider/environment fallback. Non-Tailscale installations continue to work. Record supported client/host/OS and service topology. |
| TS-002 / TS-001, native gateway/auth contracts | Web/workspace + network/security: private tailnet transport and approved HTTPS Serve/gateway routes | Qualify console, notebook, IDE and approved API connections, HTTPS/DNS/base paths, assets, redirects and WebSockets. Retain separate environment/app origins and deny raw backend/kernel/control bypass. Unjoined/unauthorized devices and public/Funnel paths cannot reach protected services. No startup step creates a public exposure. |
| TS-003 / TS-001/002, REX-006, TEAM-005 and current application/data policy | Identity/security: scoped tailnet grants and explicit mapping to existing human/device/workload identities | Network, Jarvis project/environment, native workspace/database, dashboard and Airflow rights remain separate. Reject forged identity/capability headers, wrong account/tailnet/project/environment and device-to-human confusion. A route, server tag or network-admin role never supplies application ownership or production execution authority. |
| TS-004 / TS-001–003, UX-006 and XPL-002 | Developer experience + operations: connection diagnostics integrated into the user-facing `jarvis` diagnostic/setup flow | Distinguish missing/unsupported client, stopped daemon, signed-out/expired device, wrong tailnet, failed DNS/TLS/route, unreachable gateway, denied network policy and denied application grant. Output safe scoped codes and next steps. Default diagnosis is read-only; no credentials or full peer/device inventory in logs, URLs or support output. |
| TS-005 / TS-002–004, IDE/XPL session and UX-009/012 durability controls | Workspace + identity/security: reconnect, device handoff and bounded active-session revocation | Test sleep/wake, network change, disconnect, expired login/device, tailnet removal, network-grant change and Jarvis/application-group revoke. New connections fail under current authority; sensitive existing terminal/HTTP/WebSocket sessions close or reauthorize within an approved measured bound. Reconnect never revives stale grants or switches the actor/environment. Saved work and durable jobs retain their declared lifecycle. |
| TS-006 / TS-001–005, XPL support matrix and native operations/recovery | Operations/release + network/security: scoped enrollment/cleanup, supported-version documentation, telemetry, upgrade/rollback and outage recovery | Native supported OS/client/gateway cells pass. Restore rechecks current identities/routes/grants and cannot restore revoked access or Funnel exposure. Rollback restores a previously qualified private path only through explicit configuration. Cleanup removes only owned connectivity resources, preserves retained work and leaves explicit recovery state after failure. |

## Endpoint, identity and permission contract

Bind each endpoint to stable project/environment, provider/account, gateway and
service identities in trusted configuration. MagicDNS/Serve names are discovery
inputs validated against that mapping, not proof of application access. Do not
allow arbitrary user-supplied proxy destinations. Keep dev/stage/prod endpoints
and the dashboard app/control cookie boundaries separate. A private URL still
requires current authorization; possession of a copied link grants nothing.

Use explicit least-privilege network grants for the required services and devices,
not broad access to all machines or cloud subnets. Prefer access to the approved
gateway over exposing notebook kernels, administrative databases or the Docker
socket. Where SSH is an approved development path, use an individually scoped
adapter and qualify the chosen SSH method/host support; Tailscale connectivity
does not bypass P9's production restrictions.

Tailscale grants can carry application capabilities, but applications must define,
validate and enforce their meaning. Keep Jarvis's native per-object authority;
any capability mapping needs an explicit reviewed adapter and schema. See
[Tailscale grants](https://tailscale.com/docs/features/access-control/grants).

Serve can forward identity/capability headers. Trust them only through the
qualified proxy boundary, prevent direct backend/header spoofing and map them
to stable approved identities rather than accepting a caller-chosen login string.
Human identity headers are not supplied for tagged-device traffic; workload/agent
connections therefore need their own explicit identity/capability contract.
Retain normal application login when no qualified identity adapter exists. See
[Serve identity and app capabilities](https://tailscale.com/docs/features/tailscale-serve#identity-headers).

Dashboard grants/release review, Airflow DAG/action policies, database data roles
and model disclosure remain enforced after network authorization. Preserve the
registered approved-run route for production actions. Adding a user/device or
changing a tailnet group cannot silently grant broader application/data access.
Offboarding reconciles each relevant authority and active client, not just the
network membership list.

## Diagnostics, reconnect and continuity

Integrate TS-004 into UX-006's `jarvis` diagnostic facade. Exact command/flag
spelling is selected with the production CLI interface; do not advertise new
flags as implemented in the current local Bash launcher. Show the resolved
backend and environment, scoped connectivity/auth status, supported remediation
and whether failure occurred at the transport, gateway or application layer.
Noninteractive checks must terminate with useful exit codes and structured output.

Enrollment/sign-in and configuration changes remain explicit, supported setup
actions with the required OS privileges. Diagnostics must not automatically
enroll an account, modify grants, install a subnet router/exit node, expose a
service, refresh unrelated credentials or launch paid resources. Keep private
device/enrollment material outside source, images, notebook volumes and logs.

For one user's device handoff, demonstrate access to the same retained remote
workspace under current grants from independently authorized clients. Do not copy
host credentials, promise live-kernel transfer or silently create a second
billable workspace. For multiple users, verify allowed sharing plus cross-user/
project/environment denial without a shared login or private-home access.

Disconnect/reconnect does not cancel durable runs or change their source/input/
runtime identity. Revocation of interactive access must still be enforced through
application sessions and scoped connections. Test idle and active WebSockets,
terminal connections and copied/stale URLs; measure transport and application
revocation separately rather than assuming an immediate global cutoff.

Choose numeric connection, handshake/readiness, reconnect and revocation budgets
before qualification. Measure representative supported paths, including network
changes and degraded routing where applicable; do not promise bandwidth or latency
improvements without a baseline. A sleeping/unavailable workspace host remains
unavailable even when the client's tailnet connection is healthy.

## Delivery, operations and completion

Begin with a supported Linux gateway/host and synthetic development services,
then qualify the declared macOS, Linux, Windows/WSL client variants through P10.
Use the supported endpoint/provider matrix; installing a client or checking a DNS
name alone does not qualify every cloud, application or native OS path. Existing
local-only startup and qualified non-Tailscale connectivity remain independently
usable. Native control-plane/data/backend permissions are unchanged.

Before implementation, decide the trusted enrollment/identity ownership, client
and server placement, private DNS/TLS/Serve topology, grants/app-identity mapping,
managed session revalidation and policy/configuration source. Version and review
route/grant changes; document feature availability and operating cost without
assuming a plan tier or a new commercial commitment.

Operations owns diagnostics, device/key expiry and departure, gateway/Serve
restart, policy changes, outage response, update/rollback and recovery runbooks.
Loss of the access/control dependency must not broaden authority, mutate a
durable run or trigger a public fallback. Reconcile live leases and current
permissions after recovery. Preserve source, checkpoints, publication metadata
and audit retention; remove only task-owned connection resources.

Support is advertised only after TS-001–006 and each declared client/application
boundary have native positive, denial, reconnect/revoke and recovery evidence.
Missing observations stay unknown. Delivery uses bounded technical checks and
existing release gates, not a required team research journey. No new pilot
duration, network deployment or account change is authorized by this plan edit.
Re-estimate incremental adapter/qualification work after the topology/identity
decisions; count existing IDE/XPL/UX/TEAM foundations once and do not add an
unpriced allowance to stale historical remaining-effort totals.
