# REX-007 qualification — 2026-12-27

Status: P8.7 / REX-007 is qualified at the managed Linux component boundary.
This record covers synthetic users and component engineering; production/provider
rollout and integrated acceptance remain separate.

The [verification plan](research-collaboration-plan.md) applies the production
project template's verification loop, threat model, telemetry and PostgreSQL
readiness guidance. [PR #154](https://github.com/qtrpartners/jarvis/pull/154)
implements the [operating contract](research-collaboration.md) on merged main,
including its Airflow 3.4 baseline.

## Acceptance scope

Maintained Jupyter collaboration runs on a dedicated account/server for each
owner-approved notebook. Two individuals use their own Hub identities; the room
has its own UID, bounded home/scratch, isolated network, locked image and native
admission ledger. Shared editing has no execution surface or individual database
credentials. Reviewed snapshots execute under the user's private identity.
Marimo remains an individually authenticated private editor; shared Marimo is not
exposed. The frozen single-user pilot is unchanged.

## Verified gates

| Gate | Observed result |
|---|---|
| Individual authority | Two actual PAM browser logins, explicit owner grant, ungranted user denied, both native connection identities audited |
| Concurrent edits | Both real browser clients edit one maintained CRDT notebook and converge to identical source |
| Offline/reconnect | Two actual room WebSockets close, offline and online edits remain separate, reconnect merges both without overwrite |
| Save | Authoritative live-model barrier and canonical saved source agree; immutable source hash retained |
| Hub restart | The same native session and original absolute deadline are adopted; both browsers resume and converge |
| Edit-only isolation | Execution/session/terminal, alternate contents/state, private snapshot control and proxy/Marimo paths denied; private homes and credentials absent |
| Network | Document UID denied direct database, metadata and private-peer network access |
| Revocation | Connected editor's sockets close, fresh HTTP/download/reconnect denied, owner continues |
| Restore | New generation rejects stale file/session identity; both browsers recover exact original saved source and snapshot bytes |
| Private execution | Restored source executes with result assertion 42 in the owner's private kernel; peer denied |
| Operations | Periodic checkpoints do not defeat idle shutdown; finished native reservations retain original charges |
| Cleanup | Zero owned containers, networks and home images; no cleanup errors |

## Validation and retained identity

[Native workflow 52179777248](https://github.com/qtrpartners/jarvis/actions/runs/52179777248)
passed the complete browser scenario in 87.870 seconds with no skips,
failures or errors. PostgreSQL 16 and 17 each passed all 26 focused cases, likewise
with no skips, failures or errors. The maintained runtime uses the actual frozen
Airflow 3.4 shared core build.

The [controlled native receipt](evidence/research/rex007-2026-12-27/native-linux-collaboration-recovery.json)
records the gates, canonical source hash, session outcomes, native runtime profile,
lock/inventory identities and cleanup. The [validation manifest](evidence/research/rex007-2026-12-27/validation.json)
records counts and implementation hashes. Qualification head is
`c98161408a1aa085dbbd8df659186ac4fcb58b66`; the PR merge revision built by CI is
`1ea4c7cc25f3cd0f036812d6445d3408644ea815`. The qualified image is
`sha256:f5dc15d204342db555dc47d8289a208f5605c494cdd45a67665cfd28249fd110`.
Later documentation-only commits do not change those implementation hashes; current-head CI remains required before merge.

The local regression passed 1,098 tests, with 17 environment-specific skips, in
224.641 seconds. Ruff passed, and mypy passed over 128 source files. Local native
PostgreSQL and actual maintained RTC protocol probes supplement the Linux browser
qualification; macOS is not represented as the managed collaboration platform.

The task-owned local PostgreSQL fixture is removed. The two pre-existing
PostgreSQL containers remain running and healthy. No cloud resource, production
migration, provider-identity request or deployment was introduced by this task.

## Findings and boundaries

Native verification corrected ordinary-user authentication during bot startup,
entrypoint/module controller identity, upstream leading-slash contents paths,
authoritative snapshot dispatch and canonical disk/CRDT comparison. Maintained
clients relay peers' awareness; foreign relays are ignored while identities remain
bound to the authenticated sender. Snapshot checks no longer rewrite unchanged
source and thereby manufacture idle activity. The native harness closes actual
browser WebSockets, selects the maintained No Kernel action and acknowledges only
the known planned-Hub-restart notice after checking native session adoption.
Failed intermediate runs remain unqualified.

Fresh native grants guard HTTP, accepted/queued updates and active connections;
authority failure closes access. Restore retains an undo snapshot, blocks the old
generation, stops its server and rotates source plus CRDT/file-ID/session stores.
Failed restore remains blocked until an explicit recovery retry. Retained immutable
snapshots reuse publication expiry, legal holds, purge and recovery controls.

A document grant covers the whole notebook. Connection/snapshot audit does not
prove per-cell authorship; already downloaded copies cannot be recalled. Browser
TLS/OIDC registration, host capacity, regional storage and backup operations,
provider IAM and integrated production acceptance remain REX-008 gates. Registry
recovery still depends on the existing PostgreSQL backup/PITR foundation.

Human review, merge and deployment promotion remain separate from this component
qualification. No production RPO/RTO or provider billing measurement is inferred.
