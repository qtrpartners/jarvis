# REX-006 qualification — 2026-12-27

Status: P8.6 / REX-006 is qualified at the managed Linux component boundary.
This record covers managed Linux components and synthetic users, not
production deployment, cloud IAM, capacity acceptance or the frozen JPR-030 pilot.

The [verification plan](research-tenancy-plan.md) follows the production project's
agentic verification, threat-model, telemetry and PostgreSQL-readiness guides.
The [operating contract](research-tenancy.md) describes identities, quotas,
checkpoint bounds, owner bootstrap and rollback. This work is stacked on PR #152
at `99c2f17ec670a2c9878a69807623e709023780de`, in PR #153.

## Verified native evidence

| Gate | Observed result |
|---|---|
| Individual authentication and identity | Two real PAM browser logins, separate Jupyter servers/kernels/UIDs, individual verified TLS database reads |
| Peer denial | Copied browser routes/tokens, foreign server creation, privileged revoke, peer network and metadata access denied |
| Credentials | No controller credential/socket in kernels; root-controlled, read-only, expiring production projection succeeds; changed values, foreign sources and foreign UIDs fail; no provider request in the synthetic projection test |
| Native quotas | Actual cgroup memory/CPU/PID configuration, PID exhaustion, CPU throttling, and home/scratch ENOSPC; other user continues |
| Editor | Marimo browser route behind the individual's Hub OAuth; peer access denied |
| Sharing | Explicit selected-source grants, stale-version denial and grant revocation; unselected private files absent |
| Recovery | Immutable checkpoint, stopped server, deleted owned home image, verified source hashes and actual recovered kernel result 30 |
| Provision/storage fault | Failed credential projection removes its bundle and retains its charge; missing mount stops only the affected server; remount preserves source |
| Lifetime | Restart adopts the same session/deadline, watchdog expires without Hub, source saves extend idle, idle expiry stops the server |
| Revocation | Target kernels stop, tokens fail and a fresh valid-password login is denied; the other user continues |
| Cleanup | Zero owned containers, networks and home images; native reservations retain charges while concurrency is released |

The native workflow builds the actual shared core image, records its immutable
identity/profile/lock/inventory hashes and uses a dedicated TLS PostgreSQL fixture.
Root operations run only on the owned ephemeral Ubuntu runner. The local fixture
qualifies native PostgreSQL authority and ordinary regressions; macOS is not
represented as the managed server platform. The portable CLI is checked on the
existing Linux amd64/arm64, macOS Intel/Apple Silicon and Windows host matrix.

## Validation and retained identity

[Native workflow 52158783614](https://github.com/qtrpartners/jarvis/actions/runs/52158783614)
passed the complete two-user scenario in 188.671 seconds with zero skips. Both
PostgreSQL 16 and 17 passed 36 focused cases with zero skips, failures or errors.
The final local suite passed **1,072 tests**, with 16 environment-specific skips;
lint, type checks over 120 source files and whitespace checks passed. Host-client
checks cover the existing five-platform matrix; Linux remains the managed server.

The [controlled native receipt](evidence/research/rex006-2026-12-27/native-linux-isolation-recovery.json)
records all required booleans, native session outcomes, source hashes, the recovered
kernel result 30, and zero remaining containers, networks or home images. The
[validation manifest](evidence/research/rex006-2026-12-27/validation.json)
retains test counts, workflow/head revisions and implementation hashes. The
qualified shared core image is
`sha256:c5584cc595c4132b65a143ba6423bda1b49cf81722fc6dc9d3efac6124ffe431`;
its lock and inventory identities are recorded in the receipt. The two-user
fixture uses no cloud provider resource or provider-identity request.

The task-owned local `jarvis-rex006-pg16` fixture was removed after confirming zero
remaining test connections. `singapore-swindler-postgres` and
`dgenerationx-postgres` remain running and healthy. Native runner cleanup is
verified by the receipt; the workflow also removes its owned TLS database.

## Findings and corrections

Verification corrected missing admission row-lock permissions without granting
charge updates; restricted-root subprocess setup; Docker auto-removal that lost
exit states; token/proxy cleanup; per-user DNS and resource-hiding denial
expectations; Windows private-token handling; loop-device autoclear cleanup; and
storage-fault isolation. The native client performs a bounded shell/IOPub readiness
exchange and requires an execution reply plus an explicit completion marker. Activity scans run with the user's effective UID while
real/saved UID remain root, and an independent lease alarm interrupts scans at
the original absolute deadline.

A real governed kernel read detected a JSONB round-trip that reordered approved
column definitions and changed an existing mapping hash. Retaining exact policy
JSON with an equality constraint preserves the approved bytes; the focused
native PostgreSQL test reads the original source successfully. No mapping hash,
grants, quality/cost threshold or source evidence is relaxed to pass this gate.

Production credential projection keeps the ordinary environment-credential
prohibition. An accepted projection must be on the fixed read-only mount, owned
by root, bound to the actual individual UID and deployment scope, match the exact
approved source and credential hashes, name an approved cloud reference/provider,
and remain unexpired. Users receive their own database credentials and no broker
cloud identity. This is configuration provenance; native database identities and
grants remain the data authority, and arbitrary Python is not a DLP boundary.

Controlled CI artifacts contain only synthetic counts, pass/fail facts, source
hashes and immutable runtime identities. Raw Hub/container logs remain private to
the fixture; failure diagnostics select bounded error metadata. No production
traffic trend, provider billing measurement or production RPO/RTO is inferred.

## Release and operating boundary

The existing single-user pilot, canonical checkout, staging credentials/grants,
retained charges and prior acceptance records remain unchanged. No merge or
production/cloud rollout is part of this component qualification. Per-user cloud
IAM, provider storage/network/backup operations and integrated acceptance remain
REX-008. GPU sessions are not exposed by this tenancy policy; releasing a newly
built GPU digest still requires its exact-image accelerator qualification.

Owner approval remains necessary for deployment policy, account provisioning,
source grants, host capacity, backup/retention periods and release promotion.
Registry/Hub database disaster recovery uses the existing PostgreSQL backup/PITR
foundation; source checkpoints do not replace those backups. Supported concurrent
shared-document editing remains P8.7 / REX-007.
