# Private Container Apps Jobs foundation

Use the isolated [dev](../../live/azure/dev), [stage](../../live/azure/stage) or
[prod](../../live/azure/prod) root. Start with `enable_jobs=false`; it provisions
private networking, registry/storage/vault, identities and Entra-only admission.
Enable definitions only after private publishing, owner bootstrap and profile
review. No password or token is a Terraform input/output.

The [operator runbook](../../../docs/azure-container-apps-jobs.md#private-deployment-and-integrated-workflows--2026-12-24)
covers the concrete order, costs to review, contract snapshots, dispatch authority,
durable intent and remaining native acceptance. This module does not replace the
legacy Azure VM/metadata state or claim production parity.

Offline checks use Terraform 1.13.3 and the committed AzureRM 4.64 lock:

```sh
terraform init -backend=false -lockfile=readonly
terraform validate
terraform test
```
