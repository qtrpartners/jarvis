# REX-007 verification plan

Authority: P8.7 and required research-delivery item 18. Base: PR #153,
`d57e748abd027be932ef2177f42fffda724ae2eb`. Risk: material authorization,
concurrent source integrity and recovery. Use the production-project-template
verification-loop, threat-model, telemetry and PostgreSQL readiness guides.

Implementation: Codex under Josh's task authorization. Review artifact:
[PR #154](https://github.com/qtrpartners/jarvis/pull/154). Human review and any
deployment approval remain pending. The merged baseline also includes main's
Airflow 3.4 update (`87e7ba5`); qualify the actual frozen candidate image.

Trust the protected schema owner, Linux controller/Docker host and locked image.
Treat all participants, document contents, HTTP parameters and WebSocket payloads
as untrusted. A grant authorizes the whole selected notebook; it provides no
private-user execution, cross-document access or per-cell authorship guarantee.
Audit connections and snapshot requesters through their native identities, and
label platform checkpoints explicitly. Already downloaded copies cannot be
recalled. Provider IAM, regional storage/backups and production rollout are not
established by this component fixture.

Use maintained Jupyter collaboration on a dedicated collaboration account/server
for one approved notebook. Preserve every private workspace boundary. Shared
editing receives no private-user database/cloud credentials and has no executable
kernel, terminal, Marimo or proxy surface; approved immutable snapshots can be
executed in an individual's private
workspace. Marimo collaboration is not exposed. Ordinary shared-filesystem writes
do not qualify. Per-user cloud IAM/provider rollout remains REX-008.

| Blocking gate | Required proof |
|---|---|
| Explicit authorization | Native owner-approved document and participant grants; fresh individual Hub identity; ungranted, disabled, foreign-document and token/username spoof denied |
| Concurrent editing | Two real browser sessions edit the same maintained CRDT-backed notebook and converge to the same saved source; attributed identities/presence remain individual |
| Reconnect | Interrupt one browser's transport, edit in both, reconnect and verify convergence and a consistent saved file without silent overwrite |
| Revocation | Revoke one editor while connected: close its live connection, reject subsequent updates/reconnect and fresh HTTP access; the other editor continues |
| Private isolation | No private home/source/scratch/credential mounts, no notebook execution/terminal/proxy or alternate file path, no peer or metadata network access |
| Save/audit | Authoritative bounded snapshot with source hashes and native actor/session/generation audit, immutable approved database retention; no unrestricted logs or credentials |
| Recovery | Stop the room, restore an approved snapshot into a new generation, reject stale connections/updates, reopen in both browsers and verify the exact saved source; execute the restored source separately under a private identity |
| Operations | Reuse locked image, private UID/filesystem/network, admission, quota and watchdog primitives; retain charges; restart/failure cleanup and authority denial; original tenancy regressions pass |

Qualify in task-owned synthetic PostgreSQL/Linux fixtures and browser sessions.
No production migration, cloud resource, merge or frozen-pilot mutation is included.
Stop on unresolved cross-user access, private-environment exposure, unauthorized
edit, stale-source resurrection, divergent save or recovery mismatch. Final gates
are focused PostgreSQL 16/17 and real-browser/native-Linux tests, appropriate full
regressions, current-source hashes and CI. Retain controlled aggregate facts and
hashes, never prompts, transcripts, arbitrary notebook output or raw diagnostic
logs. Operator deployment, capacity and regional backup acceptance remain separate.
