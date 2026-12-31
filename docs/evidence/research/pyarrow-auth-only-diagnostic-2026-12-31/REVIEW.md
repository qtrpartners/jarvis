# One authentication-only diagnostic

**Prepared, unapproved and unstarted.** The previous one-start approval is
consumed. This review requests one disposable helper to capture the missing
authentication evidence. It does not retry inventory or repair qualification.

## What is known and what is missing

The [last approved attempt](../pyarrow-cold-master-rehearsal-2026-12-31/ACTUAL-RESULT.md)
failed on its sole initial SSH authentication before any production copy was
attached. The task key was registered and unexpired; the exact helper's LOGIN and
ADMIN_LOGIN policy checks allowed access. The actual offered-key trace and guest
authentication journal were not captured, so propagation, client selection and
guest/PAM explanations remain unproved. That capture omission must be closed.
All helper/copy resources and task access were removed, with 190.354269 seconds
of independent absence proof. The originals remain stopped and unchanged.

Separately, [PR173](https://github.com/qtrpartners/jarvis/pull/173) at
`0e8fc2465affde94d82cd5f361db3395182e11b6` has all **50 checks passing** in the
[exact-head snapshot](SOURCE-CI-SNAPSHOT.json). Its 144 focused local tests and
Ruff pass. The earlier Chrome five-second denial timeout remains an unresolved
historical failure; the passing candidate adds per-request diagnostics without
changing the deadline or denial assertions. The real production adapter and
independent failure supervisor are still unqualified. No merge is requested.

## Exact new scope

Register exactly one new task-only ED25519 public key with a one-hour OS Login
expiry before acquiring the helper, then read its exact fingerprint, presence
and expiry. This registration belongs to the operator's existing OS Login
profile; it is not a new per-instance IAM grant. Its use is limited here to the
single helper. No IAM role, password, PAM, key-provider, firewall or host policy
change is permitted. No key refresh, replacement key or registration retry.

Create one pinned Debian12 x86 **n1-standard-1** helper with one new **20GiB**
standard boot disk, private network only, no service account/scopes/public IP,
no restart, boot auto-delete and **300-second provider DELETE**. No production
boot copy or data disk may be created, attached, mounted, read or written. Verify
the helper numeric identity, sole boot identity/image, network and scheduling.

The [reviewed startup observer](auth_observer.py) runs as root on this new helper
only. It creates one exclusive SSH drop-in containing only `LogLevel DEBUG3`,
syntax-checks and reloads SSH. It observes the unchanged stock authorized-keys
helper, measures whether the exact task public key is visible, and captures
bounded, redacted SSH journal/auth-log tails and their hashes. It neither exports
the returned public-key list nor changes authentication policy. An unsupported
stock hook or failed logging/readiness check prevents the probe.

The observer publishes a small status envelope through this helper's guest
attributes every20 seconds; external reads are at least15 seconds apart and
host-key/final reads stay within10 total guest-attribute operations per minute.
This leaves headroom under Google's documented
[guest-attribute rate limit](https://docs.cloud.google.com/compute/docs/metadata/manage-guest-attributes).
Authenticated GCE metadata supplies the strict pinned host keys. These are
operator diagnostic observations, not a new authorization mechanism.

Only after a fresh, exact-observer status shows the task key visible and DEBUG3
enabled, make **one native `ssh -vvv` authentication probe**, explicit task key
and username, no agent/config/password/interactive fallback, through the existing
IAP route. The sole remote command is `/usr/bin/id -u`; there is no root command,
shell, payload, master connection or sudo probe. The native client does not call
`gcloud compute ssh` or mutate OS Login. Record the actually offered fingerprint,
client result and correlated helper auth outcome. Reserve at least60 seconds of
the helper lifetime before initiating this one probe; impose a local45-second
probe timeout. A refusal or missing readiness stops the phase, without retry.
Capture final helper status/serial/audit evidence before cleanup where available.

The [plan projection](PLAN.json) binds the private plan and all three assets
including the unpublished public key. The private key stays local mode0600 and
is never included in repository evidence. [Guards](diag_controls.py) write
exclusive key-registration, start and probe intents before their respective
actions; they reject a reused approval, changed code/plan, stale preflight,
unexpected identity/attachment, original resource, missing key/logging readiness
or stale observer. Plan-only guards never execute a cloud command themselves.

## Window, cleanup and cost

Creation only **17:30–18:00Z December31, 2026 (12:30–1 p.m. Indianapolis)**.
Complete cleanup and independent absence by **19:00Z (2 p.m.)**. Register the
bounded key only after explicit approval and remove it even if acquisition is
blocked. No automatic scheduling, retry, replacement or window extension.
The provider runtime limit initiates deletion and is not an exact billing timer;
the operator separately deletes the exact owned helper/boot and retains terminal
operation results. Check original stopped identities/attachments, the unchanged
idle batch and zero active executions. Verify helper/boot absence independently
for at least180 seconds. Remove only the task OS Login/local keys, custom
known-hosts file, IAP/probe processes and temporary task assertion, if any.
Missing reads or a delete request are not cleanup proof. Retain server execution
times separately from client/control-call latency. Uncertain source reads block
new work while positively owned task cleanup continues.

[Cost reservation](COST-MODEL.json): **USD0.049315080** incremental worst case
inside a **USD0.05 phase cap**, with the existing **USD7 cumulative ceiling
unchanged**. All earlier worst cases remain reserved: USD6.9410019650 plus this
phase totals **USD6.9903170450**. This includes two hours of20GiB disk, twelve
minutes of compute at the conservative USD0.10/hour allowance, and USD0.02 for
network/log/evidence. Recheck the live N1 rate and resource preflight before
acquisition. No prior unused reservation, credit or discount is reclaimed; this
is a planning ceiling, not a finalized bill or provider billing kill switch.
Existing production baseline/retention and ordinary development CI are separate;
no larger paid runner, new snapshot, retained copy or installation is included.

Local validation: **23 tests and Ruff pass**. Tests cover one-use intents,
scope/cap/freshness rejection, no production copies, exact helper lifetime,
native-only probe with no SDK SSH, guest key/logging/readiness gates, original
resource/unknown attachment cleanup refusal, constrained stock-hook arguments,
redaction and bounded publication. Fixtures make no cloud call and do not read
host auth logs. This is not proof that the startup observer works on GCP or that
authentication, inventory or native mask qualification passes.

Approval includes only one manual authentication diagnostic, the helper-only
logging startup, one one-hour key registration, manual operator delegation and
shortened notice at the stated limits. No production copy, original change,
inventory/write rehearsal, image publication, merge, deployment or acceptance
is included. The production finding remains OPEN, existing incident deadlines
remain unchanged, and production approval is not requested.
