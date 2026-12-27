# Stage tracking service

JPR-021 uses a separately pinned MLflow 3.18.1 image and its own frozen lock.
The dedicated private VM, PostgreSQL instance and `mlflow` / `mlflow_auth`
databases do not share Airflow metadata or the JPR-030 notebook host.
`terraform/live/gcp/stage/tracking` has a separate state prefix; it only owns
tracking resources. Normal operation disables image publishing by the runtime
identity. GitHub's protected staging publisher owns publication.

The SQL Proxy uses attached identity and encrypted private-IP connections.
The server binds loopback and uses MLflow basic authentication through IAP/SSH.
Default permissions are `NO_PERMISSIONS`, unknown routes fail closed, auth caches
are disabled for prompt revocation, and server-side job execution is disabled.
The numeric Secret Manager version is pinned; secrets are loaded in memory and
rendered only to an owner-readable tmpfs config. Existing administrators need no
bootstrap password in that config after restart. `joshua-myers` has a distinct
credential in `jarvis-stage-mlflow-joshua`; neither database nor admin credentials
are exposed to notebook clients. Credentials stay out of image layers and argv.

Cloud SQL retains fourteen daily backups and seven days of PITR logs. Artifact
storage is private, versioned, held for seven days and soft-deleted for thirty;
only versions noncurrent for more than ninety days are lifecycle candidates. Active
artifacts never expire merely because they are old. `backup.py capture` copies
exact generations to a separate, thirty-day-held backup bucket and publishes a
complete hash-bound inventory only after every copy's checksum and size match.
The backup bucket's ninety-day lifecycle is separate from live artifact retention.

`backup.py restore` accepts an exact retained manifest/hash and writes exclusively
to a separate recovery bucket; configuration requires a distinct database proxy
and HTTP listener. Recover metadata/auth from an identified Cloud SQL backup to
a separate instance, restore artifact generations, start the same immutable
service digest against those copies, and verify named-user access, experiment,
run, parameter, metric, input/run references and artifact hashes. Remove only
the identified temporary recovery resources after validation.

`retention.py` reports candidates by default. Its daily `--apply` mode uses the
pinned MLflow GC implementation, limited to at most 100 explicitly deleted runs
older than thirty days. Active, recent, held (`jarvis.retention_hold=true`) and
registered-model-referenced runs are excluded. Experiment definitions are retained.
Durable backups precede collection. A failed/bounded backup or GC is visible in
its systemd unit and journal; do not represent a dispatched action as success.

Tests use synthetic data and mock cloud infrastructure. Native deployment and
recovery evidence are recorded separately; implementation alone is not live proof.

Upstream contracts: [authentication](https://mlflow.org/docs/latest/auth/),
[server architecture](https://mlflow.org/docs/latest/self-hosting/architecture/tracking-server/),
and [CLI / garbage collection](https://mlflow.org/docs/latest/api_reference/cli.html).

The artifact lifecycle clock starts when a version becomes noncurrent, so a
long-lived artifact is not immediately eligible when replaced. See Google
[noncurrent version lifecycle rules](https://docs.cloud.google.com/storage/docs/lifecycle).

Choose a successful SQL backup and a complete artifact inventory covering it,
then validate the original input/result hashes. The native drill used immutable
fixture artifacts; it does not qualify atomic recovery of concurrent replacements
or establish a full-service RPO/RTO.
