# Individual notebooks and source recovery

P8.6 / REX-006 uses JupyterHub 6.3 and DockerSpawner 14 for individually
registered PAM or HTTPS OAuth subjects. The managed server is Linux. Host CLI
clients use the existing portable `ctl`; this does not require a Docker daemon
on the client's computer. The original single-user Compose/SSH pilot remains
unchanged. Real-time shared-document editing is REX-007.

## Identity and authority

An owner-approved registry binds an authentication issuer/subject to one Hub
username, stable native UID, immutable policy version, individual governed
PostgreSQL identities and individual secret references. UIDs cannot collide with
host logins or another registered workspace. A protected controller login cannot
replace these facts, source grants, publication payloads or reserved charges.
Registry tables enforce native PostgreSQL row security. Exact approved policy JSON is retained alongside
its JSONB representation with a database equality constraint, preserving the
column order used by existing governance hashes. Users receive no workspace
DDL or table grants. The controller is a privileged platform component and can
operate every server in its registered Hub. Host root, the Docker daemon, schema
owners and approved runtime publishers remain trusted administrators.

Users receive private PID/mount/network boundaries, their own home filesystem
and scratch tmpfs. The controller's Docker socket, host files, credentials and
another user's mounts are absent. Notebook and kernel processes run as the
registered nonroot UID. A trusted root watchdog retains only SETUID, SETGID and
KILL capabilities, drops all supplementary groups for the user process and
terminates that UID's descendants on exit. Users cannot signal the watchdog,
change UID or replace the read-only runtime. Untrusted native code still shares
the host kernel: this is container isolation, not a hardware security boundary.

The owner-approved image digest and complete runtime profile are checked before
spawn and again inside the server. Only the Hub's own scoped server credentials
are inherited. The broker projects only the individual's approved database
credential material. Production environment credentials are accepted only with a
root-owned, read-only and unexpired projection manifest binding the native UID,
project/principal, exact source hashes, approved cloud secret references and value
hashes. Plain environment overrides remain denied; users receive no broker cloud
identity. Market-data access continues through the governed database
client and individual native grants. No shared VM metadata identity fallback is
allowed; metadata, DNS fallback, peer networks and arbitrary internet egress are
blocked by host rules. Explicit database endpoints and the private Hub API are
allowed. Changes to source endpoint IPs require a new approved policy.

Per-user native UID and SQL identities are implemented here. Per-user cloud
service accounts, workload identity federation, provider firewalls, persistent
provider disks and their integrated operating acceptance remain REX-008 rollout
work. This component must not be advertised as qualified cloud IAM isolation.

## Resource and lifetime contract

Hub registry work uses separate bounded authority, control and lifecycle worker
lanes. `HubConfig` defaults are 4/2/4 admitted workers with 5/30/120-second
operation budgets. Overload fails immediately; cancelled requests retain their
slot until actual completion, and unresolved cleanup quarantines capacity.
Hub ORM objects remain on the Hub thread. See [ES-04 qualification and operating
response](es04-bounded-registry-qualification.md) for configuration ceilings,
generation checks, measurements, recovery and rollback.

Policies pin the image/profile, resource class, home/scratch/PID ceilings,
aggregate concurrency/CPU/memory quotas, idle and absolute lifetime, checkpoint
interval and approved retention policy. Home is a dedicated ext4 filesystem with
a hard backing-image size; scratch is a bounded tmpfs. Linux cgroups enforce CPU,
memory without additional swap, and PID limits. Shared REX-003 admission reserves
the maximum resource envelope and attaches environment/project/owner labels.
Stopping releases concurrency while retaining the daily charge.

Each session stores a database-clock deadline. Client reconnection and Hub
restart preserve that deadline. Stopped sessions lose their server tokens and proxy
routes; a later spawn receives new credentials. The controller reconciles missing/stopped
containers, expired sessions and revoked identities. The independent watchdog
also enforces the original lifetime if the Hub disappears. Idle means no
substantial descendant CPU activity or source save, using the shared managed
compute activity detector; browser connectivity is not a lease renewal. Blocking
IO can be idle. A sustained compute workload remains subject to the absolute
limit. Authority loss denies new activity and stops owned servers. Database and
Docker outages must be treated as unresolved until reconciliation confirms both
the native process state and reservation state.

## Source checkpoints, sharing and recovery

A checkpoint freezes the private filesystem while reading bounded, regular
source files, stores per-file SHA-256 and an immutable publication payload in the
approved database, and links its index to the native session and owner policy.
Limits are 10,000 files and 10,000 visited directories, 4 MB per file, 10 MB raw source and 16 MB per
bundle. Symlinks, hardlinks, special files, path traversal, Windows drive/device
paths, `.env` names and key/certificate suffixes fail. Runtime caches, local
package installs and credential/config directories are omitted. Checkpoints are
bounded source recovery; memory, live kernel state, arbitrary filesystem
metadata and package caches are not restored. Users should keep credentials out
of ordinary notebook source and outputs; filename filtering is not content DLP.

Ordinary stop, expiry and revoke preserve the home filesystem. Failed starts
remove projected session secrets. Host restart remounts only the exact private
root-owned backing image whose stored username, Hub, UID and size match the
registry; a missing or ambiguous mount fails closed. A newly provisioned empty
home can recover the latest retained checkpoint. Explicit recovery requires a
stopped server and empty verified home, validates all content and paths before
writing, restores only that user's files, and records an audit event. An existing
home is never silently overwritten. Source hashes and an actual kernel result
must match after loss/recovery qualification.

Checkpoints use an approved REX-005 publication retention policy. Its minimum
must cover the maximum session lifetime; active policies keep source until an
owner explicitly manages their lifecycle. Legal holds, reference closure and
restore-before-purge come from the publication authority. This does not provide
a full backup of the registry, Hub database or cloud storage. Owner-controlled
PostgreSQL backup/PITR and tested restore of those authorities remain required.
Do not run publication purge without preserving required recovery checkpoints.

Sharing defaults to deny. Owners create named resources and approve individual
read/write grants. Users publish selected immutable checkpoint files; a write
uses an expected version and fails on stale updates. A shared publication refers
to its retained source checkpoint. Removing a grant blocks future retrieval;
previously downloaded copies cannot be revoked. Sharing never mounts a peer home
or permits ordinary concurrent writes to one notebook. REX-007 adds supported
real-time collaboration separately. Source-sharing grants do not change native
database entitlements or replace classified-data export approvals; notebook
content and outputs still need the applicable owner review.

## Provision and operate

Install `research-platform[workspace]` on a dedicated Linux controller, Docker,
ext4/loop utilities, iptables, PAM or a verified HTTPS OAuth provider, and the
locked proxy from `docker/workspace/proxy` using `npm ci`. Build the actual shared
runtime in `docker/Dockerfile` and record its immutable digest/profile. Public
Hub traffic requires HTTPS and separate per-user DNS subdomains behind a trusted
frontend, with both `public_url` and `subdomain_host` naming the same Hub origin
and wildcard user DNS below it; no same-origin user content. The proxy listens on loopback. The private
Hub API binds the private default Docker bridge interface, and must be reachable only from provisioned server bridges and administrative
health monitoring. The controller owns only its approved private storage root
and dedicated bridge/firewall chains; never run it against unrelated workloads.

Use owner credentials only in a protected maintenance session. Set
`RP_WORKSPACE_OWNER_CONFIG` to the approved PostgreSQL Source JSON; resolve its
credential environment through existing secure secret handling. Apply governance
and publication migrations first, then:

```sh
python -m jobs.common.workspaces.admin install
python -m jobs.common.workspaces.admin controller LOGIN HUB ENVIRONMENT PROJECT
python -m jobs.common.workspaces.admin policy /private/workspace-policy.json
python -m jobs.common.workspaces.admin user /private/workspace-user.json
python -m jobs.common.workspaces.admin operator USERNAME
python -m jobs.common.workspaces.admin share team_notes OWNER_USERNAME
python -m jobs.common.workspaces.admin share-grant team_notes USERNAME read
python -m jobs.common.workspaces.admin share-grant team_notes USERNAME write
python -m jobs.common.workspaces.admin share-grant team_notes USERNAME revoke
python -m jobs.common.workspaces.admin assign-policy USERNAME NEW_POLICY_ID
```

Owner provision of individual source/audit/governance identities must precede
registration. A controller login also needs REX-003 admission SELECT/INSERT, UPDATE(scope) for native row locking, and
status-only UPDATE on attempts, scoped to its deployment; do not grant charge updates.
Policies and identity bindings cannot be replaced in place. Policy assignment
requires a stopped server and shares the native admission lock; UIDs and subjects
stay unchanged. Home-size changes require separately reviewed storage migration,
not silent resizing. The registry checks native source-binding hashes and denies
shared SQL logins or credential references between users.

Start `python -m jobs.common.workspaces.hub --config /private/hub.json` from a
root-owned service with restrictive filesystem permissions, restart supervision
and a private environment containing controller/admission credentials. Deployed
Hub metadata must use a separately provisioned PostgreSQL database through
`RP_WORKSPACE_HUB_DATABASE_SECRET_ID` (or a protected
`RP_WORKSPACE_HUB_DATABASE_URL`). SQLite and test secrets are development fixtures
only. OAuth client material uses `RP_WORKSPACE_OAUTH_CLIENT_SECRET`; the optional
approved public database CA uses `RP_WORKSPACE_DATABASE_CA_FILE`. User credential
material comes from their registered secret references through the configured
cloud secret adapter. Never put secret material into policy JSON, shell arguments,
Git, logs or notebook source. JSON schemas are under `schemas/workspace-*.v1.json`.

Users authenticate in the browser, create their own scoped Hub token and save it
in a private file. Point `RP_WORKSPACE_URL` at the HTTPS Hub and
`RP_WORKSPACE_TOKEN_FILE` at that file. Then use:

```sh
ctl workspace doctor
ctl workspace start
ctl workspace open
ctl workspace status
ctl workspace checkpoint
ctl workspace stop
ctl workspace recover
ctl workspace share-write team_notes CHECKPOINT_ID 0 --file study.py
ctl workspace share-read team_notes /private/shared-source.json
ctl workspace revoke USERNAME  # registered operators only
```

Revocation disables the native identity, rotates its Hub cookie identity, deletes
its API/OAuth tokens and codes, stops its kernels and denies fresh authentication
and spawn. Native source authority revocation also blocks fresh governed access.
Revocation does not erase previously accessed source/data. Restoring access or
changing identity credentials is an owner maintenance decision, never a user API.
Do not delete homes as a stop hook. Decommission only after retention/hold review,
verified recovery and explicit storage-owner approval.

## Threat and operational review

| Threat | Control and required evidence | Residual boundary |
|---|---|---|
| Copied routes, tokens, username spoof or peer processes | Individual Hub OAuth, scoped APIs, fresh native identity checks, private UID/container/filesystem; actual two-user denial | Administrator and runtime publisher remain trusted |
| Credential theft or metadata fallback | No socket/host mount, minimal server environment, individual secret projection, allowlisted host egress | Source content itself may contain user-entered secrets |
| Quota bypass or orphaned work | Native cgroups/filesystem/tmpfs, retained admission charge, protected watchdog, restart reconciliation | A failed Docker control plane needs host response |
| Replay, stale sharing or unsafe restore | Expected version, immutable retained source, hashes, full path validation and empty target | Downloaded shared content cannot be recalled |
| Dependency/authority failure | Reject login/admission, stop running servers, original watchdog deadline; tested retry/reconciliation | Registry/Hub backup restore is an operating dependency |
| Supply-chain or privileged insider | Locked image/profile/proxy, no user image/path options, owner-only facts | Signed image promotion/host patches remain release operations |

Audit stores identifiers, operations, session IDs, digests and database timestamps;
no credential material or unrestricted kernel output. Monitor active sessions,
missed checkpoint intervals, `checkpoint_failed`, failed-closed reconciliation,
retained charges, unexpected containers/mounts and revocation-to-stop delay.
Alert on unresolved stop/restore and native authority drift. CI retains controlled
synthetic aggregates, source hashes and test counts, with 30-day artifact expiry.
Raw Hub/container logs stay in the owned fixture and are not evidence bundles;
failure diagnostics use an allowlist and redact token-like identifiers. There is
no production traffic or long-term telemetry claim in this qualification.

Rollback stops admission and owned servers while preserving homes, publication
checkpoints, reservations and audit. Keep the previous pilot untouched. Do not
remove the SQL schema or backing images to undo a controller release. Stop
qualification or rollout on cross-user access, credential leakage, quota bypass,
ambiguous identity/mount, unresolved stop or a recovery mismatch. Consult the
[verification plan](research-tenancy-plan.md) and the eventual retained
qualification record for observed results.
