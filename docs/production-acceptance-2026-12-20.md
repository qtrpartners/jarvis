# First production promotion acceptance — 2026-12-20

P4.4 passed live acceptance in `qtr-jarvis-prod`, following
[persistent staging and isolated recovery acceptance](persistent-staging-acceptance-2026-12-20.md).
The approved heartbeat fixture emits no market data. Jupyter is deployed;
Marimo remains the separate planned notebook addition. The later
[P4.5 acceptance record](production-rollback-2026-12-20.md) proves rollback with
a second distinct accepted digest; this document records the first release.

## Reviewed immutable subject

```text
us-central1-docker.pkg.dev/qtr-jarvis-prod/research/base@sha256:2d9ab91a4882a3d91fd3b9ccee5a93135524edb031d72d19df916a1210068ee3
source: dfdfd15aeae0051a100572bd87f5fec6b5ecdb1b
```

The source is the original staging image from
[publication 50516208008, attempt 2](https://github.com/qtrpartners/jarvis/actions/runs/50516208008/attempts/2),
with [retained source provenance](https://github.com/qtrpartners/jarvis/attestations/83958874).
[Production publication 50640670892](https://github.com/qtrpartners/jarvis/actions/runs/50640670892)
reverified the original signature and provenance, copied the exact bytes without
rebuilding, asserted the destination digest, and signed the production reference.

The owner explicitly delegated review and merge of
[jarvis-live PR #1](https://github.com/qtrpartners/jarvis-live/pull/1) at exact
commit `7bae4abb5c4b6595e5709e60f8865de83ecc85ae`, plus protected first-release
publication/deployment approvals and corrective retries. The named owner review
and merged desired state were revalidated before production OIDC authentication.
The current GitHub plan cannot enforce private branch protection; the trusted
public resolver enforces exact-commit approval before the separate protected
production gate. See the [promotion runbook](production-promotion.md).

## Infrastructure and application checks

The full reviewed production workload plan applied 44 creates and one update
attaching its operations channel to the imported budget. It preserved the $250
monthly alert amount, project filter, excluded-credit treatment, and alert
thresholds. Infrastructure uses private networking, an immutable copy of host image
`jarvis-host-d7039b741c23-202612200210`, and dedicated identities. The promoter
has application permissions, read-only production Terraform state, and read-only
access to the staging image repository; it has no Terraform/IAM administration.

[Deployment 50651097547](https://github.com/qtrpartners/jarvis/actions/runs/50651097547)
passed using workflow commit `2de1f2b6fc324f1ef01699ce29bbbf197a465699`, after
[exact-main CI 50649887151](https://github.com/qtrpartners/jarvis/actions/runs/50649887151)
passed. Migration, deployment, and final verification completed at
`2026-12-20T16:53:04.627001Z`. Application verification measured 913.635 seconds;
this is a first deployment measurement, not the P4.5 rollback measurement.

| Check | Observed result |
| --- | --- |
| Cloud SQL | Private PostgreSQL 16, regional HA, `db-custom-1-3840`, backups/PITR and deletion protection enabled |
| Migration | Airflow 3.3.2; database and image heads both `d2f4e1b3c5a7`; schema current |
| Control | API server, scheduler, and DAG processor healthy on the reviewed digest |
| Feed | Approved heartbeat fixture; connected and emitting alive logs; no market data |
| Notebook | Jupyter running on the reviewed digest during protected acceptance; independent 200 GB persistent disk |
| Permanent batch | `research-job-kcqfz` succeeded with one successful task; release probe verified scratch write/read |
| Configuration | All three roles matched `sha256:653f40418250aafa48cb9ee6c967e52f0104c2f4ca2115e77ba752b328e3bc31` |
| Final gates | `ctl status all`, `ctl doctor all`, remote journal retrieval, schema, release evidence, and batch digest checks passed |
| Cleanup | Notebook stopped; temporary deployment login credentials removed/absent; all three VMs remain deletion-protected |
| Terraform | Only Cloud Run client/client-version metadata needed reconciliation; final full plan reported no changes |

The common release record is:

```text
prod-dfdfd15aeae0051a100572bd87f5fec6b5ecdb1b-50516208008-20261220164118
```

Independent readback at `2026-12-20T17:11:25.889260Z` verified control/feed health,
their image references and common release/configuration records, healthy control
HTTP API/database/scheduler/DAG processor responses, feed connection/heartbeat
events, the permanent batch image and successful execution, and the notebook's
stopped state. Its temporary verification key was removed. Notebook startup
health is retained in the protected deployment artifact; it was not restarted
for independent readback.

## Backups and retained failure evidence

| SQL backup | Result |
| --- | --- |
| `1797779627421` | Pre-migration backup successful at `2026-12-20T15:15:18.757Z` |
| `1797785420120` | Post-migration/healthy-control backup successful at `2026-12-20T16:51:51.530Z` |

The deployment artifact retains the reviewed manifest, upstream publication,
integration and recovery records, source signature/provenance verification,
production signature, migration/deployment/status/doctor diagnostics, and cleanup
for 90 days. Private local receipts also retain independent GCP readback and the
final zero-drift review.

Two earlier deployment attempts remain failed evidence. Run
[50642677911](https://github.com/qtrpartners/jarvis/actions/runs/50642677911)
stopped before SSH because a duration was supplied to an absolute-expiration
flag. Run [50646485610](https://github.com/qtrpartners/jarvis/actions/runs/50646485610)
passed gcloud readiness but stopped before migration because raw SSH omitted the
per-connection certificate required by federated credentials. Its cleanup stopped
the notebook but reported no stored profile key to delete.
[PR #96](https://github.com/qtrpartners/jarvis/pull/96) corrected the duration flag;
[PR #97](https://github.com/qtrpartners/jarvis/pull/97) routes ctl/rsync through
certificate-aware gcloud, preserves strict host-key checks and IAP, and handles
certificate-only profile cleanup. Neither expanded IAM. The passing retry
revalidated the original approved digest and desired-state commit.
