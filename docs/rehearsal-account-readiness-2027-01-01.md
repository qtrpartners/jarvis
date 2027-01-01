# Acknowledged account visibility and disposable recovery

Status: the owner approved and executed the replacement USD42 phase. Its
account-visibility gate passed an actual transient404, but the helper then
failed Docker29 config-ID verification before any copied-host preparation.
All scoped resources/access were removed or made inactive and ten cleanup
samples passed. See the [actual result and image-store correction](rehearsal-image-store-2027-01-01.md).
The consumed approval grants no new start. The earlier review below is retained.

The owner approved plan
`3f4ac31ee4101f7299620698e01a535414f5e2431337f8af8770db5f246f01f0`
under the USD 37 cumulative ceiling. It began January 1 at 20:48:32 UTC.
GCP acknowledged creation of the new host and watcher keyless accounts. The
watcher's immediate GET returned 404 at 20:48:38 UTC. The required-read failure
closed forward work; the probe account was never created. Later authenticated
GETs matched both create acknowledgements' exact uniqueIds, and both accounts
were deleted without replaying a create or delete. No VM, clone, firewall, grant,
bucket, job, SSH registration, authentication or application activation occurred.
The task's unregistered local key pair was removed. The corrected frozen final
observer completed ten fresh complete samples at least60 seconds apart without
a read gap or residue, before the22:48:32 UTC deadline. Every acknowledged
new-phase account request is reconciled. The final key-absence verifier ran in
that actual process. The [safe result and private evidence hashes](evidence/research/rehearsal-account-readiness-2027-01-01/ACTUAL-RESULT.json)
retain the failed rehearsal and successful scope-specific cleanup separately.
The two older unknown request outcomes remain unresolved; no estate-wide
cleanup certainty is claimed. All50 source checks passed before admission,
with two retained first failures and one successful replay per failed job.

The immediate GET was an unsuitable readiness gate for an acknowledged IAM
create. `maintenance_account_readiness.wait_for_account` now treats only an
absent GET as pending for at most 120 seconds. It reads only the exact acknowledged
new account and requires matching name, email, project and immutable uniqueId.
Other errors, changed identity/state, exhausted budget and late success fail.
The gate cannot create or mutate anything; no mutation is retried, no replacement
is authorized and the phase/create deadlines do not move. The actual one-use
operator invokes this source-controlled gate and retains its read events.

Verification comprises 64 source tests, including 18 new visibility-gate tests,
and 64 actual packet tests, including three operator handoff cases. They exercise
absence then matching visibility, persistent absence, identity drift, late
success, non-absence errors, missing acknowledgement and exact one-create use.
Ruff and diff checks pass. These tests do not establish cloud application or
containment qualification. All 50 exact candidate source checks remain a
separate admission gate.

The [frozen review packet](evidence/research/rehearsal-account-readiness-2027-01-01/README.md)
has SHA256
`04fc668d5edcac2ddc9e303d4cf38b8f77e2569404233485b44a2a1fdd083823`,
39 local assets, five maintained tooling inputs and the unchanged 21 runtime
modules at `715ea4a78c2cfab0b4c5fe1713c609dd07f0896e`.
Its one-use operator and actual operator tests are now frozen assets.

A proposed fresh phase retains the same resource envelope: five private VMs,
six vCPUs, 510 GiB; eight total starts, four native authentications, one task key,
three keyless accounts, five custom roles, at most 16 scoped grants, two task
firewall rules, a new state bucket and one 120-second probe/worker-loss test.
All original-host, database/secret, application-preparation, lease, failure and
cleanup restrictions remain. It uses the already published F460 image; no
registry copy, release dispatch, source merge or production deployment is included.

The consumed phase's full USD 5 reservation remains retained, even though it
created no VM. Prior reservations are USD 36.7938798050. A new USD 5 maximum
would require a USD 42 cumulative ceiling, with worst reservations
USD 41.7938798050. The USD 37 approval cannot authorize another phase.
The proposed start window is January 1, 21:15–22:00 UTC; complete within
120 minutes and by January 2, 00:00 UTC. Named owner approval must bind this
exact packet, new ceiling and retained historical uncertainty. No new start is
permitted before predecessor cleanup, candidate CI and fresh admission pass.

The production template's release-readiness operations checklist still requires
exercised forward repair and recovery. Main protection enforces PRs, the 50
Actions checks, up-to-date branches, resolved conversations and administrator
coverage; the solo-owner independent-review exception remains documented.
Copied-host preservation/boot/mount, fixed-image application activation,
worker-loss containment, production repair and client/owner acceptance remain
open. The critical finding deadline remains `2027-01-02T01:19:15Z`.
