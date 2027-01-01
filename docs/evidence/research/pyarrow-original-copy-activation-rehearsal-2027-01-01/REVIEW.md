# Original-host repair and activation: one disposable-copy rehearsal

Prepared for named owner review; no new start, publication, merge or deployment is authorized. All earlier starts are consumed. The local task key is unregistered. Engineering review and this manifest grant no authority.

The original three production VMs remain stopped, protected and unchanged; the fourth source data disk is unchanged and batch remains idle at fresh read-only admission. The critical production finding remains OPEN; its `2027-01-02T01:19:15Z` deadline is unchanged.

## Source review and readiness

[PR173](https://github.com/qtrpartners/jarvis/pull/173) at `0e8fc2465affde94d82cd5f361db3395182e11b6` and [PR174](https://github.com/qtrpartners/jarvis/pull/174) at `b8f264ec0cc80ebcc4b18b50e6ffdc9024e83aa5` each have all50 successful checks and are mergeable at final readback. The [source-only review](SOURCE-INTEGRATION-REVIEW.md) recommends integration in that order, subject to separate named owner approval and merged-main CI. Its earlier PR173 merge-calculation note is a dated observation. No source merge has occurred. Do not advance the frozen publisher main before this lease's dispatches.

The copy candidate is [draft PR177](https://github.com/qtrpartners/jarvis/pull/177), source `715ea4a78c2cfab0b4c5fe1713c609dd07f0896e`, tree `2a920952a3c3ace0f518ac2bd12d0a7ff87425f0`. All50 exact-head checks and12 first-attempt workflows pass. Local validation passes305 selected source tests, including134 copy cases, plus45 preparation tests. Ruff/format and the44-asset freeze pass. The [candidate contract](CANDIDATE.md), [validation](VALIDATION.json) and [manifest](FROZEN-MANIFEST.json) distinguish local fixtures from live qualification. The rehearsal has NOT RUN.

The source-only PRs preserve both production gates. This candidate also rejects production scope; no JSON flag opens original-host repair or the generic deploy command.

## Requested two-phase authority

Approve one protected registry proposal/publish sequence, followed only on success by one GCP copy phase. Release/recovery owner is `joshuamyers22`; approval explicitly delegates only the frozen manual operator steps to Codex. It covers shortened notice and Friday's out-of-window artifact publication; it waives no compatibility, deadline, exact-commit or protected-environment gate. The [release policy](https://github.com/qtrpartners/jarvis/blob/715ea4a78c2cfab0b4c5fe1713c609dd07f0896e/docs/release-policy.md) requires explicit solo-operation delegation; automated proposals cannot approve themselves.

Phase1 uses the existing protected main-only maintenance proposal and promotion workflows, not a new writer. Freeze actual main `293f4e32e8e0bc782242dea6d1f0a530bc8e41be`, which has50 passing checks. Its four commits since qualification harness930e523 add launcher/docs/tests; publisher, policy and maintenance runtime bytes are unchanged. Any further main change holds the dispatch. Accepted upstream integration52905697927 and physical recovery52973016601 remain bound to harness930e523; the protected publisher revalidates their evidence and signatures.

The exact maintenance application is Airflow3.3.2/PyArrow26.0.1/ArrowC++26.0.1, source `b36741c9100ec5fb2f7cc23d29caa75add1e18da`, manifest `sha256:f460a557a2867c6666e445e29dad14f2289bfdcda5d91ad282fe42109c2a9c8d`. It exists in staging and is absent in the production repository at final read. OCI inspection confirms linux/amd64, user app, the retained entrypoint, no automatic volumes and1,304,107,302 compressed layer bytes. Production config identity must be `sha256:a9282aaf8bf4b268e732eba573e703f4ec5fadfe0b59b14f687e3b047aae5415`.

One proposal dispatch(15-minute maximum) creates a fresh private desired-state PR. The human owner must review/approve/merge its exact final commit. Then one promotion dispatch(resolve15/promote60 minutes) uses `phase=publish` and requires the separate protected production review in GitHub. This is production-registry artifact approval only; it does not permit original-host repair/activation. No `phase=deploy`, rebuild or migration is included. Require destination digest/signature and accepted upstream readback before GCP acquisition. Keep the published fixed image/signatures as repair artifacts through normal release retention, not test cleanup.

Phase2 is one120-minute GCP phase, including a30-minute final cleanup reserve. The first resource mutation consumes it. No automatic retry, replacement, second worker, additional registry dispatch, key registration or native authentication is authorized.

| New VM | vCPU | Boot GiB | Additional disk GiB |
|---|---:|---:|---:|
| Clean helper | 1 | 30 | Four copies temporarily attached for inert review |
| Independent supervisor | 1 | 20 | 0 |
| Control copy | 2 | 30 | 0 |
| Feed copy | 1 | 30 | 0 |
| Notebook copy | 1 | 200 | 200 data copy |
| Maximum simultaneously provisioned | 6 | 310 | 200 |

Exactly four same-zone source-disk clones(460GiB), two clean boot disks(50GiB), five VMs, two task firewall rules, three keyless SAs, five custom roles, one private state bucket, one120-second/oneCPU/512MiB task job, at most eight VM starts and four native authentications are included. No original disk is attached to the helper. Same-zone independent cloning follows [Compute Engine's disk clone contract](https://docs.cloud.google.com/compute/docs/disks/clone-duplicate-disks); sourceDiskId is verified as output, never supplied as an input field.

Sixteen exact temporary IAM additions are limited to the new resources, private state and operation reads. All but one expire at the phase cleanup deadline. Artifact Registry does not accept the previously attempted repository condition: only the new host SA receives an unconditional production-repository reader, explicitly removed and verified at cleanup. Existing managed Cloud Run service-agent capability must already be present. No broad managed-agent grant, production secret/database/data-bucket access, original resource grant or SA key is included.

## Repair and failure proof

All three inert boot inventories must match the accepted bindings before any copy write. All seven retained Compose hashes matched Git blobs; actual API bootstrap script bytes are additionally required. The helper must prefetch pinned PostgreSQL16 only while no copies are attached, then stop/mask its daemons. Unique task tags, restricted Google API routing and effective firewall checks precede copied-data attachment. Shared DNS/routes/NAT and the operator's proxy/trust remain outside scope.

The offline driver checks new/source IDs, sole helper attachment, clean ext4/no recovery journal, actual UUID, boot surface and retained configuration. It preserves environment/tag/fstab/Compose bytes/mode/owner, every original unit preimage and all ten masks. Copy-only identity reset, cloud-init disable, API hosts routing and trusted task files are explicit exceptions. Control must finish immutable fixture archive staging before a completion receipt exists. Failed unmount still attempts kernel read-only restoration and forbids copy boot.

After inhibited boot/readback, all three copies stop before closed scope derivation. Their five application commands activate on the fixed production digest in fresh private Docker storage, never the retained graph. Every role prepares before activation. Original configuration is preserved rather than executed: new isolated fixtures serve control SQL, synthetic WebSocket/Parquet feed and Jupyter's new task directory on the verified data copy. Require strict actual container/command/env/network/ports/mount/capability readbacks, fixture schema, versions and application health. Internal container networks must deny metadata and public egress in real probes. No production SQL/secret access occurs.

One owned probe plus worker SIGKILL exercises the existing independent GCE supervisor. Require actual started-task cancellation before natural timeout, exact UID/token/image, terminal canceled-only evidence, all copied roles stopped, complete digest-verified independent trace and180real seconds/ten fresh containment samples. Preserve separate server-event and HTTP/control-call timing. The missing-completionTime branch is not claimed newly reproduced unless observed. First required failure stops forward work; only owned stop/cancel/cleanup follows. No vulnerable rollback, quota reset, original boot/write or production job change.

## Clocks, budget and cleanup

Registry proposal by14:30Z and publish dispatch by15:30Z on January1. GCP starts07:00–17:00Z; final cleanup by19:00Z (2p.m. Indianapolis). No unattended scheduled start is created. From actual phase startT: creation endsT+1800, repair segment[T+1800,T+5400], role provider STOP atT+5400, helper/watch provider DELETE and cleanup deadlineT+7200. Scope stays unpublished until its not_before time; require fresh independent heartbeat before the one worker. Prerequisite delay never extends the lease or shortens per-action acceptance budgets.

Approve USD5.00 incremental for both phases, raising the cumulative ceiling USD21.00→26.00. Retain every earlier worst-case reservation: USD20.5438798050. New conservative estimate is USD4.6263018100; retained plus estimate USD25.1701816150. Even reserving the full new USD5 yields USD25.5438798050, below26. No prior reservation/free credit/discount is reclaimed; these are allowances, not final billing.

| Allowance | USD |
|---|---:|
| Six vCPU including proportional N1 RAM, two hours at0.10/vCPU-hour ceiling | 1.20 |
| All510GiB at conservative0.000232877/GiB-hour for three hours | 0.35630181 |
| Up to5GiB incremental production registry artifacts for90days | 1.50 |
| Two workflows,90job-minutes at0.008/minute ceiling | 0.72 |
| Up to256MiB Actions artifacts for90days | 0.25 |
| Package/image transfer, logging and network reserve | 0.50 |
| State, probe and API/evidence reserve | 0.10 |
| Conservative estimate | 4.62630181 |

Fresh exact N1 public SKU reads report USD0.04749975/hour for a complete n1-standard-1, below the allowance. An earlier read was rate-limited429 and is retained; it consumed no start. [Compute pricing](https://cloud.google.com/products/compute/pricing/general-purpose?hl=en), [disk pricing](https://cloud.google.com/compute/disks-image-pricing), [registry pricing](https://cloud.google.com/artifact-registry/pricing), [Actions runner pricing](https://docs.github.com/en/billing/reference/actions-runner-pricing) and [storage billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions) support the current rate/measurement review. Published Linux Actions rate is0.006/minute; the allowance is intentionally higher. Artifact allowances are conservative reservations. Normal image retention after90days is owned by the release manager's normal artifact budget; no automatic deletion of the repair image is delegated.

Cleanup removes only owned VMs/six disks/two firewalls/job/terminal execution/state/bucket/three SAs/five roles and all16 grants, plus the exact task key/four masters/IAP processes/known-hosts/socket directories. Retained inactive custom-role records are explicitly reported. Require positive creation IDs/etags/generations and users[] before explicit disk deletion; preserve unrelated policy members and all originals/backups. Unknown accepted writes are read-reconciled, not replayed. Final independent observer needs ten fresh complete60second-spaced cleanup samples, restarting its interval after any429/read gap, within the original deadline. Missing proof remains unresolved rather than passing cleanup.

## Decision and evidence boundary

Frozen plan SHA256: `74ab02322a141ac59fcdfa037eeb84ec3da17ab5d7ade4cbbc385d302fd59632`.
Private complete plan,44 hashed assets, false approval template and32-step manual runbook are in `/Users/josh/jarvis-maintenance-original-rehearsal-20270101`. The [public manifest](FROZEN-MANIFEST.json) contains hashes, not private resource IDs, SSH material or environment values. No approval.json, phase intent, registration, dispatch or new cloud resource exists at preparation.

Approve both bounded phases/cap increases/delegation to proceed through the protected gates, or keep them blocked. Source merges are separate. Passing copy evidence still needs a fresh production schema/backup admission and original-host adapter/gate review before a separate production repair approval request. Existing successful backup metadata is not a fresh restore. Live production integrations, patched-image client matrix, Safari's full Hub journey, Windows held/required and explicit DASH-006 owner acceptance remain open.
