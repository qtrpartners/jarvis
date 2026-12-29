# DASH-006 qualified client evidence and owner handoff checkpoint

Status: **Linux private-GCP client gates pass; remaining required client cells and
explicit owner acceptance remain open**. Reviewed 2026-12-29T12:28:09.833207+00:00. Implementation/review:
Codex; this is not an independent human approval. Accountable research/security/
data/operations decision owner: Joshua Myers. PR160 stays draft/unmerged.

## Subject and completed technical evidence

Controller candidate `dc6188a9fab4e2c865299c7326d9213b2dfba563` retains50 passing current-head CI
checks at both provider preflights. The [prior CI artifact review](../dash006-admission-clients-2026-12-29/ci-browser-review.json)
binds nine passing native browser cases and the identical tested merge tree.
Runtime application source/image and profile lock stay frozen at d50690b / the
retained sha256:04c72cf1 image / a7a7c953 lock; [manifest](candidate-manifest.json).
All four controller hashes and the live MainPID remain verified before/after the
completed clients. No application image rebuild, schema/quota change or provider
maturity claim is introduced.

[Linux phase](linux-review.json), operation82ce38ab3c4240feb47de67aef850ee0,
fully passes **default-profile Firefox146.0.1 and actual Chrome159.0.8154.112**.
Both exercise normal private TLS/login, individual/group publication, independent
real widgets, denied third/copied routes, reconnect, update/rollback, both viewers
reopening, exact native200-before/403-after and independent old-route denial,
current group/source revocation, unpublish/idempotence and cleanup.

| Actual qualified client | Full journey | Update reopen pair (s) | Rollback reopen pair (s) | Group/source revoke (s) |
|---|---|---|---|---|
| Linux x86_64 / firefox 146.0.1 | Pass | 32.076/34.536 | 32.400/31.462 | 2.722/2.714 |
| Linux x86_64 / chrome 159.0.8154.112 | Pass | 25.354/26.813 | 25.995/26.304 | 2.393/2.931 |

The captured rollback POST500 does not recur in either complete Linux journey.
The [native-admission cause/fix](../../../dashboard-native-admission-diagnosis-2026-12-29.md)
and [earlier installer failure](../dash006-installer-correction-2026-12-29/REVIEW.md)
remain retained. This establishes the correction on this exact subject and these
journeys; it does not assert that every historical500 had the same cause.
Original120s cold/30s query/5s denial gates remain unchanged. Firefox's actual
profile has no network.notify.changed override. Browsers are automated native
Linux binaries isolated in task containers on the retained GCP fixture host;
this run supplies no separate physical-client/cross-VM-firewall, capacity,
load-performance or replacement-host/registry recovery qualification. Prior fixed
host/load/recovery evidence remains separate and requires applicability review.

## Native macOS result and prepared correction

The [macOS attempt](macos-first-attempt-review.json), operationc9fff278abbc47a3baeca95a8b06e319,
verifies all four loaded modules/PID and the Python private-TLS chain/hostname,
exact leaf and untrusted-chain negative controls for all three approved origins.
It then fails at native Firefox launch. **No native browser login/navigation or
native-browser TLS qualification is established, and Chrome is not reached.**
The defect is the task-HOME browser-cache path, confirmed by local negative and
positive launch controls; [one bounded macOS retry](MACOS-RETRY-REVIEW.md) is fully
prepared with110 passing tests and2 subtests and needs one additional start approval.
Linux qualification is retained because every remote payload/BrowserProbe byte and
controller hash is unchanged by the native client environment correction.

## Cleanup, accounting and evidence boundary

Both completed provider phases verify removal of their controller overrides,
operation directories and owned client resources; zero live registry sessions
and zero owned containers/networks/home images remain. Native temporary CA/config/
profile/HOME and relay/control socket cleanup passes even though no Firefox
process launched. No unrelated resources, system trust/DNS/proxy, billing/IAM/
firewall or private backups are changed/accessed. The existing server snapshot
routine may run; its private backup bytes are neither read nor retained here.
The VM is TERMINATED with original1800s STOP scheduling restored; [readback](independent-final-stopped-vm.json).

The replacement Linux lease is777 conservative seconds and macOS169s. Including
the earlier124s installer failure, aggregate usage is **5,188/6,600 seconds**, with
USD2 incremental cap unchanged. Current quote arithmetic and proposed bounds are
in the retry review; invoice reconciliation is not claimed. Original USD11 GCP /
USD25 combined / USD5 cleanup allocations and retention schedules remain.

Controlled JSON reports and source/hash bindings are retained. Private configs,
profiles, credentials, raw command logs, query rows/widget payloads and private
backup contents are excluded. Owner resource approvals and exclusive start claims
are metadata for the authorized execution, not full milestone acceptance.

## Owner acceptance matrix and next decisions

| Required dimension/client | Current result | Remaining owner-facing gate |
|---|---|---|
| PR160 source and CI | Exact dc6188a;50/50 pass;9 native cases; both private-GCP Linux journeys pass | Ordinary code/evidence merge review; no merge authorized here |
| Linux actual Chrome/default Firefox | Qualified functional journeys and cleanup | Explicit owner decision on this bounded engineering scope |
| macOS15.1 arm64 Firefox/actual Chrome | Firefox launch failure; Chrome unattempted; corrected native prerequisites pass locally | Approve/execute one bounded native retry; exact versions/support decision |
| macOS Safari18.1 | Strict certificate prerequisite/current editor assertion unresolved; automation Disabled | Resolve prerequisite before separately authorized native qualification; support decision |
| macOS Intel dashboard browsers | Host CLI CI passes; browser cells untested | Required actual browser evidence |
| Windows dashboard browsers | Owner-held after free-trial restriction/no usable client; no billing upgrade | Owner/client availability and separately bounded plan |
| GCP load/capacity/physical recovery | Earlier qualified image/config evidence retained separately | Review applicability to unchanged admission limits/schema and exact controller changes |
| Research/security/data/operations acceptance | None recorded | Explicit response to completed frozen evidence and residual risks |

Full DASH-006 remains open while required cells or owner decisions are missing.
A narrower engineering handoff cannot waive them or close cross-platform P10,
AWS/Azure provider qualification or independent JPR-030 editor acceptance. No
minimum pilot duration is reintroduced. Safari stays Disabled and Windows held.
