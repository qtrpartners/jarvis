# Resource denial escapes dashboard start as HTTP500

A local HTTP test using the real Admission ledger, current StartingAccount handler,
Tornado dispatch and verified exception observer reproduces a concrete error path.
Ninety-four completed small reservations retain172,020 CPU-seconds. The next1,830
would exceed the172,800 daily limit. Admission raises ResourceError, which the
current dashboard handler does not catch, producing HTTP500. The proposed typed
catch returns503 with exactly the same quota denial and retained charges.

Two local tests pass; Ruff passes. The fixture substitutes grants/readiness and
the spawn entry point, so it is not authentication or live GCP proof. Separate
inspection of installed JupyterHub confirms User.spawn rethrows the original
exception and BaseHandler awaits that future; it does not wrap ResourceError.
The proposed patch is an artifact only: PR160 runtime HEAD4e099c1 is unchanged.
No quota bypass, charge reset or test-fixture alteration is proposed.

The original GCP500 has no captured stack/request. Its cleanup counts are all-day
cumulative history, and cannot establish a particular day's quota. The later409
is confirmed at admission stage. These facts support a hypothesis but do not
conclusively establish the original500 cause. The [read-only check](
../dash006-admission-ledger-read-2026-12-29/REVIEW.md) will measure actual daily
charges/catalogue and original-run Alice/Bob session-status counts before any
source fix is applied or qualification retry considered.
