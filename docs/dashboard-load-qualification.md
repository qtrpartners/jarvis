# DASH-005 measured load qualification

Status: renewed qualification in progress. The current `4bfa587` native result is
45/46 CI checks, with original ten-viewer warm p95 2.563 seconds versus two.
It is not repeatable service capacity. Native unpublish, live peer revocation,
release management and zero runtime cleanup already pass in that scope.

## Profile and correction

The Hub was projecting unchanged native grant records using per-account role
lookups, relationship reloads and commits that expired its ORM state repeatedly.
Ten unchanged accounts caused approximately 162 SQL reads and 20 commits per
cycle, synchronously on the shared Hub event loop. The isolated local benchmark
measured median 55.5 ms and maximum 61.5 ms across ten cycles.

Projection now reads current ORM users/groups/roles in batches, validates the
same privilege boundaries, updates current membership and commits once. Median
is 8.12 ms, maximum 15.7 ms, with 14 reads and one commit per cycle. Real Hub ORM
regressions cover native-projection membership change, healthy peers, absent
humans, widened access roles and rejected bot/group privilege drift with rollback.
[Aggregate original measurements](evidence/research/dash005-2026-12-28/hub-orm-profile.json)
and `PYTHONPATH=. .venv/bin/python scripts/dashboard_sync_profile.py` reproduce
this isolated component scope. This does not establish the two-second gate.

## Exact native proof to collect

Keep the original first ten-viewer cohort, Python input-to-visible-locator metric,
two-second p95 and all security/timeout/admission/cleanup assertions. Add four more
cohorts on the same running host: five batches, ten distinct native identities,
one in-flight query each, fifty queries total. Every batch must meet two seconds;
do not pool a failing batch into a passing average. Continue independent functional
revocation/unpublish checks before asserting response budgets, retaining failures.

Collect bounded proxy Server-Timing for fresh viewer authorization and trusted
activity; native start/finish query audit; opt-in worker start authorization,
evaluation, finish authorization, total wall and CPU; and browser visible-DOM
arrival alongside the original locator. The fixed scratch timing log holds at
most 64 records and contains no parameters, source, query text or result values.
Correlate it with trusted completion audit before aggregating. App-written timings
are diagnostics, not authority or independent acceptance. Timestamp differences
on the same host describe frontend dispatch and result delivery/DOM overhead;
the original gate still uses monotonic clocks and does not depend on those traces.

## Deployment and operating boundary

Prepare an isolated fixed GCP target in `qtr-jarvis-stage/us-central1-a` using
`e2-standard-16` (16 vCPU/64 GiB), new owned networking/registry/backups and a
pinned immutable bootstrap image. Regional E2 quota is 24 CPUs at the readback,
so replacement must be sequential; do not assume two 16-CPU VMs can coexist.
Budget the complete provider pilot/recovery/retention within the combined USD 25,
retaining USD 5 cleanup reserve. Obtain the actual regional cost/deployment
approval before launch. The staging project has private DNS, with no public
zone returned; approved pilot hostname and TLS certificate/reference are pending.
The editor host, accepted runtime and registered observer stay frozen.

Provider provisioning, independent backup custody, the five actual dashboard
working dates, browser matrix and explicit owner decisions remain separate gates.
No actual observation, provider recovery or paid resource is established by this
engineering benchmark or CI fixture.
