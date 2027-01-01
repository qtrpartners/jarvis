# Corrected disposable original-host rehearsal

Status: executed and failed before copied-host preparation. Both compact VM
creates passed, but the helper omitted Docker's nftables prerequisite. The
frozen final wrapper also conflicted with required key removal. See the
[actual failure and supplemental cleanup evidence](evidence/research/corrected-copy-rehearsal-failure-2027-01-01/ACTUAL-RESULT.md)
and [separate prerequisite/audit correction](rehearsal-prerequisites-2027-01-01.md).
The review below preserves the original phase's intended scope; that phase is
consumed and grants no new start. No original production hosts were changed.

The [review packet](evidence/research/corrected-copy-rehearsal-preparation-2027-01-01/README.md)
freezes plan SHA256
`b3bee8ed2fa0241d9ca91659d243d7840fb324b33e2121a5a4ce93cf09f4d688`,
37 local assets, the original 21 runtime modules at
`715ea4a78c2cfab0b4c5fe1713c609dd07f0896e`, and two corrected tooling files.
The [full runbook](evidence/research/corrected-copy-rehearsal-preparation-2027-01-01/MANUAL-RUNBOOK.md)
contains the resource, identity, preparation, application, containment and cleanup
sequence. Private baseline/configuration/key files remain outside the repository.

## Changes and retained limits

The operation reader GETs acknowledged operations by exact scope/name/numeric ID
and request UUID. Unacknowledged writes use complete paginated requestId lookup,
without timestamp filters. Empty lookup remains unknown acceptance. Identity
drift, pending/error states, repeated cursors, duplicate records, incomplete pages
and malformed/special-file receipts cannot certify cleanup.

The real operator dispatcher writes an exclusive Compute intent before the HTTP
call and retains its matching acknowledgement. The forward guard and final
observer consume that journal. After a worker launch, the final observer also
requires scope/hash/count-verified worker and independently exported supervisor
traces. This covers mutations issued outside the manual operator process. A killed
call without a response is reconciled through its original request UUID.

The final observer requires forward work to be durably closed and the exact phase
identity to match. Ten complete observations must be at least 60 seconds apart;
read gaps reset the streak and samples completing beyond the deadline cannot
count. Missing actor exports or unresolved new writes block a cleanup pass.

The fresh compact helper/watch bootstraps are 105,665 and 102,619 bytes. Their
embedded file bytes and launch commands are unchanged. Decompression is bounded
and verifies exact size and digest. This is an experimental mitigation: neither a
provider payload-size threshold nor resolution of the internal RPC deadline is
claimed. Old task metadata is not reused.

The application image is the already published production-registry F460 digest
from protected run 53155920976. No registry copy, proposal, private release merge,
workflow dispatch or image rebuild is included in the new resource phase.

## Bounded phase awaiting named approval

- Owner/release decision: `joshuamyers22`.
- New namespace: `jarvis-forward-120ed1fa`; new local key is unregistered.
- One GCP phase, maximum 120 minutes including cleanup; no replay or replacement.
- Five private VMs, maximum six vCPUs and 510 GiB of copied/helper disks.
- Eight total VM starts, four native authentications with one one-hour task key.
- Three keyless accounts, five custom roles, at most 16 scoped temporary grants,
  two task-only firewall rules, one new state bucket and one 120-second probe job.
- All roles prepare before application activation. Applications use isolated
  fixtures; original database/secret payloads and notebook contents are excluded.
- One intentional worker SIGKILL, exact owned-probe cancellation and independent
  containment; source, configuration and data-mount preservation remain gates.
- New reservation: USD 5.00 maximum. Retain USD 26.7938798050 from all prior phases;
  combined worst reservation USD 31.7938798050 under a proposed USD 32.00 ceiling.
- Start January 1, 2027, 18:00–21:00 UTC, ending before the earlier of start plus
  120 minutes or 23:00 UTC. Creation ends at start plus 30 minutes, role stop at
  plus 90 minutes, with the final 30 minutes reserved for cleanup.

The previous ceiling was USD 27 and previous starts are consumed. The broad task
request does not specify this higher ceiling or the exact new frozen resource
window. Named approval must bind this concrete packet before a start. Approval
does not waive passing candidate CI, fresh containment/namespace/quota/registry
readbacks, a full remaining window, or exact asset verification.

Two previous request outcomes remain unresolved. The owner must explicitly
acknowledge that history; a new-phase pass will not claim complete estate-wide
cleanup certainty. Fresh reads verified six prior acknowledged operations
DONE/error-free and retained unknown acceptance for both unacknowledged requests.
The critical finding remains OPEN with its recorded deadline
`2027-01-02T01:19:15Z`; no extension or production activation is authorized here.

## Verification and release controls

Local coverage comprises 37 new portable source tests, 60 actual packet tests and
288 existing recovery regressions. Two existing socket tests initially hit sandbox
socket-binding restrictions and passed outside the sandbox. Ruff and syntax
checks pass. These results do not establish cloud qualification. Candidate-head
CI is required separately before execution.

Fresh GET-only GCP admission reads at 17:44 UTC verified the originals remained
stopped/protected/unchanged, the new 23-endpoint namespace was absent, the prior
rehearsal namespace had no observed residue and the patched registry image was
present. Quotas had room for the bounded envelope; current public N1 unit pricing
was refreshed at 17:49 UTC. Repeat admission immediately before execution.

GitHub main protection was enabled and read back: require PRs, all 50 source CI
contexts from GitHub Actions, an up-to-date branch and resolved conversations;
enforce for administrators; forbid force pushes and deletion. Main remained at
`3e26d6b8e77abf7ffded6d59c04c6fe9a3177580`. The only eligible collaborator is the
solo owner, so approving-review count is zero with no mandatory CODEOWNERS review.
This documented exception avoids self-approval deadlock. Separate named protected
production approvals remain required. Other GitHub template gaps remain separate.

## Acceptance and stopping rules

Preparation is complete only with frozen asset/runtime/tool hashes, passing local
and candidate-head CI checks, concrete lease review and current release controls.
Live qualification additionally requires actual original-copy offline inhibition,
inhibited boot, exact configuration/data-mount preservation, fixed-image retained
control/feed/Jupyter commands, fixture health, intentional worker loss, exact
owned-execution cancellation and independent containment/cleanup evidence.

The first required failure ends forward work. Preserve its actual result, contain
and clean only positively owned new resources, and reconcile uncertain operations
without mutation replay. A failed write, missing receipt, changed original,
expired window or exhausted resource reserve cannot be turned into a passing run.
No production gate, client matrix cell, Windows support or DASH-006 acceptance is
closed by preparation or by a passing disposable-copy rehearsal alone.
