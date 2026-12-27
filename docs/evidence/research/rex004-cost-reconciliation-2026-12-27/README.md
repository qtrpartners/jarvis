# REX-004 cost measurement correction — 2026-12-27

The engineering gate passes at **0.6071% relative error against the unchanged
10% threshold** using complete native container-lifetime pricing. The original
counter method remains unqualified. This record supersedes the cost-gate
disposition in the [earlier qualification](../rex004-2026-12-27/qualification-summary.json);
it does not alter that summary or any failed receipt. The successful native
access/revocation/export/audit-recovery evidence remains in the earlier directory.

## Reconciliation

The retained clean workload is one execution of `rex004-d395834-meter-clean`,
one task, attempt zero, no retries, the accepted pinned `d395834` core image,
1 CPU/2 GiB, and the original fixed 180-second busy meter. Its identity remained
present until termination. The earlier interrupted meter is not substituted as
qualification evidence.

| Quantity | Retained measurement | Meaning |
|---|---:|---|
| Process elapsed | 180.000615998 s | Original monotonic meter; excludes earlier container startup |
| Native container Started to matching system exit | 181.108090 s | Complete independently observed container window |
| Execution Started to control-plane completion | 186.034100 s | Includes later orchestration completion |
| Execution `startTime` to completion | 273.045869 s | Includes earlier provisioning; unsuitable as container runtime |
| Sampled billable-instance counter | 158.404016743 s | Does not cover the complete native window |
| Sampled CPU allocation | 218.415576802 CPU-s | Separate resource counter, not the duration above |
| Sampled memory allocation | 316.808374207 GiB-s | Separate resource counter |

The late native readback returns the same sums. The CPU/billable counters have
their last positive point ending at 13:25:00 UTC, before the native exit at
13:25:13.226799; the memory counter contributes only 0.000340721 GiB-s in that
terminal minute. CPU allocation also exceeds billable-instance seconds by
60.011560059 CPU-s. The provider-side cause is not established. In particular,
these values do not establish a charged CPU boost, and no fixed offset, missing
interval or scale factor is inferred.

The old method multiplied 158.404 seconds by the requested CPU/memory shape.
That produced USD 0.00348700 and the retained 13.6278% failure. Pricing the actual
separate CPU/GiB-second sums instead produces USD 0.0045650971, still 13.2067%
from the process estimate. These are diagnostics from counters with incompatible
coverage, not complete job billing units or a provider invoice. They remain
visible in [counter-reconciliation.json](counter-reconciliation.json).

## Corrected measurement

[Google's job pricing contract](https://cloud.google.com/run/pricing) prices
container instance lifetime using native allocation, with a one-minute floor and
upward 100 ms billing precision. The native Started condition is
13:22:12.118709 UTC. The provider's system exit event is
13:25:13.226799 UTC. Its execution/task/attempt/instance identifiers match the
original meter's native stdout event. The exact native image, allocation and cost
attribution match the retained candidate. The native window contains the whole
meter and its startup/exit overhead; later execution completion is excluded.

Both sides use the previously reviewed `gcp_usc1_reviewed_20261227` card:

| Comparison | Allocation-priced estimate |
|---|---:|
| Independent process measurement, rounded to 180.1 s | USD 0.00396220 |
| Native container lifetime, rounded to 181.2 s | USD 0.00398640 |
| Absolute difference / native lifetime estimate | **0.0060706401766** |
| Unchanged maximum relative error | **0.10** |

This is a measurement-method correction supported by complete native events and
published pricing. It does not make the sampled counters agree or establish
settled billing. There is no existing BigQuery billing export in staging.

`Billing.source=gcp_run_container_lifecycle` explicitly identifies the new method.
Counter-only observations remain readable but return unknown and cannot qualify.
The collector rejects incomplete/truncated logs, different instances/attempts,
forged command/attribution, changed native/cgroup allocations, an incomplete meter,
retries, multiple tasks/containers, CPU boost, idle billing, GPU, unpinned images,
missing native events and incompatible pricing minima/quanta. A failed comparison
still exits nonzero; the exact 10% boundary is tested.

## Reproduce

After installing the frozen project environment, from the repository root:

```sh
uv run --frozen python -m jobs.common.research.cost_evidence \
  --execution docs/evidence/research/rex004-2026-12-27/cost-probe-clean-execution.json \
  --events docs/evidence/research/rex004-cost-reconciliation-2026-12-27/clean-provider-runtime-events.json \
  --candidate docs/evidence/research/rex004-2026-12-27/candidate.json \
  --rate-card docs/evidence/research/rex004-cost-reconciliation-2026-12-27/reviewed-rate-card.json \
  --environment stage --cost-project rex004 --cost-owner qualification_ops \
  --resource-class small
```

The output reproduces [cost-qualification.json](cost-qualification.json) without
cloud access. The GitHub governance workflow runs the same command. The manifest
records exact retained inputs and analysis-source hashes separately: native runtime
source remains `d3958348f87e9975d624678e598958e6545a61ae`; the new operator analysis
does not claim that its code ran in that earlier image.

## Cleanup and scope

This reconciliation submitted **zero new workloads/builds/reservations** and changed
no grants, charges or passwords. The earlier conservative total estimate remains
USD 3.48831108 under the approved USD 5 ceiling; it is not an invoice. Fresh
control-plane readback confirms zero owned cloud resources or bindings, original
SQL users/host states/IAM and restored API state. The optional fresh ledger query
could not establish its SSH tunnel because public-key authentication failed,
before SQL access; its outcome is recorded separately. The earlier verified
ledger/privilege receipts remain the evidence for unchanged retained charges.
No forwarding process remains. The disposable local PostgreSQL fixture was
removed; the user's two original PostgreSQL containers remain healthy.

Completion is **GCP staging component engineering**. Invoice reconciliation,
expanded native providers/classes and integrated P8/independent production/source
owner acceptance remain separate. The frozen pilot is unchanged. The next planned
item is **P8.5 / REX-005: immutable HTML/PDF reports, deterministic database-backed
result caching and retention controls**.
