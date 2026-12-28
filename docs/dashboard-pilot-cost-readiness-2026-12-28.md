# Dashboard pilot regional cost readiness

Status: preparation only. Calendar approval covers December 28–31, 2026 and
January 4, 2027. It does not approve an exact deployment or regional upper bound.
No paid resource has been created. The combined ceiling remains USD 25, with
USD 5 cleanup reserve and the current GCP/AWS/Azure allocations of USD 8/6/6.

## Retention and verified rate components

Seven-day retention starts after the final January 4 observation, so retained
release/source/audit storage extends through at least January 11. An estimate
starting December 28 must cover about fourteen calendar days plus provisioning
and cleanup. The following illustrative quantities use a conservative 360-hour
storage/IP horizon; they do not select resources or constitute a launch quote.
Rates were checked December 28 against the linked provider pages, without free
credits or discounts.

| Component | Verified USD rate | Illustrative bounded quantity | Subtotal USD |
|---|---:|---:|---:|
| Iowa zonal balanced persistent disk | 0.000136986/GiB-hour | 50 GiB × 360 h | 2.466 |
| Artifact Registry storage | 0.000136986/GiB-hour | 10 GiB × 360 h | 0.494 |
| Attached standard-VM static IPv4, including stopped VM | 0.005/hour | 360 h | 1.800 |
| Regional standard snapshot storage | 0.000068493/GiB-hour | 50 GiB × 360 h | 1.233 |
| Automatic container scanning | 0.26/new digest | Two digests | 0.520 |

Disk and snapshot rates are for [Iowa](https://cloud.google.com/compute/disks-image-pricing).
Snapshots also have retention/recycle-bin and location-dependent network costs.
The [IP rule](https://cloud.google.com/vpc/network-pricing) distinguishes an attached
static IP on a stopped VM from an ephemeral address released on stop; an unused
reserved IP can cost more. The registry and scan rates come from
[Artifact Registry](https://cloud.google.com/artifact-registry/pricing) and
[Artifact Analysis](https://cloud.google.com/artifact-analysis/pricing).

These illustrative components alone total USD 6.513, leaving less than USD 1.49
of the current GCP allocation for compute, build, backup operations, DNS, logging,
network, failed attempts and independent replacement. They are not a complete
upper bound. A rebuild from independently retained image/configuration and SQL
backup may use a different storage design; qualify its actual RPO/RTO before
substituting it for a full disk snapshot. Do not reduce retention or recovery
requirements to fit this illustration.

## Required exact launch estimate

Select and record the new task-owned host/zone, machine SKU and on-demand rate,
boot/data disk sizes, native SQL topology, independent backup custody, HTTPS/DNS
and authentication identities, source/image/profile/lock, audience and capacity.
The current CI trial has four CPUs; its reservation limits alone do not prove
that a selected production host meets the ten-viewer response target.

Bound aggregate node-hours across qualification, all five windows, image building,
replacement and failed attempts; enforce stop deadlines. Include retained storage
until its actual expiry, registry/scanning, backup/restore/operations, egress,
DNS, logs/monitoring and any minimum billable retention. Check relevant live
[VM prices](https://cloud.google.com/products/compute/pricing) and all selected
SKUs before presenting a complete estimate for approval. Missing rates, quantities,
billing delay or an unqualified host remain explicit blockers. Preserve existing
hosts and the frozen editor pilot. Calendar approval supplies no missing cost or
release acceptance.
