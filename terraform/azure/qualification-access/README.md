# Temporary private qualification access

This independent root owns temporary access resources in the existing stage
control VNet. It creates two private x64 runners, each attached only to its own
existing controller or publisher identity, and no role assignments. VM NICs have
no public IP. SSH is allowed only from the Bastion subnet. Bastion Standard's
authenticated gateway enables native SSH/SCP and an operator SOCKS tunnel; do not
expose notebook, database or VM SSH ports directly. The egress public IP belongs
to NAT, not a listener.

These trusted operator/build runners use normal VNet/NAT outbound access to
install tools and fetch tested artifacts. They are separate from the deny-by-
default worker runtime subnet. Do not run unreviewed research on these hosts.
Transfer the scanned CI Azure image through the publisher and verify its archive
and image hashes before mirroring to ACR. Never copy a GitHub token, Azure CLI
cache or developer credential onto either runner. Human owner database/bootstrap
traffic uses the native CLI through the encrypted tunnel; deployed work uses its
attached identity only.

Bind the archive's config blob digest and source label to the CI receipt, then
record the immutable ACR digest after publication. Docker's legacy store reports
a config digest as image ID; the containerd store can report a manifest/index
digest. Verify the matching OCI objects rather than equating these different IDs
across hosts. Retain the archive SHA-256 and both digest kinds explicitly.

Use the verified `Standard_D2as_v4` East US allocation (two 2-core/8-GiB VMs fit
the subscription's four-core family quota), a pinned stable Ubuntu x64 V2 image,
and an individual temporary SSH public key. Keep the private key and local access
state in the operator directory with mode 0700/files 0600. This short-lived access
state is separate from the persistent platform state and is not a dispatch state.

Verify `Microsoft.Compute/EncryptionAtHost` is registered before planning an
apply. The selected SKU reports host-encryption support, but a new subscription
can leave this feature unregistered. Register that feature and refresh the Compute
provider explicitly; this root disables automatic provider registration. Feature
registration does not provision compute or grant an operator role.

Review/apply a saved plan and retire this root's resources within twelve hours.
The expiry tag records that deadline; it is not a provider-enforced TTL. Confirm
the access root owns no persistent data, then use its exact state to plan/destroy
only these temporary VMs, NICs, NAT, Bastion and related resources. Preserve native
receipts separately. Do not delete the containing resource group or workload
foundation. Unattended monthly Bastion would exceed the approved $250/month
combined ceiling, so it must not remain provisioned after qualification.
