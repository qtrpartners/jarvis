# Dashboard pilot regional cost approval

Status: Joshua Myers approved the exact isolated GCP deployment on December 28,
2026, with an **USD 11** cap. Preserve **USD 5** for cleanup and leave **USD 9**
uncommitted within the **USD 25** total. This supersedes the earlier illustrative
GCP/AWS/Azure allocation of 8/6/6. Deployment has begun; invoice measurements are
delayed and remain separate from modeled bounds and reservations.

The selected task is `dash005-20261228` in `qtr-jarvis-stage`, `us-central1-a`,
`e2-standard-16`, with one 30-GiB balanced boot/data disk, a private task VPC/DNS
zone, IAP-only SSH, ephemeral external IP for bounded egress, a private Artifact
Registry repository, and independent immutable regional object backups. Existing
hosts, disks, native databases and the editor pilot are excluded.

The approved hostname is `dash005.jarvis.internal` with wildcard viewer hosts.
A dedicated private certificate is pinned to Secret Manager version
`projects/793552056690/secrets/dash005-20261228-tls/versions/1`.
[The public TLS reference](evidence/research/dash005-gcp-2026-12-28/tls-reference.json)
records certificate, CA and scoped client trust; keys and SQL snapshots remain
private. No public service ingress or global client trust change is used.

[Approval](evidence/research/dash005-gcp-2026-12-28/approval.json) pins the reviewed
plan hash, budget and calendar. The exact private deployment workspace is
`/Users/josh/jarvis-dash005-gcp-deployment-2026-12-28`; it retains Terraform,
reservations, source archive, immutable asset references and operation logs.
The [qualification record](dashboard-gcp-qualification-2026-12-28.md) distinguishes
actual component/recovery measurements from pilot and release acceptance.

## Complete regional estimate


Rates checked December 28, 2026. USD; quantities are maximum reservations.

| Component | Maximum quantity | Unit USD | Subtotal USD |
|---|---:|---:|---:|
| compute_e2_standard_16 | 9 | 0.53609136 | 4.8248 |
| balanced_disk_gib_hours | 10800 | 0.000136986 | 1.4794 |
| replacement_disk_gib_hours | 30 | 0.000136986 | 0.0041 |
| registry_gib_hours | 2160 | 0.000136986 | 0.2959 |
| backup_overlay_gib_hours_with_soft_delete | 7200 | 2.7397e-05 | 0.1973 |
| ephemeral_ipv4_hours | 9 | 0.005 | 0.0450 |
| private_dns_zone_months | 0.493151 | 0.2 | 0.0986 |
| private_dns_query_allowance | 1 | 0.05 | 0.0500 |
| two_new_image_scans | 2 | 0.26 | 0.5200 |
| egress_gib_upper_rate | 2 | 0.2 | 0.4000 |
| logging_gib | 0.5 | 0.5 | 0.2500 |
| monitoring_allowance | 6 | 0.258 | 1.5480 |
| storage_operation_allowance | 1 | 0.1 | 0.1000 |
| secret_versions_and_access_allowance | 1 | 0.15 | 0.1500 |
| Subtotal | | | 9.9632 |
| Tax/price contingency, 10% | | | 0.9963 |
| Configured estimate | | | 10.9595 |
| Approved regional cap | | | 11.0000 |

Sources: [on-demand machine pricing](https://cloud.google.com/products/compute/pricing/general-purpose?hl=en),
[balanced disks](https://cloud.google.com/compute/disks-image-pricing),
[registry](https://cloud.google.com/artifact-registry/pricing),
[scan](https://cloud.google.com/artifact-analysis/pricing),
[storage and operations](https://cloud.google.com/storage/pricing),
[IPv4, DNS and network](https://cloud.google.com/vpc/network-pricing),
[secrets](https://cloud.google.com/secret-manager/pricing),
[logging](https://cloud.google.com/logging) and
[monitoring](https://cloud.google.com/monitoring).
The egress rate is a conservative USD 0.20/GiB ceiling; operation/DNS allowances
include request headroom. The new VM's reviewed metric override retains host
CPU/memory/disk/network and container health while excluding per-process metric
cardinality. PID bounds and per-container CPU/memory/throttling remain measured
by the harness. Existing hosts' telemetry is unchanged. If measured bytes/rates
cannot fit these reservations, stop before an additional attempt; no gate is lowered.

## Leases and retention

Nine aggregate node-hours cover build 0.5, qualification 0.5, failure 1, recovery 1,
private-TLS validation 0.5, observer rehearsal 0.5 and five separate one-hour pilot
windows. The original USD 10.1907 estimate is retained in history; these bounded
additional preparations and a ten-GiB backup allowance revise it to USD 10.9595
without increasing the approved USD 11 cap. SQL dumps are capped at 50,000,000 bytes. Reserve before mutation, enforce GCE
STOP deadlines, and retain failed reservations. The clean-host retest shares the
existing recovery hour with an absolute December 28 14:51:21 UTC stop; no pilot
slot is consumed. The extra 30-GiB replacement disk may overlap for at most one
hour in aggregate. Retained disk/registry/DNS are bounded to 360 hours from launch.

The object bucket has 14-day minimum retention, 15-day lifecycle expiry and
seven-day soft delete, bounded to 720 hours including the final January 4 snapshot, with ten GiB reserved across live and soft-deleted generations.
Initial assets remain available through seven full days after the last approved
window. No retention or hold is shortened to fit the estimate. Cleanup must
reconcile exact owned identities and delayed billing while preserving baseline
resources and the USD 5 reserve. The five approved dates are December 28–31 and
January 4; their real observations and explicit owner acceptance remain required.
