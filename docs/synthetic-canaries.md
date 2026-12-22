# Synthetic canaries

For incident triage, ownership, stop conditions and recovery acceptance, use the
[operational runbooks](operational-runbooks.md).

P6.4 implements an opt-in GCP recurring DAG, `platform_canaries`, every 15 minutes.
It starts paused, has no catchup or retries, permits one active run, and has a
seven-minute run deadline (six-minute task deadline). Activation and live
qualification are environment work. No live cloud execution or notification was
performed during implementation. AWS/Azure canary backends remain parity work.

Each obligation uses a fresh UUID and a dedicated Cloud Run Job, with one task,
no provider retries, 1 CPU/512 MiB and a 90-second backend deadline. This bounds
compute to 96 starts/day per enabled environment, at most 8,640 CPU seconds/day
before startup/billing overhead. Review cost against actual billing. The controller
waits at most 180 seconds for execution and polls logs six times with bounded API
calls. Airflow's outer deadline bounds unexpected SDK delays. A late/failed run
never creates catchup work or a second automatic execution.

| Check | Success evidence |
| --- | --- |
| Object I/O | Worker writes and reads its synthetic JSON; controller reads the same current-run payload and deletes the object |
| Secret access | Successful worker reads and compares the dedicated Secret Manager public test sentinel; absent/wrong/inaccessible values fail |
| Batch | Current Cloud Run execution reports exactly one succeeded task and no failures/cancellations |
| Remote logs | Controller reads the current UUID's receipt from the worker's scoped Cloud Logging view within the bounded poll window |
| Notebook tunnel | HTTP request through an operator-provisioned loopback SSH forward returns the expected Jupyter `/api/status` schema, without tokens, proxies or redirects |

All object paths are `gs://<scratch>/canaries/<uuid>.json`. No market data is
queried or fabricated. The worker bypasses the business publication harness:
no raw/derived objects, business `_SUCCESS` markers, business job-attempt
metrics or service-objective denominators. Scratch lifecycle expiry is the
fallback for leftovers after a terminated controller; failed deletion makes the
object check fail. No broad deletion/listing or business prefix cleanup occurs.

The new worker service account can access only the synthetic scratch prefix,
`jarvis-<env>-canary` test secret and log writing. The controller receives scoped
scratch access, canary-job execution/view and the canary-only log view. Existing
control operation-reader/log-writer grants are reused. No database, vendor
credential or market-data bucket grant is added to the worker. The public string
`jarvis-synthetic-canary-v1` is deliberately stored as the secret value in Terraform;
it is test data, never an authentication credential. No real secret is needed.

## Environment activation

1. Review/apply the GCP Terraform plan with an approved immutable
   `application_image` containing P6.4. The dedicated canary definition is managed
   by Terraform; normal business-job image promotion does not update it. Review
   the canary image on each release. Deploy the updated control image and DAGs.
2. Set `RP_CANARY_BUCKET` from the live root's `synthetic_canaries.bucket` output
   in the approved control environment. Existing `RP_PROJECT_ID`, `RP_ENV`,
   `RP_REGION` and `RP_CLOUD=gcp` identify the same environment. Compose and the
   deployment configuration allow these non-secret references.
3. Provision an approved SSH forward to the private notebook's port 8888 **inside
   the Airflow task's network namespace**, bound to `127.0.0.1` on a chosen
   unprivileged port. Set `RP_CANARY_NOTEBOOK_TUNNEL_PORT` to that local port.
   A host-only loopback forward is not visible inside a normal Compose container.
   Use the existing operator identity, host-key verification and network controls;
   this implementation grants no control-to-notebook SSH access and opens no
   public notebook port. The readiness check exercises a provisioned forward;
   it does not establish SSH, test fresh SSH authentication or notebook kernels.
   Missing/unconfigured forward fails. Intentionally stopped notebooks require
   operator disposition; synthetic warnings do not redefine P6.3 availability.

   The optional `canary-tunnel` Compose profile provides a status-only adapter in
   the scheduler network namespace. It connects to an operator-owned SSH Unix
   forward at `/run/jarvis-canary/notebook.sock` and exposes only `/api/status` on
   loopback at `RP_CANARY_NOTEBOOK_TUNNEL_PORT`. Other notebook API paths,
   redirects, missing sockets and oversized responses fail. The socket directory
   is mounted read-only, and the adapter runs as UID/GID 50000 with no extra
   capabilities. SSH credentials remain on the operator machine. Provision the
   host directory/socket permissions before enabling this profile; monitor both
   operator SSH legs and remove the profile/socket when retiring the forward.
   The adapter health check tests its listener; backend readiness is a separate
   canary result, so a notebook outage does not restart the whole control stack.

   A default-deny notebook can opt into `notebook_private_platform_access` with
   the explicit `199.36.153.4/30` TCP/443 allowance. It creates private records
   only for the regional Docker registry, Storage, Logging, Monitoring and Secret
   Manager hosts. Other egress remains denied. Review these exact DNS names and
   the VPC-wide effect before applying; source/database access remains separately
   governed. Starting a stopped notebook adds VM runtime cost for the duration
   of recurring canary qualification.
4. Unpause `platform_canaries` in staging and inspect the first full run. Validate
   actual object/secret/IAM/remote-log behavior, elapsed timing and Jupyter response.
   Stop the forward and revoke a test permission in a controlled exercise to
   verify failure/recovery. P6.6 owns broader failure drills.
5. Inspect the P6.3 runtime board and warning policies. `canary_result` has only
   the five bounded `canary` labels and numeric 0/1 values. Results go directly to
   scoped Cloud Logging `global` resources, avoiding reliance on Airflow's
   stdout wrapping. Current-run UUIDs occur only in synthetic receipts/object
   paths, never metric dimensions. Provider errors, secret values and notebook
   response contents are not logged. Result-delivery failures fail the task.

A failed observation warns via the existing operations-email channel; each
never-created or absent result series also warns after 35 minutes. All new
policies use `platform_alerts_enabled`, which defaults false and retains the
explicit critical-channel activation gate. A paused DAG or broken result writer
therefore cannot silently establish health. When activating these policies,
review both DAG scheduling and the notebook forward. Missing-series alerting
can fire for a deliberately paused DAG, so document maintenance disposition.
Native query/ingestion delay and actual warning delivery must be measured in
staging. Dashboard counters count observations, not distinct incidents.

Critical paging destination selection and live routing tests remain deferred at
the user's request. Synthetic outcomes never establish P6.1 compliance, successful
restore/rollback or delivery acknowledgement. Retain reviewed live exercise
records outside the repository; code tests and mocked SDK responses are only
local functional evidence. Next plan item is P6.5, operational runbooks.
