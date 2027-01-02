# Desktop and browser IDE integration: version survey and delivery plan

Status: mandatory; implementation and native qualification planned.
Scope amendment 2026-12-29: the [P11 team research plan](team-research-project-plan.md)
adds the project hub and selected agent/Mos/GitHub-broker requirements under
TEAM-001/003. P9 remains responsible for environment/editor/run controls; the
P11 features are separately required and planned, not implemented by this amendment.
Surveyed 2026-12-22 against published main
[`41481b5c99f71945f1ed1927a482b3090e266d02`](https://github.com/qtrpartners/jarvis/tree/41481b5c99f71945f1ed1927a482b3090e266d02).
The [production plan](../PRODUCTION_PLAN.md) owns current scope and status; this
document reconciles earlier versions and specifies P9 delivery. Plans describe
requirements; code presence, offline tests and native acceptance remain distinct.

Scope amendment 2027-01-01: required
[P13 / CONN-001–012](connectors-ingestion-project-plan.md) adds a reusable SaaS
layer, direct vendor market-data ingestion and warehouse ingestion. It supersedes
the database-only target boundary and general-SaaS exclusion in the historical
survey below; existing implementation and acceptance keep their original scope.
Its [local/shared-file extension](file-ingestion-project-plan.md), CONN-009–012,
adds client upload and approved share/root ingestion through common file-selection,
preview/mapping and dataset APIs. A desktop path needs explicit upload or a
qualified source connection before remote jobs can use it; Excel/VBA execution
and full workbook editing are separate capabilities.

## Versions surveyed

| Version | Research/desktop/browser coverage | Reconciliation |
|---|---|---|
| Original downloaded `research-platform-plan.md`, 357 lines | M1–M7, one image, tunneled Jupyter, single user; no general desktop/browser IDE lifecycle | Historical architecture only; current database-only inputs and acceptance supersede its ingestion/production assumptions. |
| Published main at `41481b5`, `PLAN.md` and `PRODUCTION_PLAN.md` | Original M1–M7 plus current P5/P6 implementation, active AWS P7.2 and optional research roadmap; no M8–M13 delivery section | Preserve all current implementation/native receipts and make research/IDE completion explicit in P8/P9. |
| [Marimo plan at `6e9656f`](https://github.com/qtrpartners/jarvis/tree/6e9656f88e8e17cbaafa7420e472e3432c195cfe), branch `docs/marimo-plan-20261218` | JPR-024–030: native Python notebook, second authenticated browser notebook service, shared image/storage and rollback | Ancestor of main; [PR 77](https://github.com/qtrpartners/jarvis/pull/77) merged. Retain those IDs. Required notebook delivery is P8.1; a notebook editor does not satisfy general browser IDE acceptance. |
| [Desktop/browser draft at `c0ab12a`](https://github.com/qtrpartners/jarvis/tree/c0ab12a0130a57f35989d282a4bc15833a3ad36f), branch `docs/browser-ide-project-plan` | M8 environment context; M9 database catalog; M10 product/SaaS connectors; M11 execution; M12 console; M13 VS Code/JetBrains/third desktop client, browser gateway and isolated workspaces | Not an ancestor of surveyed main. Adopt the workspace, environment, approved-run and browser requirements through IDE-001–007. Reuse current P5 data contracts. The draft's older vendor-ingestion assumptions conflict with the current database-only boundary. |
| Local `/Users/josh/Projects/jarvis/PLAN.md` and `PRODUCTION_PLAN.md`, uncommitted | PLAN M8–M13 matches the browser draft's substantive architecture; production draft maps P5.9–P5.13 to environment/connectors/run/console/IDE scope | Preserved unchanged in the original checkout. Source is older (`4fa50df`) and production status is stale; import requirements selectively rather than replacing current main with these files. |
| [Mos integration draft at `bfe0a03`](https://github.com/qtrpartners/jarvis/tree/bfe0a03a5194cb10d45224f4423e59fbf66581a4), branch `docs/mos-notebook-integration` | Native-notebook authoring, watched saves, JPR-031–034 plus an external research GitHub broker JPR-035–039 | Not an ancestor of surveyed main. The 2026-12-29 scope amendment selects its notebook/agent connection and scoped GitHub-broker requirements for TEAM-003, without adopting the entire draft. Editor delivery still does not imply a qualified Mos worker/profile or broker. Preserve revision-checked saves and credential boundaries. |
| Active AWS worktree at `6a785c0`, branch `feat/phase7-aws-foundation` | Current database-only boundary, AWS foundation and qualified-versus-planned distinctions | Changes merged by current main; retain its current provider status and paid-rollout boundaries. |

For local reproducibility, surveyed SHA-256 values are:

- Local PLAN: `370894058c39962b7b7deebcca7307b16cfa6b5b14b536397ef6d5c9e9c247f3`.
- Local production draft: `9a779e938b97876437cb5ba89bd59e40554bc7a8e543073efa04900c5162877a`.
- Downloaded original: `48292aa5c0eb081efa50fcfb69887b6e6d90c5b268dd07133ed717cd030d5c74`.

## Findings and selected reconciliation

The strongest desktop/browser requirements were stranded in an unmerged branch
and an uncommitted local draft. The main CLI registers research operations but
has no `ctl env`/`ctl ide` implementation or general IDE gateway. Treat those
features as planned; the existing Jupyter service and P5.8 API are reusable inputs.

The draft production backlog reuses JPR-024/025/026/027 for database, connector,
workspace and SaaS work, conflicting with the merged Marimo IDs. Keep JPR-024–030
for Marimo; use IDE-001–007 and REX-001–008 for this scope. Older draft JPR-026
workspace requirements map to IDE-001/003/004, and its browser additions map to
IDE-005/006/007. Existing JPR-016 remains the database-only implementation;
P13 separately adds direct vendor acquisition and reusable SaaS/warehouse
ingestion. P5 plugin/manifests/resource controls remain reusable requirements
for the expanded source paths.

M8 maps to IDE-001, M11 to IDE-002, M12's launch/status/approved-run subset to
IDE-005, and M13 to IDE-003–007. M9's required database access reuses current P5
contracts. The general M10 external-product/SaaS framework was previously a
separate proposal. The 2027-01-01 P13 amendment makes a reusable SaaS layer and
direct vendor/warehouse ingestion required project scope. It is not a prerequisite
for opening an IDE. Existing P5 remains
database-only until new source paths pass P13's governed publication, entitlement
and access gates. The selected external harness/notebook-authoring and scoped GitHub
broker requirements are now required under P11 / TEAM-003, with their incremental
estimate outside P8/P9. Name the reference harness, adapter/transport, disclosure
policy and cross-repository ownership before implementation. This does not adopt
the entire Mos draft or claim an implemented connection. Individual research Git
authentication continues to require the approved boundary.

The version-survey table and database-only reconciliation above describe the
earlier baseline. P13 changes forward scope, not the implementation or acceptance
record for those surveyed versions. IDEs discover approved SaaS/vendor/warehouse
profiles through the shared connection API; they do not embed upstream credentials
or bypass production inspection. Reuse TEAM-003's scoped broker for GitHub actions.

No browser engine or exact client version is selected by this survey. The draft
names code-server and OpenVSCode Server as candidates; IDE-005 must qualify its
chosen release, license, authentication integration, browser/extension matrix,
maintenance policy and rollback. A dedicated production viewer is an accepted
implementation of inspection where a general editor cannot enforce the profile.

## Environment and workspace contract

Terminal-first amendment 2027-01-01: the
[terminal startup plan](terminal-start-project-plan.md) makes installed
`ctl start` the primary entry point for starting/resuming an owned development
workspace and attaching a shell. One-time setup and sign-in establish defaults;
`--open` can select Jupyter, Marimo or an IDE. Deliver through IDE-001/003/004 and
XPL-002/003/006 without requiring the console or project hub. These interfaces
remain planned. Existing environment, identity and production restrictions apply.
The production version must expose an installed `jarvis` command that defaults
to this startup flow and reuses the same backend as `ctl start`. Release delivery
includes first-run setup, managed runtime identity and qualified client opening;
the local repository launcher is an interim convenience, not IDE completion.
Use `jarvis dev`, `jarvis stage` or `jarvis prod` for explicit target selection;
production retains its inspection-only boundary and defaults remain development.
P12's [usability plan](usability-efficiency-project-plan.md) integrates this work
with setup/login, diagnostics, run/publication UX and continuity. Its
[Airflow integration](airflow-research-integration-project-plan.md) adds optional
development scheduling and an authorized console/hub Airflow section; use the
same environment/project context and preserve native DAG/run authority.

Use one visible context for environment and group, mapping development/testing/
production to the existing dev/stage/prod roots. Persist selection atomically in
ignored local state with restrictive permissions. Verify generated configuration,
project/account, region, group, image/configuration identity and Terraform root;
reject missing/stale/conflicting selections. Context selection and execution use
the existing production approval rules. An environment change opens another
workspace/profile; it never carries an existing kernel, terminal, forwarded port
or credential into another environment.

| Environment | Local desktop client | Browser client | Source and authority |
|---|---|---|---|
| Development | Local reproducible dev container or individually owned remote workspace | Individually owned remote IDE reached through authenticated HTTPS | Visible dirty working tree allowed; edit/test/debug/terminal within approved development resources and database grants. |
| Testing | Per-user remote workspace and separate client profile | Per-user remote IDE under a testing origin | Start from clean candidate source/image; edits remain on a user branch. Workspace-local tests are allowed; shared testing runs require a new clean image. |
| Production | Separate inspection profile/window | Separate inspection viewer or qualified restricted editor | Deployed source and signed digest, read-only code/config metadata/logs and explicitly granted database inspection; registered approved batch runs only. No arbitrary terminal, tasks, debugger execution, writes, installs or Git write authority. |

TEAM-001's project hub consumes these contracts and extends the narrower P9
launch/status/run console with cross-object discovery and optional study tools.
TEAM-003 uses the same source/environment/run context for agent tools, with
explicit capabilities rather than inherited model/GitHub/cloud credentials.

All clients display environment, project/account, actor, source revision/dirty
identity, image digest, configuration fingerprint and capabilities. A versioned
manifest binds those fields to profile/resources, approved database aliases,
extension lock, declared ports, storage and lifetime. Unknown capabilities fail
before creation. Notebook, IDE, CLI and batch use the same chosen provider/profile
runtime family and maintained tools; editors do not install a new production
interpreter or inherit unrestricted database credentials.

## Delivery and acceptance

All commands below are planned interfaces. The platform maintainer assigns a
named workspace implementer and security/operations reviewers before execution.

| ID / dependencies | Owner and deliverable | Required acceptance |
|---|---|---|
| IDE-001 / current configuration and P5 access contracts | CLI/workspace: `ctl env use/current/list`, workspace schema, environment display and manifest validation | Verify aliases, atomic state, group/config consistency, missing/stale overrides and noninteractive production rules. Changing environment cannot reuse a terminal, kernel or credential. |
| IDE-002 / IDE-001, existing `ctl run`/P5.8 | Runtime: one durable approved-run API for CLI/desktop/web | Submit/status/log/cancel/result agree on run/source/image/config identity. Client disconnect does not terminate batch. Production rejects inline, dirty, unsigned, arbitrary-module, overprivileged and cross-environment requests. |
| IDE-003 / IDE-001 and runtime recipe | Developer experience: reproducible local dev-container plus VS Code/JetBrains connection profiles and third-client adapter | Complete local and remote edit/test/debug, formatting/type/test commands and Jupyter kernel attachment from the pinned profile. Qualify a third standards-compatible client such as Zed; record actual client/OS/version limitations. |
| IDE-004 / IDE-001/002, REX-006 identity/storage primitives | Workspace/operations: `ctl ide start/open/status/stop/doctor`, per-user remote provisioning and restricted SSH/IAP or equivalent | Two users cannot see each other's home/source/scratch/process/kernel/port/identity. Test CPU/memory/storage quotas, cost labels, idle/TTL cleanup, revoke, missing mount and interrupted provision/reconnect; no orphaned billable workspace after cleanup. |
| IDE-005 / IDE-002/004 | Web/security: engine ADR, fixed per-environment console launch/status/run and HTTPS gateway; `ctl ide open --ide browser` | SSO/MFA and user/workspace authorization on every HTTP request and WebSocket handshake; revalidation/termination of active sessions within an ADR-declared interval. Test forged identity, copied links, cross-user/environment routing, CSRF/origins, direct backend denial, allowed preview paths and reconnect. URLs/browser storage contain no cloud credentials or bearer grants. |
| IDE-006 / IDE-002/004/005 | Security/workspace: deployed-source/image-pinned inspection profile or dedicated read-only viewer | Attempt writes, arbitrary terminal, package/extension install, task/debug execution, undeclared tunnels, Git push and unapproved data/export actions through backend APIs and extension paths. Reject each while approved inspection and registered runs succeed. Creating a patch means a separate development branch, never changing the production filesystem. |
| IDE-007 / IDE-003/004/005/006, REX-008 | Operations/research: integrated client, recovery and provider qualification | Exercise desktop/browser edit-test-debug in dev/stage, declared supported browsers, save/reopen, HTTP/WebSocket interruption, previews, expiry, disabled-user/revocation, image/extension upgrade and rollback. Replace a workspace and recover saved source and run references. Qualify GCP, AWS and Azure independently and record support/maturity. |

Planned terminal-first examples:

```text
ctl setup
ctl login
ctl start
ctl start dev
ctl start --open marimo
ctl stop
```

Planned explicit environment/editor controls remain available:

```bash
uv run ctl env use development
uv run ctl ide open --ide vscode
uv run ctl ide open --ide jetbrains
uv run ctl ide open --ide browser
uv run ctl ide status
uv run ctl ide doctor
uv run ctl ide stop

uv run ctl env use production
uv run ctl ide open --ide browser --mode inspect
```

## Isolation, identity and operations

TS-001–006's [optional Tailscale backend](tailscale-access-project-plan.md)
qualifies terminal, console and workspace connections alongside existing access
paths. Trusted project/environment endpoints, individual application identity,
native grants and production restrictions remain enforced after tailnet access.
Use private tailnet/Serve routes; no Funnel or public fallback. Qualify client/
gateway support, HTTP/WebSocket/terminal reconnect, stale/copied routes and
active-session revocation rather than assuming network membership supplies access.

Provision per-user disposable workspace backends separately from console read/run
identities. Reuse REX-006's tenancy primitives, but qualify each editor's process
and extension behavior. Give each user short-lived scoped identity and isolated
storage. Expose only approved IDE/Jupyter/preview ports through authenticated
tunnels/gateway routes; private backends have no direct public ingress. The gateway
cannot proxy arbitrary destinations. Separate fixed dev/stage/prod origins enforce
their own identity and access policy; navigation does not grant destination access.

Pin and review extension/language-server/dev-container inputs and record licenses
and checksums. Testing/production cannot install marketplace extensions dynamically.
Credentials cannot be stored in source, settings, extension state, history, kernel
files or synchronized preferences. Production receives no Git write credential.
Qualify the individual Git authentication boundary for development/testing against
kernel/extension access before enabling publication; a general forwarded agent or
host credential helper is not automatically an acceptable credential broker.

Keep the console read/run/operate identities separate with narrow underlying cloud
permissions. Console launch/run does not gain release, IAM, arbitrary-secret or
raw production shell authority. Reuse existing promotion/rollback and database
access contracts; evaluate capability grants server-side rather than trusting a
browser-selected environment or profile. Audit actor, workspace lifecycle, target,
source/image/config identity, approved run, forwarding, revoke and cleanup without
recording source keystrokes, notebook outputs or credentials.

Closing the editor does not stop a durable batch run. Workspace idle timeout and
absolute lifetime still apply. Durable source is saved/committed under the declared
recovery policy; unsaved editor buffers have no survival guarantee. Backup/restore
checks must cover accepted saved source, workspace metadata and run references.
Record upgrade/source compatibility and restore the prior accepted image/profile
and configuration on rollback. Production pinning remains independent of an
unfinished development branch or a user's editor settings.

## Cross-platform dependency

The required [P10 cross-platform plan](cross-platform-delivery-plan.md) qualifies
native CLI setup, host paths/permissions, Linux containers and architecture
compatibility across macOS, Windows and Linux. IDE-003/007 must use that host
matrix for desktop/browser acceptance. A P9 client or cloud pass alone does not
qualify an OS. Share implementation and evidence; count incremental OS work in
P10, with workspace/editor/provider functionality remaining in P8/P9.

## Completion and effort boundary

Desktop and browser delivery are mandatory independently. Browser Jupyter/Marimo
access does not establish a general IDE workspace, and a desktop SSH connection
does not establish browser authorization. Require functional, denial, lifecycle,
revocation and recovery evidence for every exposed client/provider combination.
Publish the supported matrix and accurate limitations alongside receipts.

P9.1–P9.6 are estimated at 220–360 remaining engineering hours, excluding shared
tenancy charged to P8.6. Expanded provider research/IDE qualification is charged
once under P8.8/P9.7 in the production-plan effort table. Exact client releases,
browser engine choice, accelerator backend and source approval remain implementation
decisions requiring qualification; local plan approval does not qualify deployment.
