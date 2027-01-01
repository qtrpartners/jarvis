# Disposable original-host repair candidate

This candidate prepares the next rehearsal. It does not authorize execution,
source integration, registry publication, original-host changes or deployment.
Both production entry gates remain closed. PR173/174's separate source-only
review is [here](maintenance-source-integration-review-2027-01-01.md).

## Exact subject and retained configuration

The application remains Airflow3.3.2/PyArrow26.0.1/ArrowC++26.0.1, source
`b36741c9100ec5fb2f7cc23d29caa75add1e18da`, immutable manifest
`sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d`.
The candidate requires that manifest in the production repository, with config
digest `sha256:a9282aaf8bf4b268e732eba573e703f4ec5fadfe0b59b14f687e3b047aae5415`.
Read-only OCI inspection confirms linux/amd64, user `app`, the retained entrypoint,
no declared automatic volumes and 1,304,107,305 compressed layer bytes. No image
has been pulled or copied by this preparation.

All seven previously inspected Compose hashes matched tracked Git blobs.
Fixtures preserve those exact bytes, including the WebSocket feed and API
bootstrap command; current main's later application model is not substituted.
On each new copy, runtime.env, tag/previous-tag, fstab, Compose and executed
bootstrap bytes/mode/owner are hashed, retained privately and checked again.
Script mismatch or a missing script stops before activation.

## Offline boundary

The native driver requires a positively named helper, exact new disk ID,
sourceDiskId, size, sole helper attachment and exact device alias. It establishes
kernel read-only mode, one unmounted ext4 filesystem, clean state/no journal
recovery, the reviewed filesystem UUID and the exact prior inventory/preimages.
All-role inspection precedes any copy write in the operator runbook.

Unknown cron, SysV, local-generator or user-crontab routes block boot. Package
checksums establish installed-package consistency only, not malware attestation.
Custom SSH host-key/certificate routes block automatic identity rotation.
Staging preserves all ten original unit preimages and leaves them masked,
installs hash-bound task code, disables copied cloud-init, resets copied machine
and SSH host identity, and changes only copied hostname/API routing and task
files. Originals are never attached to the helper. Every failure attempts
unmount and kernel read-only restoration; missing proof forbids detach/boot.

## Activation boundary

After an inhibited first boot and stopped readback, the qualified one-auth
native adapter performs inhibited/prepare/activate/verify for all three roles.
Preparation for every role precedes application activation. A new private
containerd/Docker daemon uses new storage, socket and bounded transient units;
the retained daemons, containers and `/var/lib/docker` remain unused.

Original environment files are preserved, not executed. Explicit new fixture
configuration replaces cloud projects, secret references, logging and data
destinations. All application containers use the exact fixed image and retained
commands. Control uses a new PostgreSQL16 fixture, explicit fixture-only
migration and schema-current readback; feed writes synthetic ticks/Parquet only;
Jupyter mounts only a newly created task directory on the measured data clone.
Existing notebook file contents are neither exported nor used for application
input. The notebook clone retains the expected filesystem UUID/device mapping.

New VM tags bind two task-only egress rules: restricted Google API VIP TCP443
and deny other IPv4 egress. No shared DNS/routes/NAT or operator proxy/trust
change is included. The helper receives isolation before copied data is attached.
Private IPv4-only role NICs and effective firewall rules are checked before
forward mutations. Application Docker networks are internal. No production
database or secret payload access is included in this rehearsal.

Actual container IDs, immutable image/config, command, entrypoint, user,
environment, loopback ports, sole network, capabilities and mounts are read back.
Changed or ambiguous ownership stops forward work. The existing independent
GCE supervisor and persistent observer retain ownership checks and real elapsed
time; server containment timing remains separate from control-call latency.
One owned 120-second probe and one worker SIGKILL exercise forward-only
containment. There is no vulnerable rollback, mutation retry, worker restart,
replacement VM or second native authentication.

## Registry and production boundary

The production digest is absent at preparation. The existing main-only protected
maintenance proposal/promotion path can publish it without booting any host:
one fresh private desired-state proposal, named owner review of its exact commit,
and a protected production review of a `phase=publish` dispatch. The pinned
publisher revalidates signatures, provenance, staging integration/recovery and
destination digest/signature. The deploy phase stays blocked before credentials.
This route needs its own explicit scope in the fresh rehearsal lease; no copy
or dispatch has happened.

Passing copy evidence would qualify boot/inhibition, preserved configuration,
data-copy mounting and application activation against isolated fixtures. It
would not prove current production schema, a fresh original production restore,
live production integrations or patched-image browser support. A production
review still requires fresh schema/backup admission, exact desired state,
qualified original-host adapter/gate review and separate named production
approval. Windows remains held and required; DASH-006 acceptance stays open.

## Local validation

305 selected source tests pass, including 134 new copy-focused cases. Tests use
real inert filesystem trees plus explicit REST/native boundary fixtures; they
cover altered identities/configuration, partial staging failure, dirty
filesystems, failed unmount, firewall drift, changed container mounts/ports and
single-use mutation records. These are local contract/fault tests, not live GCP
evidence. Ruff check and format pass. Full exact-head CI is required before a
lease may start.
