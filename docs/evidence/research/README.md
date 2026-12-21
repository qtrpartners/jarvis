# P5.8 local acceptance evidence

`local-reproduction.json` records the synthetic acceptance exercise on
2026-12-21. A paired notebook ran from a fresh kernel, then the same committed
function ran in detached Docker containers using contracted SQLite publications.
The submitter exited and its project/receipt were deleted before result recovery.
A new container reproduced the recorded result from the durable manifest, with
identical metrics, input pins, code inventory and installed-runtime hash.

The JSON records observed image/source/input/output digests. Temporary database
and run artifacts were removed after verification; local images were retained.
This receipt proves the local exercise at the recorded time. It is not a retained
production result, cloud deployment, live IAM test or EFS restore acceptance.
Repeat using `python -m scripts.exercise_research --base-image IMAGE@sha256:DIGEST
--report PATH` from the frozen runtime. Supply an actual approved image reference.

Additional validation:

- Full suite with a disposable PostgreSQL service, plus clean notebook and SDK
  lifecycle tests; final counts are recorded in the workflow guide.
- Repository Ruff lint; formatting and type checks for `ctl`, `jobs`, the research
  exercise, storage qualifier and analysis guard.
- GCP identity/target mocks: 20 passed; database-access mocks: 8 passed.
- AWS storage/target/AMI/monitoring mocks: 10 passed.
- Azure storage/identity boundary plans: 6 passed; provider schema validation passed.
- Packer 1.16.0 syntax and plugin validation with pinned Amazon plugin 1.4.0 and
  dummy validation inputs; no AMI build or AWS operation.
- Wheel build contains the exact `uv.lock`, scaffold and installed worker.

An exploratory wider `mypy ctl jobs scripts` invocation still reports six errors
outside P5.8 in `scripts/github_app_boundary.py` and the prior backfill-exercise
script. The scoped P5.8 type checks pass; this evidence does not claim that the
entire scripts directory is type-clean.

Cloud runtime/secret/DB-role/network acceptance, retained-result restore from a
replacement cloud notebook host, AWS AMI boot, EFS multi-host permission checks,
alarm delivery and backup recovery remain explicit rollout gates. See
[workflow and operations](../../research-workflow.md).
