# Load and recovery applicability review

Technical review completed December 29, 2026. **Owner disposition remains open.**
This review uses existing source and controlled CI reports. It starts no CI job,
GCP VM, browser or restore, and leaves the approved scheduled harness unchanged.

## Exact source boundary

Historical fixed-GCP load and physical recovery use application source
`d50690b81d07510b22980cb3d6c93a938ac43031`, the retained Artifact Registry image
digest `04c72cf1ef58a1bc7a0eeff73d6cbd09db5dd6caeab17cb82b666565c0c1cd31`
and its original configuration/harness. Current PR160 candidate is
`46add404b976d3401d9ae0ba832802b66f2c1bb1`.

Of 121 tracked `jobs` files, 116 are byte-identical and five differ. Docker source,
dependency lock and pyproject are unchanged between these commits. The native
query worker, disclosure/runtime implementation, resource admission implementation,
dashboard SQL schema/migrations, readiness publication and recovery authority
functions are among the unchanged files. This preserves implementation context;
it does not transfer measured end-to-end results across changed controller paths.
[Complete inventory](source-inventory.json), [runtime diff](runtime-change.patch).

| Changed module | Changed behavior and effect on evidence |
|---|---|
| `jobs/common/dashboard/hub.py` | Fresh native readiness for current release/session; bounded cleanup/start coordination; explicit retired-route denial; resource denial translation. These paths affect opening, update/rollback reopening and error/denial behavior. Original timings alone cannot qualify them. |
| `jobs/common/dashboard/store.py` | Recognizes persistent dashboard viewer accounts after session retirement. No schema change; this supplies the new missing-backend fallback decision. |
| `jobs/common/workspaces/hub.py` | Pairs cleanup with spawner/session generation, claims stop before asynchronous proxy deletion, and installs the scoped dashboard fallback. Load, revocation and recovery reactivation interact with these paths. |
| `jobs/common/workspaces/models.py` | Adds the typed concurrency exception and same-account indicator used by bounded startup. |
| `jobs/common/workspaces/store.py` | Reports whether the existing concurrency denial is for the same account. The concurrency predicates and resource thresholds remain; the caller's handling differs. |

The existing CI-tested merge `f0244150626c306a8f225771a3fb78632039c63a` has tree
`c0286ad4a6a410bc6131d2a2b48ddae795414733`, independently verified equal to the
candidate tree. All three managed-browser artifacts identify head46add40. Their
download digests and each source report's SHA are retained in the
[provenance](ci-provenance.json) and browser summaries below. The CI-built image
for each browser is separately recorded; none is substituted for the GCP image.

## Existing current-candidate evidence verified offline

Each browser has three passing native Linux cases with zero failures, errors or
skips: two-viewer functionality, ten-viewer functionality, and release transaction
with owned registry loss/restoration. This is **nine existing CI cases reverified**,
not nine newly executed tests. Each two-viewer report confirms both viewers reopen
after update and rollback, with old routes403. Each ten-viewer report confirms five
batches/50 matched governed queries, eleventh-viewer denial, retained peers through
revocation, unpublish and zero owned container/network/home-image residue.

| Existing Linux x86_64 CI cell | Two/ten-viewer functionality and release transaction | Registry/controller recovery RTO | Five ten-viewer warm p95 measurements (seconds) |
|---|---|---:|---|
| [Chromium145.0.7632.6](chromium-ci-summary.json) | PASS, 3 cases | 11.653 | 2.006 / 2.011 / 1.978 / 1.953 / 1.521 |
| [Actual Chrome159.0.8154.112](chrome-ci-summary.json) | PASS, 3 cases | 16.458 | 3.133 / 3.324 / 3.152 / 3.182 / 3.148 |
| [Firefox146.0.1](firefox-ci-summary.json) | PASS, 3 cases | 15.178 | 3.251 / 3.497 / 3.195 / 3.510 / 3.583 |

Each registry result blocks old grants before reconciliation, retains admission
counts/charges, replays current revocation, and completes the tested release
transaction with no candidate containers or projected credentials remaining.
These cases restore a small owned synthetic PostgreSQL registry and replace the
controller root; they do not rebuild a GCP host or exercise the new provider archive.

**All three ten-viewer reports explicitly set `scope=functional` and
`performance_qualified=false`.** Their four-CPU shared hosts do not satisfy the
declared 16-CPU/60GiB capacity prerequisite, and some measured p95 values also
exceed the unchanged two-second target. Offline replay of the actual current
qualifier accepts each functional report and rejects each as capacity evidence.
These passing CI jobs supply no current fixed-host performance pass or private-GCP
TLS/ingress claim. [Workflow and reports](https://github.com/qtrpartners/jarvis/actions/runs/52609798542),
[verification](verification.json).

## What the retained provider evidence still establishes

The [historical GCP record](../../../dashboard-gcp-qualification-2026-12-28.md)
retains five private-TLS ten-viewer p95 values1.350–1.366 seconds and natural
900-second lease expiry, within their original d50690b source and host context.
Its physical replacement retest records RPO31.189 seconds and authenticated
RTO355.586 seconds, following the retained failed1184.030-second attempt. The
same-host registry-loss rehearsal records RPO1.181 seconds/RTO68.218 seconds.
Those are useful provider mechanisms and baseline measurements, not measurements
of46add40 or of a64MB provider archive.

The approved snapshot policy separately replaces the writer with bounded streaming
and the restore-member validator with matching64MB SQL/2MB config/69MB archive
bounds. Its [source diff](provider-policy-change.patch) changes only the snapshot
and restore functions (plus the unused import); restore SQL replay/current-authority
reconciliation logic is otherwise unchanged. Synthetic large-member roundtrip,
size, timeout, upload/readback and cleanup tests pass in the approved preparation.
No actual64MB provider restore, new RPO/RTO or new physical-host recovery has run.
An older50MB restorer cannot stand in for the paired updated entrypoint/helper.

The retained live snapshot metadata identifies the base d50690b runtime. An
exact46add40 recovery claim also needs all five overlay/source identities and
loaded PID proofs after restoration. A base-source snapshot receipt by itself
does not attest that those changed modules were restored and loaded. No existing
private backup was opened, downloaded or parsed for this review.

## Disposition and remaining work

| Claim | Technical disposition | Accountable next decision |
|---|---|---|
| Current native Linux functional/reopening/release/registry recovery | Supported by the nine verified existing CI cases, within their synthetic Linux scope | Maintainer/operations review; full GCP qualification remains scheduled |
| Current fixed-GCP ten-viewer capacity/two-second p95 | Historical baseline retained; exact-candidate capacity evidence is absent here and shared-runner CI explicitly excludes it | Operations/release owner decides the required applicability disposition or a separately bounded native measurement |
| Current physical-provider recovery and enlarged archive RPO/RTO | Historical provider passes retained; current CI registry recovery is narrower, and new paired provider policy has synthetic compatibility evidence only | Operations/data owner reviews the boundary and any further separately authorized exercise |
| Current full private-GCP Firefox/Chrome | Pending the approved scheduled exact-harness run and all live gates | Maintainer collects reports; reviewer checks the requirement-linked worksheet |
| Remaining clients, support contract and final acceptance | Safari, Intel/Linux ARM64 browser cells, held Windows, version/support window and explicit owner decisions remain open | Joshua Myers/platform/operations |

The approved 7:01pm Indianapolis run remains unchanged: same unused start,
2100s provider STOP, full400s Firefox then Chrome,10800s/USD2.65 ceilings and
8573s already used. It can establish its declared functional/snapshot/cleanup
results; it cannot establish a new load or physical-recovery claim. No extra
resource start, retry, support waiver, merge or owner acceptance is requested here.
