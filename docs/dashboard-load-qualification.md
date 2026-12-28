# DASH-005 measured load qualification

Owner amendment — December 28, 2026: [both mandatory five-day pilots withdrawn](pilot-requirement-removal-2026-12-28.md).
JPR-030 and DASH-006 require technical qualification and explicit owner acceptance,
with no mandatory duration or dated observation calendar. Earlier pilot scheduling
references below are historical; cleanup, retention and technical targets remain.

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
The editor host and accepted runtime stay unchanged; its pilot observer is cancelled.

Provider provisioning, independent backup custody, browser matrix and explicit
owner decisions remain separate technical gates. The owner withdrew both mandatory
five-day pilots; no dated observation calendar remains a release prerequisite.
No actual observation, provider recovery or paid resource is established by this
engineering benchmark or CI fixture.

## First profiled native result

Source `ce01fbc`, CI merge `a14029329b9f76b70b7349f4e229a29d687eb194`,
[workflow 52269148612](https://github.com/qtrpartners/jarvis/actions/runs/52269148612).
The unchanged first-cohort p95 improves to **1.946 seconds**. Five same-host
batches record **1.946 / 1.536 / 1.981 / 1.954 / 2.025 seconds**; the fifth still
fails two seconds. Visible-DOM maxima remain below 1.602 seconds. Two-viewer and
release-transaction cases pass. Full local suite: **1,200 passed, 27 skipped**.
[Original reports and hashes](evidence/research/dash005-2026-12-28/sourcece01-provenance.json)
retain both the improvement and the miss. No repeatable qualification is claimed.

The collector then fails reading its private timing file: container root lacks
DAC override, while the app UID owns mode-0600 scratch data. An actual isolated
Docker reproduction confirms root is denied and the exact owner UID succeeds.
Read the file as that UID, preserving the existing capability boundary. The
maintained proxy also rebuilds headers after prepare; inject Server-Timing through
its response rewrite hook instead. Regressions cover the owner-scoped read, fifty
trusted completion correlations and preservation of the root timing/header cookie
boundary. Diagnostic failures remain failed gates but no longer suppress independent
revocation/unpublish evidence.

A separate local ten-page maintained-renderer experiment with fixed simulated
0.8-second work records essentially identical 1.332-second locator maxima with
and without the existing observer after warmup. This isolates observer overhead;
it is not service qualification and does not justify changing the original gate.
The owned loopback renderer/browser and Docker permission probe were stopped.
