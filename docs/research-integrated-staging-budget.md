# REX-008 bounded staging execution envelope

Status: preparation only; no paid qualification cohort launched.
Authorization: Joshua Myers corrected this task's combined ceiling to **USD 25**.
The earlier USD 425 answer is superseded. Previous work-item caps are not additive.

| Allocation | Maximum USD | Execution condition |
|---|---:|---|
| GCP first-provider cohort, including failures | 8 | Accepted exact candidate, approved synthetic identities/data and a conservative duration/storage/build estimate that fits |
| AWS expanded cohort, including failures | 6 | Passing GCP integrated journey, qualified target/AMI/image and current operator/runtime authority |
| Azure expanded cohort, including failures | 6 | Passing prior-provider journey, qualified private target/image and current operator/runtime authority |
| Cleanup contingency across all providers | 5 | Always retain until every owned resource and recurring schedule is reconciled |
| Combined ceiling | 25 | Stop before an allocation or the total would be exceeded |

These are allocations, not price quotes or evidence that all required gates fit.
Do not launch a five-day pilot, accelerator, image build, backup or restore until
its configured upper bound and cleanup fit the remaining envelope. The synthetic
capacity and numeric targets are approved in ADR 0004. The dashboard calendar is
approved for December 28–31, 2026 and January 4, 2027; its observations remain
separate from the editor pilot. The selected host profile and full regional cost
upper bounds remain required. If the
estimate cannot fit, prepare the smaller safe cohort and return the unresolved
funding/scope decision to the owner without weakening acceptance.

Use provider list prices without assuming free credits, discounts or refunds;
include CPU/RAM/GPU duration, VM disks, private endpoints/network, database/backup,
registry/build/scan and output/egress as applicable. Record attempts and actual
start/finish/delete times; retain missing/delayed billing explicitly. Internal
reservations and invoice measurements remain different quantities.
Reference rates must be checked immediately before the bounded run:
[Cloud Run](https://cloud.google.com/run/pricing),
[AWS EFS](https://aws.amazon.com/efs/pricing/) and
[AWS Backup](https://aws.amazon.com/backup/pricing/) are initial pricing references,
not an estimate for an unselected target. Azure likewise needs the exact selected
SKU/region and configured lifetime before a costed run is reviewable.

## Resource and data boundary

Create uniquely named, labelled task-owned synthetic resources and a private
inventory before writes. Set hard job deadlines, no unbounded retries, viewer/
queue/query caps and a cleanup deadline. A budget alert is not a resource stop.
Preserve every original staging host, durable volume, native grant and retained
charge. AWS control/notebook/feed hosts are stopped/protected baseline resources;
do not use starting them as a shortcut. Do not alter the frozen notebook pilot,
production roots, default security settings or other users' local databases.

SQL owner migrations and runtime roles remain separate. Approvals for prior
scope migrations do not grant blanket authority to rewrite reservations or
change arbitrary existing worker grants. Review exact migration/configuration
changes and rollback before applying them. Real exchange calendars, corporate
actions, audience disclosure and source/model approvals remain owner authority.

## Current observation

Read-only inventories and browser-assisted CLI login renewal succeeded for all
three configured providers. No task-owned cloud compute/storage/backup resource
has been created, no prior host started and no provider maturity changed.
The isolated local `jarvis-rex008-pg16` fixture was removed after verification;
both pre-existing PostgreSQL containers remain running and healthy. The
[controlled cleanup readback](evidence/research/rex008-preparation-2026-12-27/local-cleanup-final-3a5cd7a.json)
is unrelated to cloud billing. Existing cloud estate charges are outside the new
cohort and are not represented as zero.
