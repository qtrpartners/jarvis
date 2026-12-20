# Production rollback validation — 2026-12-20

P4.5 passed live GCP acceptance. The approved drill promoted a second staging-accepted
image, then restored the known-good baseline across control, feed, Jupyter, and
the permanent batch job. Application rollback and verification measured 557.546
seconds, inside the 900-second objective. Independent readback and final
zero-drift Terraform review passed. The fixture emits no market data.

## Accepted image pair

| Role in drill | Image digest | Source |
| --- | --- | --- |
| Known-good baseline and final target | `sha256:2d9ab91a4882a3d91fd3b9ccee5a93135524edb031d72d19df916a1210068ee3` | `dfdfd15aeae0051a100572bd87f5fec6b5ecdb1b` |
| Second staging-accepted candidate | `sha256:83006ccd09c32b2e6f765a9745c6f7744abaead890cf1be4a1a2b617761dc743` | `2de1f2b6fc324f1ef01699ce29bbbf197a465699` |

The baseline has [first production acceptance](production-acceptance-2026-12-20.md).
The second candidate passed [publication 50655062152](https://github.com/qtrpartners/jarvis/actions/runs/50655062152)
and [integration 50656290008](https://github.com/qtrpartners/jarvis/actions/runs/50656290008).
Its [source provenance](https://github.com/qtrpartners/jarvis/attestations/84245549)
was independently verified against the exact commit, main ref, trusted staging
publisher, and hosted runner policy.

Independent GCP readback matched the successful 337-byte result and completion
marker at their exact generations, verified that the controlled-failure partition
was absent, downloaded three remote Airflow task logs, found the explicit failure
marker in Cloud Logging, and confirmed deletion of the ephemeral integration job.

Source review found no changes to jobs, DAGs, Docker runtime files, dependencies,
or the lockfile. The candidate image contains changes in three deployment CLI
files. Both use Airflow 3.3.2 and database head `d2f4e1b3c5a7`; production retains
its approved heartbeat group and configuration fingerprint:

```text
sha256:653f40418250aafa48cb9ee6c967e52f0104c2f4ca2115e77ba752b328e3bc31
```

The owner authorized review/merge of [jarvis-live PR #2](https://github.com/qtrpartners/jarvis-live/pull/2)
at `ec6406a5ec51f11e71e3d460ee4e8427d60e05ff`, its protected publication/deployment,
and a later manifest restoring only the accepted baseline from this second digest
after forward validation succeeds. The delegation covers protected rollback and
corrective retries, using the existing production $250 monthly alert budget.
A fresh pre-forward Cloud SQL backup `1797787957232` completed successfully.

## Retained corrective attempt

[Forward run 50657502223](https://github.com/qtrpartners/jarvis/actions/runs/50657502223)
failed with exit 124 during migration preflight: cold extraction of the 6.3 GB
candidate exceeded the 180-second deadline. It failed before stopping control or
migrating the database. Cleanup stopped the notebook and removed/verified absence
of temporary login credentials. Independent readback confirmed the baseline digest,
healthy control API/database and feed heartbeats, and stopped notebook afterward.

[PR #98](https://github.com/qtrpartners/jarvis/pull/98) gives migration preflight the
same bounded 900-second cold-pull allowance already used for role candidate
preflight. It uses the immutable host helper's existing override. It preserves
normal service health and migration execution deadlines, requires preflight to
pass before stopping control, and changes no host image, IAM, or approved digest.
The failed attempt remains failure evidence, not a successful rollback exercise.

## Accepted forward retry

[PR #98](https://github.com/qtrpartners/jarvis/pull/98) merged as
`4f2ea87c470bc83c478cb2ec2b36885ce8e0694c` after validation.
[Exact-main CI 50659926187](https://github.com/qtrpartners/jarvis/actions/runs/50659926187)
passed, including 210 Python tests and three provider image checks. The
[corrected forward run 50661240614](https://github.com/qtrpartners/jarvis/actions/runs/50661240614)
passed migration, all-role convergence on the second digest, real batch probe
`research-job-vmdc2`, status/doctor checks, and cleanup. Its application
verification measured 1,056.521 seconds; this is not the rollback measurement.
Independent readback passed at `2026-12-20T18:32:15.561476Z`. All roles retained
the baseline as their previous release and the same configuration fingerprint.

After those checks, [jarvis-live PR #3](https://github.com/qtrpartners/jarvis-live/pull/3)
was reviewed at exact commit `ebb31d2f171be3621a4f72ed4317745fabf52ff2` and merged
under the owner's bounded delegation. Its manifest restores only the accepted
baseline from the second digest.
The first [rollback request 50663785469](https://github.com/qtrpartners/jarvis/actions/runs/50663785469)
remained queued before its production job and was cancelled. It received no
production approval. Only the identical protected retry below was approved for
execution.


## Accepted return to baseline

[Rollback run 50666397720](https://github.com/qtrpartners/jarvis/actions/runs/50666397720)
used the exact reviewed PR #3 manifest and workflow commit
`4f2ea87c470bc83c478cb2ec2b36885ce8e0694c`. It required all active roles to match
the second digest and every previous release to match the approved baseline
before restoring anything. The same workflow reverified the original baseline
signature/provenance and destination digest; it did not rebuild the image.

| Check | Observed result |
| --- | --- |
| Control, feed, notebook | All three restored the baseline digest and passed health/configuration checks |
| Permanent batch | Baseline image restored; `research-job-zhxcg` succeeded with one successful task and the scratch write/read probe |
| Schema | Compatible Airflow 3.3.2 / `d2f4e1b3c5a7`; no database downgrade or restore was performed |
| Application rollback/verification | 557.546 seconds, or 9 minutes 18 seconds, against the 900-second objective |
| Successful retry workflow | `18:58:01Z` to `19:11:40Z`: 13 minutes 39 seconds including its setup and cleanup |
| Independent readback | Passed at `2026-12-20T19:12:16.329049Z`: baseline control/feed images and common release record, control HTTP/database/scheduler/DAG processor health, feed connection/alive events, permanent job image and successful execution |
| Cleanup | Notebook stopped, temporary login credentials removed/absent; verification key removed; stale unapproved request cancelled |
| Infrastructure | Reviewed client/client-version metadata reconciliation only; final full Terraform plan reported no changes |

Final common release record:

```text
prod-rollback-dfdfd15aeae0051a100572bd87f5fec6b5ecdb1b-5051620-20261220190636
```

The application timer covers the previous-release check, rollback, status/doctor,
and permanent batch verification. It excludes approval, image-copy/signature
verification, initial notebook/SSH setup, and final cleanup. The successful retry
workflow measurement includes its own setup/cleanup; neither measurement includes
the earlier stalled request's GitHub queue delay.

Final production image:

```text
us-central1-docker.pkg.dev/qtr-jarvis-prod/research/base@sha256:2d9ab91a4882a3d91fd3b9ccee5a93135524edb031d72d19df916a1210068ee3
```

The workflow artifacts retain the exact manifests/reviews, upstream publication,
integration and recovery evidence, signatures/provenance, rollback diagnostics,
status/doctor output, timing, and cleanup for 90 days. Private operational receipts
also retain independent GCP readback, backup metadata, and the zero-drift review.
These are fixture results with retained compatible images, not a guarantee of
arbitrary schema downgrade, cold-host recovery, or production market-data recovery.
P4.6 release policy is next.
