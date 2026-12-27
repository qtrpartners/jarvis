# Azure module -- read this before choosing Azure

P7.4 has an [initial Container Apps Jobs contract and migration sequence](../../docs/azure-container-apps-jobs.md).
The new client is tested offline; this module still provisions the legacy ACI path
and no native Container Apps Jobs acceptance is claimed.

Azure is the weakest of the three paths in this project, and it is worth knowing
why before you commit.

**No first-party Container Apps Jobs operator.** Airflow's Azure provider has no
operator for Container Apps Jobs, which is the closest Azure equivalent to Cloud
Run Jobs. `dags/_providers.py` therefore dispatches to **Azure Container
Instances** via `AzureContainerInstancesOperator`, which is stable and
long-standing but is a different service:

* cold start is slower (typically tens of seconds, sometimes minutes)
* there is no persistent job definition, so the image tag travels in the control
  node's env file rather than in a definition `ctl deploy` updates
* there is no native per-execution timeout; guard with `execution_timeout` on
  the Airflow task

**If Azure is your primary cloud**, the better long-term shape is Container Apps
Jobs driven by a thin `BashOperator` wrapper around `az containerapp job start`,
or an AKS cluster with `KubernetesPodOperator`. Both are more work than the ACI
path scaffolded here.

**What does work cleanly**: storage (adlfs speaks `abfs://` through fsspec like
any other backend), Key Vault as the Airflow secrets backend, WASB remote
logging, Postgres Flexible Server, and managed identity for credential-free
access. Data, logs, scratch, and backups use separate private containers and
container-scoped role assignments. The control identity uses the dedicated
Azure Container Instances Contributor role plus subnet-scoped Network
Contributor—not general resource-group Contributor—so it cannot bypass storage
data-plane boundaries through storage management. See
[`docs/storage-classes.md`](../../docs/storage-classes.md). Those are the same
shape as the other two providers.

The new private Jobs environment is isolated under [jobs-platform](jobs-platform),
with explicit [live Azure roots](../live/azure) and an
[operator workflow](../../docs/azure-container-apps-jobs.md). Its execution
selector is opt-in and its initial foundation does not create start authority.
