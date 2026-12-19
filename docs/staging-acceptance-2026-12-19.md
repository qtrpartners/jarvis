# Staging acceptance — 2026-12-19

P4.2 and P4.3 have passing live GCP acceptance for the same immutable image.

| Gate | Result | Retained evidence |
| --- | --- | --- |
| Publication | Pass: build, runtime smoke tests, SBOM, vulnerability/secret scan, keyless signing and provenance | [Publication 50516208008, attempt 2](https://github.com/qtrpartners/jarvis/actions/runs/50516208008/attempts/2), [signed provenance](https://github.com/qtrpartners/jarvis/attestations/83958874) |
| Real batch integration | Pass: successful output, controlled failure, remote logs and cleanup | [Integration 50527512519, attempt 2](https://github.com/qtrpartners/jarvis/actions/runs/50527512519/attempts/2) |

Application reference:

```text
us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base@sha256:2d9ab91a4882a3d91fd3b9ccee5a93135524edb031d72d19df916a1210068ee3
```

The released source is `dfdfd15aeae0051a100572bd87f5fec6b5ecdb1b`.
The passing integration harness is
`eeb9ebcc8072ee6c2b90339cb18f666f15443f73`; its commit and hash are retained
with the integration evidence. The application was not rebuilt for integration.
Independent provenance verification matched the registry digest, exact source,
staging workflow identity and GitHub-hosted runner requirement.

## Live integration observations

- The Cloud Run job used the exact reference above and the dedicated staging job
  service account, with one task and zero job-level retries.
- The success partition contains a 337-byte synthetic result and `_SUCCESS`
  marker recording one row. Direct reads returned HTTP 200 and matched the
  workflow's retained payloads.
- The controlled path produced `STAGING_PROBE_CONTROLLED_FAILURE`. Direct reads
  of its result and completion marker both returned HTTP 404.
- All three remote Airflow task logs were independently read from Cloud Storage.
  Cloud Logging contains one `job.done` record and the explicit controlled-failure
  record across exactly two executions.
- The workflow reported successful cleanup, and independent job readback
  returned HTTP 404.

Complete publication and integration workflow artifacts are retained for 90
days. Provenance is also published to Artifact Registry and GitHub attestations.
The operator handoff retains local copies and independent readback receipts.

## Recovery prerequisites

The staging private VPC, private subnet, Cloud NAT and private service peering
are provisioned. The immutable host image is:

```text
projects/qtr-jarvis-stage/global/images/jarvis-host-5a85bb5b5af7-202612191641
```

It was built from a clean pinned revision through IAP, with no external builder
IP or instance service account. The temporary builder VM and disk were removed.

Cloud SQL `research-stage-airflow` is running PostgreSQL 16, Enterprise edition,
`db-g1-small`, with a private IP, encrypted-only connections, deletion protection,
eight retained backups and seven days of PITR. The approved $250/month alert
budget and its exclusion of credits are preserved. `GCP_RECOVERY_IMAGE` now
contains the full passing application digest above.

Application VMs and a permanent batch job have not been deployed. No restore
drill or production promotion has been attempted. Next, review the full staging
deployment using this digest, including the existing-budget import and image
wiring described in the bootstrap runbook; migrate and validate the metadata
database and backup canaries before the isolated restore drill.
