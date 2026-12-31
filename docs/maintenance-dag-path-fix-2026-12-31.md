# Maintenance staging path and CI fixture clock corrections

The first approved maintenance integration
[run52868963966](https://github.com/qtrpartners/jarvis/actions/runs/52868963966/job/163669263209)
passed its exact-main CI, named staging approval, retained evidence, source/runtime
and image-signature checks. It then failed before executing a DAG task. Airflow
3.3.2's DAG-bundle serialization tried to relativize the fixture argument
`dags/staging_integration.py` against its absolute DAG bundle root and raised
`ValueError: ... is not in the subpath of ...`.

The task-owned Cloud Run job was created and deleted; no job execution took
place. Its synthetic result reports failure and passing job cleanup. Independent
readback finds the exact job absent and its execution list empty; the separate
observer completed three minutes of active-resource-absence observations. API
call duration is not treated as server cleanup duration. Recovery did not start,
and the staging notebook was not paused. [Actual receipt](evidence/research/maintenance-dag-path-fix-2026-12-31/actual-attempt-receipt.json).

## Resulting behavior

The trusted maintenance wrapper converts only the frozen staging DAG's
`--dagfile-path` argument to its canonical absolute path within the verified
frozen source checkout. Require exactly one flag, the expected relative filename,
an existing file and no symlink escape. Leave the frozen application client,
DAG, source/tree, dependencies and immutable Airflow3.3.2/PyArrow26.0.1 image
unchanged. Preserve all other arguments, task limits, failure expectations,
signature/evidence/approval checks and cleanup. No execution replay or new retry
is added. Ordinary non-maintenance staging behavior is unchanged.

## Verification and limits

The prior preparation check exercised the frozen configuration/parser and import
boundary; it missed actual Airflow DAG-bundle path handling. This correction adds
controls for the exact command conversion, unchanged arguments, other commands,
missing/duplicate/outside paths, missing files and symlink escape.

An offline cached Linux ARM64 image with actual Airflow/core3.3.2 reproduces the
same relative-path exception. With an absolute path, its minimal EmptyOperator
DAG completes through real LocalExecutor and the authenticated loopback execution
API. Container networking is disabled; no cloud operator is used. The cached
component image is not the frozen maintenance image, so this is CLI regression
evidence and does not qualify the cloud repair. The initial local fixture lacked
the execution API; it was corrected to mirror that part of the workflow before
claiming a passing comparison. [Actual comparison](evidence/research/maintenance-dag-path-fix-2026-12-31/offline-cli-comparison.json)
and [reproducer](evidence/research/maintenance-dag-path-fix-2026-12-31/offline_reproduction.py).

## Separate CI fixture calendar correction

The first source candidate a457237 failed PostgreSQL16 governance CI at
[the actual job](https://github.com/qtrpartners/jarvis/actions/runs/52882492426/job/163714382633).
The test's moving ten-day window began on December21 after UTC midnight, while
its fixed source publication is December20. It therefore observed `unknown`
instead of its intended `stale` assertion. This is separate from the DAG path
failure and changes no production data or runtime behavior.

The original assertion reproduces on the same pinned PostgreSQL16 image locally.
Bind its requested source partition to fixture DAY and explicitly inject the
observation/report clock. Cases before midnight, after midnight and in the next
year retain the stale-data, unknown-health, real-quality and tenant-scope checks.
All79 native governance tests pass afterward; the owned local database container
is removed. [Actual CI failure and local comparison](evidence/research/maintenance-dag-path-fix-2026-12-31/governance-clock-regression.json).
No failed CI attempt is relabelled as passing or blindly rerun; updated source
gets a fresh full exact-head CI set.

The focused maintenance suite passes166 tests with6 existing optional external-
tool controls skipped locally. Ruff and whitespace checks pass. Full exact-head
CI is required before source-only owner merge review. A fresh bounded integration
start and exact new harness review are required afterward: the original single
integration start is consumed, and its unused dependent recovery authorization
cannot serve as an integration retry. No cloud retry, restore, production change,
client start or full acceptance is granted by this source correction.
