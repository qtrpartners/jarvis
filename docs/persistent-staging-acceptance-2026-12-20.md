# Persistent staging and recovery acceptance — 2026-12-20

Persistent staging services and the isolated recovery drill passed live acceptance
in `qtr-jarvis-stage`. This extends the [P4.2/P4.3 image and batch record](staging-acceptance-2026-12-19.md).
The fixture emits heartbeat messages only; no vendor market data was ingested.
Jupyter is deployed. Marimo remains the separate planned notebook addition.

## Immutable release and persistent services

```text
us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base@sha256:2d9ab91a4882a3d91fd3b9ccee5a93135524edb031d72d19df916a1210068ee3
```

The original signed publication and provenance remain unchanged. Persistent
control, feed, Jupyter, and permanent Cloud Run job `research-job` converged on
that digest with one release record:

```text
stage-dfdfd15aeae0051a100572bd87f5fec6b5ecdb1b-50516208008-2-20261220022925
```

Control and feed use immutable host image `jarvis-host-3a8bb49c0746-202612200025`.
Notebook uses `jarvis-host-d7039b741c23-202612200210`. These replace the superseded
initial host image in the earlier acceptance record. The fixes remove a notebook
disk dependency from other roles, make the persistent mount visible in the host
namespace, keep storage verification read-only under the Compose sandbox, and
resolve fresh candidate configuration from its own storage overlay. The host
build tests real systemd mount/sandbox behavior and a fresh candidate directory.

The full staging Terraform apply imported the existing $250 monthly alert budget
and preserved its amount, credit exclusion, and alert thresholds. It pinned the
initial batch job to the accepted digest. Final Terraform review reported no
infrastructure drift before the subsequent image-only production-reader grant.
All three VMs have private IPs and deletion protection. The notebook is stopped
between use and was stopped before the consistent restore drill.

| Check | Observed result |
| --- | --- |
| Airflow schema | PostgreSQL 16; Airflow 3.3.2 migration head `d2f4e1b3c5a7` |
| Persistent success DAG | `research-job-l7h9v`: succeeded; 360-byte result and one-row completion marker |
| Persistent controlled failure | `research-job-s6b6m`: failed as intended; no result partition; one explicit failure marker in Cloud Logging |
| Remote task logs | Three GCS Airflow task logs independently downloaded and read |
| Full deployment | Health, schema, remote-log and release-evidence gates passed for control, feed, and notebook |
| Permanent batch storage | The accepted image executed the scratch write/read release probe successfully |
| Independent role readback | Same digest across all three VMs and batch; Jupyter HTTP responded; feed connected and emitted alive logs |
| Database backup | Backup `1797729044270` completed successfully after migration and accepted DAG canaries |
| Notebook persistence | Existing 41-byte canary and filesystem UUID survived host replacement before any rewrite |

## Isolated recovery proof

[Recovery run 50624746262](https://github.com/qtrpartners/jarvis/actions/runs/50624746262)
passed using the repository/main/staging-bound recovery OIDC identity. Source
commit: `48f709bef7f326bc80d9b990b981aaaccf518476`. Execution began at
`2026-12-20T12:32:12Z` and finished at `2026-12-20T12:46:51Z`.

| Exercise | Validation |
| --- | --- |
| Cloud SQL PITR | Isolated private clone restored to `2026-12-20T12:27:17Z`, the requested 300-second recovery point. Database and Airflow checks passed in 536 seconds, inside the 7,200-second objective. Migration head matched; restored table counts were `dag=4`, `dag_run=3`. |
| Object version | Wrote two canary versions, restored the first with source/destination generation preconditions, and matched SHA-256 `3b968fa291fc5e99067a388a739e15b27d3f4dad4b08dd1da3a4337b579e925f`. |
| Terraform state | Copied noncurrent generation `1797733688854240` into an isolated prefix, parsed Terraform state version 4 / serial 48 / 94 resources, and deleted the isolated copy. The live state was never overwritten. |
| Notebook volume | Restored a snapshot to a new 200 GB disk and identity-free private VM, mounted ext4 with preserved UUID `8e15c7bb-763d-499e-9a00-12e19463b8a7`, and matched the original canary SHA-256 `df642857cf61577e9cfee9cf8066391ead0474dfbf3ad41016447ea07127dc0c`. |
| Cleanup | All four exercises recorded passing cleanup. Independent GCP readback found no temporary SQL instances, VMs, disks, or snapshots, and no active canary/state-copy object generations. Normal soft-delete retention remains in effect. |

Durable create-only evidence:

```text
gs://qtr-jarvis-stage-backup-793552056690/recovery-drills/20261220t123212z-bab7631c/evidence.json
generation: 1797770812483095
SHA-256: c4bc3093e58907e0e23ff2fda1d65b325e14f62c07de1a080bed66fa0d5cf07b
```

The independently downloaded durable body matches the retained GitHub artifact's
exercise record. The workflow retains its local evidence for 90 days. SQL backup
and restored database contents, notebook checksum/UUID, and resource cleanup were
checked independently of workflow success.

The [first attempt](https://github.com/qtrpartners/jarvis/actions/runs/50571667391)
remains retained as failed evidence. It passed SQL, state, and notebook recovery,
but CLI upload preflight attempted bucket-wide listing and evidence reads outside
the intended IAM policy. [PR #92](https://github.com/qtrpartners/jarvis/pull/92)
replaced those operations with exact Storage API requests, preserving the existing
canary-prefix and append-only evidence permissions. The passing retry also
verified exact-generation cleanup. These are staging fixture measurements, not a
production market-data freshness or production-scale recovery guarantee.

## Next approval gate

P4.4 production release remains unapproved. Production has its own project and
$250 monthly alert budget, a private network, dedicated identities, storage,
read-only promotion state access, and an immutable host-image copy. The reviewed
remaining plan has 44 creates and one update attaching the operations channel to
the existing budget; it preserves the amount, project filter, credit treatment,
and thresholds. It plans private application VMs, a stopped-by-default notebook
with an independent 200 GB data disk, regional one-vCPU Cloud SQL with PITR and
eight backups, and the permanent batch job at the exact digest above.

The release App created [jarvis-live PR #1](https://github.com/qtrpartners/jarvis-live/pull/1),
changing only the production release manifest. Review and merge of the exact
manifest commit and separate protected production approvals remain required.
Follow the [production promotion runbook](production-promotion.md). P4.5 then
requires a live rollback proof with two distinct accepted image digests.
