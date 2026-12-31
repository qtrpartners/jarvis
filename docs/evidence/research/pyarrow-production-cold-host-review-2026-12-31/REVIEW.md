# Cold-host production repair review

Decision: **NO-GO for deployment using the current helper.** Source and metadata
review are complete. Actual stopped boot filesystems remain uninspected; this
review does not claim that a safe administrative boot or repair is established.
Production remains under the existing stopped-workload/manual-invocation freeze.

## Accepted subject and current boundary

[Staging and physical recovery qualified the exact maintenance image](https://github.com/qtrpartners/jarvis/blob/9c68a807894ecf085bb09937c174acf137dc2b24/docs/evidence/research/pyarrow-maintenance-recovery-only-execution-2026-12-31/README.md):
Airflow 3.3.2, PyArrow/Arrow C++ 26.0.1, source
`b36741c9100ec5fb2f7cc23d29caa75add1e18da`, tree
`55a9961ae1444d92b07d6fc8c0d3227e64458ae8`, image
`us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base@sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d`.
Integration 52905697927 and recovery 52973016601 share harness 930e523. All five
restore exercises/four workflow cleanups pass, SQL RTO 664 seconds, and manual
independent cleanup 204.221 seconds; the automatic observer failure remains explicit.
These results do not repair production or qualify the newer dashboard/Airflow 3.4.

[Read-only metadata](PREPARATION.json) verifies the same three production VMs
TERMINATED, deletion-protected and private; zero active batch executions; and the
unchanged vulnerable batch baseline. Boot disks are standard persistent disks of
30/30/200 GiB. The notebook's separate 200 GiB data disk remains attached and is
outside the proposed copy/read scope. Original boot/data disks have not been
detached, modified or read for contents. No production VM has been started.
No instance/project startup-script metadata keys are present. Existing IAP SSH
rule/quota checks pass; no IAM, firewall, billing or Terraform changes were made.
A successful backup metadata record ends 08:49:05Z December 31; backup contents
were not read and this is not a fresh production restore/compatibility proof.

## Blocking findings

1. **Cold start is unsafe in the current helper.** The trusted
   [deploy function starts the notebook](https://github.com/qtrpartners/jarvis/blob/930e52366ae4a17515d07bbf91c2f188c06c8fc3/scripts/gcp_promotion_deploy.py#L211)
   before setting up SSH to control/feed. Those hosts are stopped. A normal boot
   followed by a service-stop command leaves an interval for old code to run.
2. **Role fallback can reintroduce the vulnerable release.** Frozen
   [`_rollback_or_stop`](https://github.com/qtrpartners/jarvis/blob/b36741c9100ec5fb2f7cc23d29caa75add1e18da/ctl/commands/deploy.py#L487)
   selects the previous release when available. It does not reject this repair's
   vulnerable prior digest. The preceding transaction creates that prior target.
3. **Batch fallback has the same problem.** The frozen
   [outer exception handler restores the prior batch image](https://github.com/qtrpartners/jarvis/blob/b36741c9100ec5fb2f7cc23d29caa75add1e18da/ctl/commands/deploy.py#L779).
   Fixing role fallback alone is insufficient.
4. **Existing cleanup is too narrow for cold-host repair.** Its
   [notebook cleanup](https://github.com/qtrpartners/jarvis/blob/930e52366ae4a17515d07bbf91c2f188c06c8fc3/scripts/gcp_promotion_deploy.py#L321)
   does not establish recontainment of all three roles and any owned release-probe
   execution after partial failure.
5. **Actual boot/restart state is unknown.** The reference
   [Compose supervisor has boot enablement/restart behavior](https://github.com/qtrpartners/jarvis/blob/930e52366ae4a17515d07bbf91c2f188c06c8fc3/packer/gcp/files/jarvis-compose%40.service#L18),
   and legacy Compose includes Docker restart policies. Installed files, drop-ins,
   container state, data roots and volume mappings may differ from repository
   defaults. Source observation is not a readback of a stopped disk.

Docker can restart containers when its daemon restarts; masking only the Compose
unit does not address daemon-managed state. Preserve data while addressing both
layers. [Docker restart policy documentation](https://docs.docker.com/engine/containers/start-containers-automatically/).
Also inspect containerd state: changing Docker `data-root` alone does not relocate
containerd image-store data. [Docker data-directory documentation](https://docs.docker.com/engine/daemon/).
The [finding index](SOURCE-FINDINGS.json) preserves exact source revisions.

## Required forward-repair gates

| Gate | Required result before progression | Current result |
|---|---|---|
| Source/metadata review | Exact subject, current stopped identities, startup/fallback risks | Complete; existing deploy path rejected |
| Cold configuration inspection | Actual unit/mask/drop-in, daemon/restart and release-reference evidence from inert copies | Prepared; separate authority pending |
| Exact offline repair change set | Before/after file hashes, private config/data preservation, supported daemon/storage isolation, no old-container autostart | Blocked on inspection; no write commands authorized |
| Failure-path implementation | No vulnerable role or batch rollback, owned-probe cancellation, all-role stopped/zero-active readback | Required source change/review and applicable CI; not implemented by this review |
| Production release review | Exact private desired-state commit, signed digest, backup/schema compatibility, approved window and resource lease | Not requested/approved |
| Protected execution/verification | Separate named production gate, fixed digest and versions on every role/batch, health/log/synthetic checks and observed disposition | Not performed |

Do not edit Docker's internal metadata as an assumed repair, delete its data
directory, discard named volumes, or infer data safety from a stopped container.
The next change set must account for actual Docker/containerd storage and all
persistent mounts. An administrative boot requires proven suppression of every
identified old application startup path before the first original-host start.
Offline systemd operations address a chosen root filesystem, but masking does not
overwrite an existing locally defined unit file. Choose and verify the exact
instance/template masks against the observed layout, with a reviewed preservation
transaction before any writes. [systemctl semantics](https://www.freedesktop.org/software/systemd/man/latest/systemctl.html).
Unknown custom units, data roots, links, filesystem errors or startup paths keep
the gate closed; request focused inspection rather than guessing.

The frozen maintenance release has **no approved non-vulnerable production rollback
target**. Failure must keep affected services stopped and prevent further batch
submission. Recover only through an explicitly reviewed forward repair or tested,
schema-compatible, non-vulnerable target. No role or batch may revert to the old
digest as a cleanup step. Reconcile any reviewed infrastructure/state changes
before lifting the infrastructure-apply freeze; no broad current-main rollout.

Do not infer schema compatibility merely from unchanged Airflow 3.3.2. Require the
actual schema revision, compatibility preflight and verified pre-change backup/PITR
reference before any migration/write. A no-migration repair must be explicit;
otherwise retain the migration contract. Stage RTO 664 seconds is not automatically
representative of production data. Retain the policy's representative measured
restore plus 30 minutes, or provisional 2h30m recovery reserve, when fixing the future
production window and latest abort time. Include at least 30 minutes operator
observation. No notice, soak, window or deadline exception is silently granted.

## Proposed next operation: clone-only inspection

This is a **manual diagnostic operation**, not a production deployment approval.
It needs explicit release-manager/operator delegation, shortened-notice approval,
production boot-copy/config-read authority and a bounded cost lease. The earlier
staging starts are consumed and grant none of this authority. Existing release
gates remain required for later repair/copy/deployment.

One phase in qtr-jarvis-prod/us-central1-a: create three same-zone standard disk
clones of only the 30/30/200 GiB boot disks; create one clean, pinned Debian 12 x86
n1-standard-1 helper with 20 GiB boot disk, no service account/scopes or public IP.
Boot and verify the stock helper **with no production clones attached**. Then
attach only the verified new clones read-only. Never boot a clone, chroot into it,
execute its binaries, start Docker or start/attach/detach an original production VM
or disk. No snapshots, app deployment, database access or migration is included.
[GCP documents same-zone independent clones](https://docs.cloud.google.com/compute/docs/disks/clone-duplicate-disks).

The copies contain whole boot filesystems and may contain private production data
or credentials. Keep them encrypted/private in the same project. The scoped
[collector](operator/guest_inspector.py) reads only boot/unit/daemon restart config,
non-secret release-reference files and mount-type fingerprints. It does not open
runtime environment/secret files, notebooks, databases or backup contents. It
exports hashes, enumerated flags and digest metadata, not raw commands, paths,
environment values or secrets. Some allowlisted configuration may contain sensitive
directives in memory; it is not exported. Mount ext4 copies with kernel read-only
state and `ro,noload,nodev,nosuid,noexec`; no journal replay, filesystem repair or
on-disk write. [Filesystem mount semantics](https://man7.org/linux/man-pages/man5/ext4.5.html).
An unsupported filesystem is a stop, not permission to broaden access.

The [guard library](operator/inspection_controls.py) checks exact plan/code hashes,
explicit owner authority, fresh source metadata, absent new names, one-use intents,
clone source IDs, clean initial boot, private identity-free helper, RO attachments
and cleanup IDs. It is not an automatic cloud executor; the frozen manual
[operator sequence](OPERATOR.md) is the proposed execution method. Live SSH/mount
and disk contents are not yet qualified. 53 offline tests and Ruff pass.

Resource creation is allowed **15:00–16:00Z December 31 (10–11 a.m. Indianapolis)**,
inside the normal 15:00–18:00Z window. Stop new creation after 15 minutes from phase
begin, no automatic retry/second phase. Helper has a 60-minute provider DELETE
timer and restart disabled. Reserve 30 minutes for cleanup, then repeated absence
observations for at least 180 seconds, with completion by 18:00Z. Recheck original
VMs remain stopped and the batch remains idle throughout. Required read uncertainty
blocks completion and new work; retain diagnostics privately and notify the owner.
[Provider runtime limit semantics](https://docs.cloud.google.com/compute/docs/instances/limit-vm-runtime).

**RO clone disks cannot auto-delete with the helper.** Explicitly delete each new
clone after helper deletion, verifying its immutable ID/source ID and no users.
The provider timer bounds the helper VM/boot disk only; clone storage continues
until verified cleanup. Do not label a delete request or an API failure as absence.
[GCP auto-delete restriction](https://docs.cloud.google.com/compute/docs/disks/modify-persistent-disk).

[Exact plan/binding](INSPECTION-PLAN.json),
[false-by-default approval template](OWNER-APPROVAL-TEMPLATE.json), and the local
private canonical plan checksum identify this one proposed phase. Nothing has
started and no original disk contents have been read.

## Proposed cost and policy boundary

Request **USD 1 additional inspection allocation**, increasing the cumulative
maintenance ceiling **USD 5→6**. [Model](COST-MODEL.json): new USD 0.745616680;
combined reserved/modelled USD 5.714974165 including prior maintenance attempts and
retention. Three hours of 280 GiB disk storage use the SSD-rate ceiling despite
standard disks; VM allowance USD 0.10/hour for three hours plus USD 0.25 for network,
logs and evidence. No free credits, discounts, extra paid runner or billing-plan
change. Preexisting production and prior qualification retention charges remain
in their original baseline/reservations. VM allowance is a conservative planning
input, not a retrieved SKU quote; recheck it before acquisition and hold if insufficient.
[Current disk rates](https://cloud.google.com/compute/disks-image-pricing),
[provider VM pricing](https://cloud.google.com/products/compute/pricing).

This proposal deliberately requires explicit shortened notice for a same-day
diagnostic phase under the [release policy](https://github.com/qtrpartners/jarvis/blob/930e52366ae4a17515d07bbf91c2f188c06c8fc3/docs/release-policy.md).
It does not waive exact-commit private-manifest review, protected production
approval, compatibility/backup checks, required CI or future repair rehearsal.
No IAM/project firewall edit, original disk modification, production boot, image
copy, private proposal/merge, deadline extension or security/DASH-006 acceptance
is granted by this document. Windows remains held and required. Keep the security
finding open and all original production VMs stopped until separate repair approval.
