# REX-003 profile and managed-compute qualification — 2026-12-27

Owner amendment — December 28: [both mandatory five-day pilots withdrawn](pilot-requirement-removal-2026-12-28.md).
Their observation/review schedules and pilot-dependent handoff watcher are cancelled.
Technical gates, retention and normal owner acceptance remain. References below
to the frozen schedule/day count describe the historical checkpoint and are superseded.


P8.3 / REX-003 is implemented and qualified for GCP staging component engineering.
The exact image identities, source, lock, package inventories, results, signed build provenance,
resource observations and admission receipts are retained in
[`summary.json`](evidence/research/rex003-2026-12-27/summary.json).
Platform/runtime maintenance owns these profiles; support lasts only for a reviewed
immutable digest and inventory. Requalify changes to dependencies, hardware or drivers.

This is owned synthetic-database evidence in `qtr-jarvis-stage/us-central1`, with
actual shared PostgreSQL admission over verified TLS. It does not accept a real
market-data source, integrated P8 workflow, AWS/Azure native managed compute,
production rollout or independent operational review. JPR-030's accepted image,
configuration and pilot schedule remain frozen.

## Outcome and identity

All four profiles were built from runtime source
`4c28646e65b855d0d95d04fa11cdf82fc42dbbef` and the same `uv.lock`/multi-stage recipe.
Later migration tests and documentation do not alter runtime inputs. These are
temporary qualification images; deployment requires protected publication and
qualification of the resulting release digest. Each nonroot
image has a root-owned provider/profile/architecture/lock/inventory descriptor;
requests and manifests bind it to the immutable image. Git remains available for
the maintained source contract; runtime compilers and development overlays are excluded.

| Profile / native class | Requested CPU / GiB | Designated result |
|---|---|---|
| core / small | 1 / 2 | sum of squares 204; database mean 11.5, instrument count 2 |
| quant / medium | 2 / 8 | same values plus regression slope approximately 2 |
| ml / large-memory | 8 / 32 | same values plus prediction approximately 21 |
| gpu / gpu-l4 | 4 / 16 + one NVIDIA L4 | same values plus actual CUDA sum of squares 204 |

Each functional execution starts from `ctl research init`, commits the maintained
project, verifies saved source, runs Jupyter and Marimo, previews, prepares and
executes detached supervised batch. The notebook and batch metrics agree;
reconstructed result bytes match the manifest SHA-256. The GPU path checks exactly
one L4 and runs CuPy on it, with CUDA driver API 13000 and locked CUDA 12 components.
No CPU substitution qualifies the GPU result.

Exact execution images, requested resource limits, L4 selector, retry count zero
and provider deadlines are independently read back. Application cgroup readings
are preserved as measured: Cloud Run reserves some CPU, so the fixture accepts an
observed quota between 90% and 100% of the requested class; visible memory must
match exactly. A hidden cgroup is recorded as unavailable. Provider configuration
and cgroup measurements are different evidence, never substituted for each other.

## Admission, shutdown and integrity

The original environment row remains the shared serialization lock. The CPU
catalog revision and `stage:managed` revision are both checked. Limits retain the
existing global CPU/memory ceilings and add one concurrent GPU, two concurrent
attempts per owner, owner CPU limits and 3,600 reserved GPU-seconds per UTC day.
Attribution is `cost_project=rex003`, `cost_owner=qualification`.

Native tests cover high-memory idle shutdown, GPU idle shutdown, GPU absolute TTL
under CPU activity and cancellation after confirmed admission. Idle and TTL exit
124; cancellation exits 143. Native retries remain zero. Every reservation retains
its full original timeout plus grace charge after completion, cancellation or early
shutdown. The eight attempts retain 137,760 CPU-seconds, 543,720 GiB-seconds and
2,790 GPU-seconds. A subsequent ledger-only GPU reservation is denied by the daily
accelerator quota without provisioning another accelerator.

The separately approved owner migration widens only the scope metadata CHECK to
`stage` and `stage:managed`; attempts still permit only `stage`. The separately
approved writer hardening retains SELECT, INSERT and UPDATE(status), and removes
charge rewriting. Five PostgreSQL tests cover transaction/idempotency, preservation,
legacy workers and unsafe privilege rejection. Actual runtime probes deny charge
updates, DELETE, schema DDL, owner assumption and cross-environment insertion.
Temporary owner logins are removed; existing credentials and other workers remain.
No charge or policy key is removed during rollback or cleanup.

## Supply chain and validation

Native build `99d88fab-0a97-4493-b547-cde4f56e9b49` succeeded with required VERIFIED
provenance. Artifact Registry reports SLSA build level 3 for all four images;
signed v0.1/v1 provenance envelopes are retained. Syft 1.58.0 inventories and
Trivy 0.77.0 reports use pinned tool images and the exact runtime digests.
All four scan exits are zero, with zero reported fixable HIGH/CRITICAL
vulnerabilities and zero reported secrets. This gate follows the repository's
`--severity HIGH,CRITICAL --ignore-unfixed` policy; it makes no claim about other
severities or unfixed vulnerabilities. The successful scan build is
`97c2b3ca-af37-41c9-8596-26c43231321d`.

The final full local suite passed 921 tests with 15 skips, including all five
migration/grant tests against native PostgreSQL. Ruff, mypy over 95 files, three
managed Terraform contracts and all 32 GitHub checks passed on
`5e575b789b6bd86f07eacd5122ccfb412823ceeb`. CI includes ten provider/profile images,
native host CLI jobs and a real editor lifecycle. Final documentation checks are
recorded in the PR.

Earlier failures remain explicit: local disk exhaustion required the approved
Docker restart; strict staging scope/grants required separately approved owner
operations; earlier cgroup handling failed before the final v1/v2 fix; initial
build attestation and report upload attempts failed before API, Python-path and
verified-CA corrections. Those attempts do not qualify the accepted images.
No TLS verification, security gate or admission reservation was bypassed.

## Cleanup and cost

The [cleanup receipt](evidence/research/rex003-2026-12-27/cleanup.json) and
[cost estimate](evidence/research/rex003-2026-12-27/cost-estimate.json) accompany this record.
Temporary job definitions, scoped IAM, builder identity, task source/scan objects
and candidate registry images are removed after evidence preservation. Cloud Build
and Container Analysis return to their previously disabled state. The shared SQL
scope migration, narrow writer grants and every reserved charge remain. Existing
hosts, accepted releases and the user's PostgreSQL containers are preserved.

The user authorized a $25 total ceiling including cleanup. The conservative
estimate is below $15, including failed/probe work and cleanup; provider billing
is not final. Eight build durations total 109.56 minutes (about $1.71); their
combined configured timeout cap is $2.964. Pricing is checked against
[Cloud Build](https://cloud.google.com/build/pricing),
[Cloud Run](https://cloud.google.com/run/pricing) and
[Artifact Registry](https://cloud.google.com/artifact-registry/pricing).
The retained cost estimate includes full internal reservations as a conservative
compute allowance, duplicate-counted full-month registry storage and contingency.
Internal reserved charges are not provider invoice measurements.
AWS/Azure retain CPU recipe/SDK coverage only for this addition, GPU is rejected
there, and expanded native provider acceptance remains P8.8 work.
