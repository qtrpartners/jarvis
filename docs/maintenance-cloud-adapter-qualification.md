# Real control-plane adapter and independent supervisor

This successor implements Google REST operations and a separate GCE supervisor for
isolated qualification. It does not enable production: the existing protected
promotion/runner gate still raises before production credentials, and the new
adapter independently rejects production scope. Original-host offline repair and
application activation remain separately reviewed transactions.

The January1 GCP attempt reached three actual native entries and one role
preparation, then falsely rejected the supervisor heartbeat at the next
preparation. During that lookup a new five-second slot was published, but the
reader retained its original slot pair; pulse timestamps were also rounded down.
Both worker and independent supervisor contained the preparation failure. The
intended post-submission worker-loss/cancellation exercise was not reached.

The correction records actual pulse times, retains the first immutable pulse
within a slot, and refreshes slot selection after each read. It searches the
three keys needed to cover the unchanged ten-second freshness bound. It considers
at most six distinct keys and accepts a heartbeat only within a five-second
lookup budget. A slow return cannot authorize forward work; the adapter also
rechecks the full mutation request reserve afterward. Exact scope/identity, future/expired-record denial,
immutable intents, no mutation/authentication retry and production gates remain.
The recorded slot-boundary timing has a deterministic regression test; these
source tests do not qualify a new GCP attempt or extend a resource lease.

The subsequent attempt failed before worker preparation: the first worker and
observer storage GETs timed out in TLS handshake, without an HTTP response.
Later strict TLS and matching child-process reads passed; the historical network
cause remains unresolved. Bodyless provider GETs now tolerate one transport
timeout with the same request and bearer, inside one 30-second acceptance budget.
The second socket timeout receives only the remaining budget. A slow socket can
return later, but its result is rejected; this is not an OS-level hard timer.
Writes, HTTP errors, redirects, certificate failures and other network errors are
never retried. Native authentication and immutable state writes remain single-use.
Both transport attempts are privately captured, including bounded exception type,
cause type, errno and TLS-handshake classification without arbitrary error text.
Heartbeat freshness and its five-second acceptance budget are unchanged, so a
recovered read that consumed that budget cannot authorize a forward mutation.
This is bounded read recovery, not proof that the underlying TLS route is fixed.

The package-recovery GCP attempt subsequently passed all twelve native actions
and actual fixed-version checks, then submitted one probe and killed only its
worker. The independent watcher canceled the owned execution and stopped all
roles, but its verifier timed out: Cloud Run returned a cancelled-before-start
execution with no completionTime. Its current generation instead had one canceled
task and a Completed/CONDITION_FAILED/CANCELLED condition. The frozen attempt
remains failed verification; later local interpretation does not qualify it.

Cancellation is now terminal only with a single explicit Completed cancellation
condition, matching positive generation/observedGeneration, no reconciliation or
running/succeeded/failed tasks, and all desired tasks canceled. Missing, partial,
stale, contradictory or malformed evidence remains active. Ownership UID/token/
image checks and operation receipts remain required, and a canceled execution
still cannot pass the successful-probe gate. References:
[execution fields](https://docs.cloud.google.com/run/docs/reference/rest/v2/projects.locations.jobs.executions),
[terminal condition states and cancellation reason](https://docs.cloud.google.com/run/docs/reference/rest/v2/Condition).

The adapter uses exact VM/boot disk IDs, private network/metadata/service-account
bindings, absolute provider stop deadlines, a pinned image and exact Cloud Run
job UID/template. It prepares all roles before activation. Image-only job PATCH
uses the current etag and retained template. Every mutation gets an immutable
intent first. Compute request UUIDs support read-only reconciliation after lost
replies; mutations are never blindly resubmitted. Probe submission occurs once;
execution cancellation requires matching parent, UID, token and immutable image.
Missing operation receipts or foreign/incomplete inventories cannot establish
containment. An error response is not logged with private configuration content.

GCS journal objects use ifGenerationMatch=0. A fresh supervisor heartbeat is
required for forward work; an abort tombstone stops further mutations. The worker
has an independent heartbeat thread. The supervisor runs on its own separately
bound GCE VM and uses that VM's metadata credential, not an operator key/session.
It only stops the three scoped VMs and cancels a positively owned execution.
Independent stops run concurrently so an active probe is not delayed behind
serial shutdowns. It requires all operation outcomes resolved, roles stopped and
all executions inactive across at least180seconds/ten observations. State loss
still permits separately journaled, identity-checked emergency stops, while
unresolved state keeps containment unverified. It never treats a stop request as
readback success or accepts a production release.

The native connector polls measured guest key visibility/stock-hook readiness and
strict authenticated GCE host keys before one explicit-key authentication per role.
It isolates the initial SSH/proxy session, retains the offered/accepted key trace,
and thereafter disables proxy/authentication fallback. A missing master never
triggers a reconnect. Each host action preserves private local stdout/stderr and
its timed outcome. Both live entry points require a verified private provider
trace sink before RPCs. Captures include bounded failure responses with bearer
redaction; supervisor trace chunks and a manifest are exported to the new private
lease bucket before cleanup. The separate host capsule checks its own GCE ID **and name**;
production names cannot run this qualification capsule even if directly invoked.

The host capsule uses the actual patched image in fresh isolated version-probe
containers, not the production application stack. It verifies offline unit masks,
refuses unknown daemon preimages or retained auto-restart policies, restores only
stock Docker/containerd units, and leaves application units masked. Preparation
must complete before activation. Containers use no network, no bind mounts,
read-only root, dropped capabilities and restart=no. Actual container versions
must be Airflow3.3.2/PyArrow26.0.1/Arrow C++26.0.1. No runtime environment values,
production configuration, database, notebook or backup contents are needed.
This validates the real provider/runtime control path, not original application
migration, mounts, repair activation or production business acceptance.

The qualification-only runner supports a reviewed worker-loss fault after exactly
one job submission and durable operation receipt. It records the fault then sends
SIGKILL only to its own worker. The separate supervisor must still cancel the owned
execution, stop every role and collect independent readback. This behavior cannot
be selected through the protected production entry point.

Local qualification includes the real JSON/HTTP serialization boundary and a real
worker SIGKILL with a separate supervisor process. The provider service is a
loopback fixture and its policy clock is accelerated; those results are not live
GCP evidence. Other controls cover stale heartbeats, wrong identities, mutable or
forbidden image pins, resource/configuration drift, foreign executions, lost
submission replies, journal immutability, redirects, retained container restart,
mask preservation and native no-fallback behavior. Existing cold-repair, runner
and protected-source regressions remain in the focused suite. Ubuntu host-CLI CI
runs the new tests explicitly, without installing a new runtime dependency.

Live qualification needs a fresh owner-approved resource/IAM/cost lease. Earlier
rehearsal starts are consumed. No new GCP resources, key registrations, role
bindings or live fault exercises are authorized/performed by this source change.
The security finding stays OPEN; source merge, original repair/deployment and
full DASH-006 acceptance remain separate. Source/model/native-copy evidence is
retained at its original commits and is not relabeled as qualification of these
new modules.

A read-only real-provider preparation check confirms the operations-list names/done
projection. A nested metadata/name/uid projection returns400; this failed read
is retained privately. The published operation metadata type is an Any payload. The runtime
reads full metadata only for the new isolated scope and checks name/UID against
the frozen lease. No existing production environment/configuration values were
read to validate that schema. API references: [RunJob](https://docs.cloud.google.com/run/docs/reference/rest/v2/projects.locations.jobs/run),
[CancelExecution](https://docs.cloud.google.com/run/docs/reference/rest/v2/projects.locations.jobs.executions/cancel),
[Operations.List](https://docs.cloud.google.com/run/docs/reference/rest/v2/projects.locations.operations/list).

The live setup revealed a registry prerequisite: the verified maintenance digest
exists in the staging research repository, while its unpromoted production digest
and tag are absent. Isolated qualification jobs and fresh-host capsules therefore
also accept that staging repository with an immutable digest, with or without a
tag. Production-job subjects retain their exact tagged production-reference rule,
and both production gates stay closed. This permits qualifying the staged bits
before a separately approved production promotion, without publishing or copying
an image as a qualification workaround. Any cross-project repository readers,
including Cloud Run's existing service agent when needed, require a newly reviewed
resource/IAM lease and cleanup ownership; this source change adds no grants.
Source/registry existence checks and a real successful job-readiness operation are
prerequisites before starting qualification VMs. Production-registry availability
and deployment readback remain separate release evidence after promotion.
