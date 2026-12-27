# REX-006 verification plan

Authority: P8.6 and research-delivery item 17. Base: PR #152, commit
`99c2f17ec670a2c9878a69807623e709023780de`. Implementation owner: platform
maintainer; identity/storage policy and deployment approval remain owner decisions.
Risk class: material authorization, process/storage isolation and recovery.

Use JupyterHub's individual authentication, scoped OAuth and per-user server
contract with a constrained DockerSpawner. The existing single-user Compose pilot
is unchanged. Linux is the managed server platform; browser/host CLI support does
not claim a native Windows/macOS server daemon.

| Blocking gate | Evidence |
|---|---|
| Two individually authenticated users | Real Hub login and real notebook kernels; own access works, copied routes/tokens and foreign server/API/files/processes/credentials fail |
| Independent workload identity and home | Owner registry binds stable subject, unique native UID, individual approved database policy and immutable image/profile; no shared home/socket/host metadata credential path |
| Native quotas | CPU/memory/PID cgroups, private scratch tmpfs, dedicated size-bounded home filesystem, transactionally admitted owner-attributed session with retained charge |
| Lifetime and revocation | Native deadlines, independent trusted watchdog/controller, no client heartbeat renewal, idle/absolute stop, restart reconciliation; revoke stops kernels and denies fresh login/spawn/access |
| Explicit sharing | Default deny; named owner-approved read/write grants, immutable source transfer and auditable version updates rather than concurrent ordinary shared notebook writes |
| Recovery | Verified immutable source checkpoint, stopped server and simulated home loss, isolated restore with source hashes and actual kernel execution; tamper/foreign/nonempty/path escape denied |
| Operations | Controller/owner versus user authority, bounded statements, failure cleanup, unavailable authority denial, audit without credentials or unrestricted output, no baseline mutation |

Bounded local/CI qualification uses only task-owned Linux fixtures, synthetic
users, PostgreSQL and disposable filesystems/containers. No paid provider workload,
cloud account/production mutation, pilot upgrade, merge or deployment is authorized
by these fixtures. Native provider IAM/storage and expanded integrated acceptance
remain REX-008. Per-user cloud identity must be explicitly provisioned in its
provider rollout; no shared VM metadata fallback is permitted.

JupyterHub/DockerSpawner provide the maintained authentication and server OAuth
boundary. Trusted controller storage provisioning may mount only its approved
private root. Users receive neither Docker control nor host mounts. Shared kernels
and real-time editing remain REX-007. Stop on unresolved cross-user access,
identity ambiguity, quota bypass, unsafe restore or recovery mismatch. Complete
focused native tests, full regressions and current-revision CI before closeout.

Template guides used: agentic verification loop, threat model, telemetry review
and PostgreSQL production readiness. Changes in each pass must add new evidence;
repeat broad tests only after material changes or failures. Retain controlled
hashes/counts and synthetic artifacts, never secrets or prospective artifacts.
