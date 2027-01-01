# Locked research profiles and managed compute

REX-003 adds a provider/profile/architecture identity to the existing shared
runtime, research request and run manifest. Existing accepted notebook releases
remain unchanged. Both mandatory five-day pilots and their observer jobs were
withdrawn on December 28; technical and owner acceptance remain required. Integrated P8/provider acceptance is
tracked separately from these component engineering checks.

The [2026-12-27 qualification record](research-profiles-qualification-2026-12-27.md)
retains the four exact GCP staging digests, numerical results, native lifecycles,
SBOMs, signed provenance, immutable charges and cleanup.

## Profiles and supported targets

| Profile | Capability added to the existing runtime | Allocation |
|---|---|---|
| `core` | Existing database, Polars/NumPy/Arrow, Jupyter, Marimo and provider runtime | small, medium, large-memory |
| `quant` | Statsmodels regression and existing SciPy | CPU classes |
| `ml` | Quant plus scikit-learn | CPU classes |
| `gpu` | ML plus CuPy and frozen CUDA 12 user-space components | GCP Linux amd64, one NVIDIA L4, `gpu-l4` |

One resolver-generated `uv.lock` controls all variants. Provider extras remain
separate from profiles. The host CLI does not require the runtime or GPU extra.
CPU recipes retain Linux amd64/arm64 capability; exact qualified images and native
OS/architecture claims are recorded in acceptance evidence and P10, not inferred
from dependency resolution. AWS/Azure CPU image contracts do not qualify their
native managed-compute lifecycles. GPU v1 deliberately rejects AWS, Azure and arm64.

The platform/runtime owner maintains the policy in `jobs/common/profiles.py`.
Support is limited to an exact reviewed image digest and inventory. Any lock,
profile, hardware or driver change requires qualification before promotion; this
is not a promise to support moving package versions. Quant/ML dependency versions
are determined by the committed lock, never installed at editor startup.

[Cloud Run GPU jobs](https://docs.cloud.google.com/run/docs/configuring/jobs/gpu)
provides the L4 backend with at least 4 CPU and 16 GiB. The
[CuPy component-wheel installation contract](https://docs.cupy.dev/en/v14.3.0/install.html)
explains the frozen `[ctk]` user-space dependencies; the attached host driver must
still be compatible. Runtime qualification checks actual hardware, driver and CUDA
results; a CPU result is not accelerator evidence.

## Build, identify and publish

```sh
ctl build --cloud gcp --profile quant --platform linux/amd64
```

`docker/Dockerfile` is a multi-stage controlled recipe. Its final image excludes
compilers, retains Git for committed research source verification, runs as UID
50000, and keeps source, dependencies and
`/app/runtime-profile.json` root-owned. The descriptor binds profile, provider,
architecture, policy hash, lock hash and the exact installed distribution inventory.
Entrypoint validation rejects drift. Developer packages are not part of that image.
Generated project CI uses a disposable
root-owned development overlay: frozen tools plus the selected provider/profile extras,
with a freshly baked descriptor for that overlay. Its mutated container is test-only;
publish and qualify the original immutable runtime digest.

Use the protected `staging publication` workflow's `profile` input to build, scan,
smoke, sign and attest each GCP profile. Retain each exact digest, descriptor,
SBOM and provenance; promote that digest without rebuilding. CPU and GPU digests
are separate artifacts in the same release family. Standard CPU release probing
requires `RP_RUNTIME_PROFILE` (default `core`) to agree with the image; GPU images
require the dedicated managed-compute qualification path and cannot pass that CPU
release probe. PR profile CI covers the three
CPU profiles for all providers and GCP GPU build/import contracts. Only a native
GPU execution can close the CUDA runtime gate.

A research project image inherits the selected base image and descriptor:

```sh
ctl research build ./study --base-image '<approved-image>@sha256:<digest>' --tag study:review
ctl research run ./study --image '<project-image>@sha256:<digest>' --date 2026-12-20
```

The builder retains the descriptor in `.research/build.json`; submission pins it
into the request and manifest. For a reviewed remote build, provide its descriptor
with `--profile-identity runtime-profile.json`. A GPU request also needs
`--resource gpu-l4`. The worker rejects another inventory, profile, architecture,
lock or mismatched accelerator allocation before evaluating research code.
Legacy unprofiled receipts remain readable; they cannot launch GPU work or bypass
a profiled worker's identity requirement. Notebook preparation inside a profiled
image binds that image's descriptor automatically.

GCP target selection requires the reviewed non-secret `RP_RESEARCH_PROFILE_TARGETS`
JSON mapping, for example `{"core":"research-core","quant":"research-quant",
"ml":"research-ml","gpu":"research-gpu"}`. Unknown or unmapped targets fail.
The backend verifies the deployed digest, CPU/memory and L4 allocation rather than
trusting execution overrides to change the machine.

## Admission and lifecycle

The [performance plan](performance-efficiency-project-plan.md), PERF-005/007/008/009,
adds measured sweep bounds, placement/sizing/thread advice, opt-in warm execution
and native benchmark evidence over these profiles. Preserve existing approved
targets, quotas, immutable charges and hardware support limits. Account for idle
warm capacity and aggregate sweep exposure; neither feature grants extra quota
or makes an unsupported accelerator/provider combination qualified.

Existing CPU limits and retained daily charges remain in force. Opt in to managed
admission with `managed: true` in `RP_RESOURCE_CONFIG`. Existing initialized
ledgers need no new tables or runtime grants. The additional managed policy hash
uses a distinct `<environment>:managed` key in `resource_scope`; it is checked
under the same environment row lock as CPU admission. Existing attempts, policy
keys and daily charges are preserved. Runtime writers retain their current scoped
DML permissions and receive no DDL, DELETE or quota-refund permission.

An existing single-environment `resource_scope` CHECK may reject the metadata key.
Before enabling managed admission, the database owner must review and apply
[`scripts/migrate_managed_scope.py`](../scripts/migrate_managed_scope.py) to allow
exactly that environment and its `:managed` key. The bounded transactional helper
rejects unknown constraints, preserves the attempt-table CHECK and all charges,
and is idempotent. It neither permits another environment nor grants worker DDL.
Do not delete the managed key or tighten its CHECK after accepting managed
reservations: retain the policy identity for receipt recovery and rollback.

Verify actual runtime grants before qualification. Older deployments may have
whole-table UPDATE on `resource_attempt`. The separately approved
`--harden-runtime-role` operation removes UPDATE from immutable reservation fields
and retains SELECT, INSERT and UPDATE(status). It preserves every charge, leaves
other roles untouched, and rejects administrative/owning roles or inherited grants
that would still permit refunds. A schema-only migration does not authorize this
grant change.

The versioned `jobs/common/managed-compute.v1.json` owns GPU geometry and managed
quotas for both Python admission and Terraform; its full hash includes sizing,
timeouts and concurrency so those changes cannot reuse an old policy key.
Managed policy limits one active GPU, 3,600 reserved GPU-seconds per UTC day, two
active attempts per owner and 172,800 reserved CPU-seconds per owner/day. Existing
8 CPU/32 GiB aggregate and daily CPU/memory limits apply across CPU and GPU work.
The `gpu-l4` class reserves 4 CPU/16 GiB for 900 seconds plus 30 seconds termination
grace. Failures, cancellations, retries and short successes retain full charges;
completion releases concurrency only. Receipt replay accepts accelerator and
interactive terminal outcomes only with the exact managed policy revision, and
restores its policy key atomically without refunding CPU/memory/GPU charges.
Ledger loss, missing ledger schema or
policy drift denies execution. Review/migrate policy changes explicitly.

For a bounded editor on the Linux host that owns its workspace and private files:

```sh
ctl research session /owned/workspace --image '<image>@sha256:<digest>' \
  --profile-identity runtime-profile.json --resource small --ttl 1800 --idle 600
```

Use the existing authenticated SSH/IAP path to reach the host's loopback port.
The CLI requires governed analysis identity and managed admission, attributes the
reservation to that principal/project, verifies the image descriptor, and launches
a read-only, capability-dropped container with native CPU/memory/PID limits. GPU
sessions require an explicitly provisioned GCP L4 Docker host with NVIDIA device
support; this command does not create a VM or claim that such a host was qualified.
Per-user provisioning/isolation remains REX-006; admission is for trusted platform
code and is not a sandbox against a hostile host owner.

The interactive supervisor stops the entire process group at idle timeout or
absolute TTL. Activity means a maintained source save or at least 20% of one core
in the current observation interval; browser pings and accumulated background
timer noise do not renew it. A kernel waiting on I/O may therefore be classified
idle. Busy work cannot extend the absolute deadline. Source survives on the owned
workspace mount. Ctrl+C removes the CLI-owned container; a disconnected client
cannot extend the in-container deadline. No restart policy silently recreates it.
Existing hosts remain infrastructure-owned and can still incur their own charges;
ending a container does not claim to stop an unrelated VM.

## Native allocation and qualification

`terraform/managed/gcp` provisions digest-bound CPU/high-memory/L4 Cloud Run Jobs
with private VPC access, explicit execution identity, zero retries and native
execution deadlines. GPU jobs use non-zonal redundancy and a 930-second timeout.
Jobs scale to zero at completion; Terraform owns their definitions and IAM.
The module consumes existing approved network, shared PostgreSQL and storage
boundaries. It never changes the accepted notebook deployment.

Its explicit `synthetic_qualification` switch runs the owned temporary SQLite
fixture instead of a user workload and is forbidden for production. This checks
the generated committed Git project, identical designated results through Jupyter,
Marimo and preview, and a separately supervised research worker, including actual
CUDA for GPU. An outer reservation uses the actual shared cloud PostgreSQL ledger;
the inner owned synthetic database and local admission remain explicitly separate.
Native cgroup observations are retained. Cloud Run may reserve platform CPU or hide
cgroups, so authenticated readback of the exact execution's requested resources is
also required; visible CPU must be between 90% and 100% of the requested class,
and visible memory must match exactly. A measured quota is never rewritten as
the requested class.
Temporary local sources/artifacts are removed after manifest/result verification.
This fixture qualifies shared admission networking/TLS, not production market-source
grants or a real market publication. PostgreSQL contention/replay tests and existing
provider boundaries retain their own evidence.

Stop on wrong allocation, missing provenance, divergent values, failed cleanup or
budget overrun. Keep the previous accepted CPU image/configuration and the frozen
JPR-030 pilot subject. Roll back the profile target to its reviewed prior digest;
never lower or delete existing admission charges during rollback.
