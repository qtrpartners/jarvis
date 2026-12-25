# Empty-subscription staging bootstrap

This optional root prepares the private Jobs foundation when no Azure controller
VNet, dedicated controller/publisher identities or Entra owner group exists.
It fixes the environment to stage, creates separate 10.84/16 workload and 10.85/16
control networks, and hard-disables all jobs/start grants. The owner group's sole
initial owner/member is the explicitly supplied existing operator. No VM, public
listener, Bastion, VPN, new human account or broad operator role is created.

Plan first with Terraform 1.13.3 and the checked-in provider locks. Use an operator
directory with mode 0700, `umask 077`, and a private variable file. Protect the
root's authoritative `terraform.tfstate` and backup with mode 0600. A `-state`
argument used while planning does not relocate the default local state written
when applying a saved plan; verify the actual state location after apply. Never
put Azure credentials in variables or state. Initial
state uses the operator's protected filesystem because the subscription has no
backend yet; do not use this local bootstrap state for ongoing dispatch/release.
Retain it securely and migrate the resources to the existing stage root's reviewed
private AzureAD-authenticated backend before enabling jobs. Map the module state
and the control resources explicitly; never apply both roots to the same resources.

Review the full plan, costs, private operator/publisher access route, identity and
database-owner membership before apply. Register required resource providers
explicitly; this root disables provider-wide automatic registration. Premium ACR,
PostgreSQL, private endpoints and logs incur charges even while jobs are disabled.
Protected storage/database resources intentionally resist accidental destruction;
prepare a reviewed retirement/backup plan, not an automatic group-delete cleanup.

Next provision an approved private runner/VPN/Bastion route, mirror and verify the
immutable Azure image through a separate publisher, bootstrap Entra PostgreSQL
roles and class-specific profiles, review accepted ARM definitions, migrate state,
and enable through the established stage root. The zero image digest in this
foundation is unused because job count is forced to zero. It is never an accepted
runtime image. This root by itself is not native qualification.
