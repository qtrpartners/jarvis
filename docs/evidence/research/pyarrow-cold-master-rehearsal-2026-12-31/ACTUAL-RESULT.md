# Actual one-authentication attempt — December31 UTC

**Failed during the sole initial SSH authentication.** The approved start is
consumed; no additional start or authentication retry is authorized. The clean
helper and three boot copies were created, but gcloud returned255 with
`Permission denied (publickey)` before the master existed. No copy was attached,
no root probe/payload ran, and no inventory, mask/write or model rehearsal ran.

This is distinct from the preceding expiry-PATCH/409 failure. The new key was
successfully registered and had3598.109 seconds remaining when authentication was
rejected. Exact-instance audit responses show **LOGIN=true and ADMIN_LOGIN=true**.
The trusted helper host keys were pinned. These facts do **not** establish why
public-key authentication failed. Audit login-profile contents are omitted, not
an observed empty key list. The actual offered-key fingerprint and guest SSH auth
journal were not captured; key propagation, PAM and other guest/client causes
remain unproved. The prepared GCP test captured the SDK failure but omitted the
verbose offered-key trace and guest auth journal needed to close that boundary.
That capture gap must be closed before another qualification attempt. No IAM weakening, alternate credential, SSH retry or new start
was attempted. The successful local master fixture remains local evidence only.

All eight exact create/delete operations are DONE without errors, with **zero
attach operations**. Helper/new boot and all never-attached copies are absent.
Independent absence passes **190.354269 seconds / ten observations**. Original
stopped/protected identities and every boot/data attachment/network/tag match the
baseline; the same idle batch has zero active executions. The exact task OS Login
key, local keys/new helper host alias, owned empty control directory and temporary
idle assertion are removed. No authenticated master ever existed to retain.

[Aggregate receipt](ACTUAL-RESULT.json) binds the restricted command, audit, key
and cleanup records without publishing their contents or infrastructure IDs.
The existing USD7 ceiling remains unchanged; the model retains all worst cases
atUSD6.9410019650 and is not a final provider bill. No remaining start is granted.

The earlier control-only inventory remains the sole expanded live inventory.
Feed/notebook targets, contents and persistent mappings remain incomplete, and
the native Linux write/preservation rehearsal remains unperformed. Production
and full DASH-006 acceptance are **not ready**. The finding remains OPEN and
existing incident deadlines remain unchanged. No production approval is requested.

Separately, PR173's first source candidate retained a Chrome native denial-deadline
failure. Candidate `0e8fc2465affde94d82cd5f361db3395182e11b6` adds per-request
status/timing/cancelled-stage evidence without changing the five-second aggregate
deadline, request timeouts or exact403 /403-or503 assertions.144 focused tests and
Ruff pass; new exact-head CI is running. This is diagnostic work, not proof that
the original timeout cause or the GCP authentication blocker has been resolved.
