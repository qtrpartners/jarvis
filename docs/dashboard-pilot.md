# DASH-006 dashboard integration and operating acceptance

The owner [withdrew both mandatory five-day pilots](pilot-requirement-removal-2026-12-28.md)
on December 28, 2026. DASH-006 requires integrated technical evidence and explicit
research/security/data/operations acceptance, with no minimum duration, day count
or January 4 wait. The 14:00–15:00 observations and 15:10 review prompts are
cancelled. The editor acceptance scope remains independent.

## Qualification and release subject

Human-approved #154 and #156 are integrated in order. Fixed-host and private-TLS
load, clean-host/registry recovery, release controls, idle/reconnect and the full
unaccelerated engineering rehearsal pass. Approved CI correction #157 is merged;
reviewed main `86dc672` passed all 46 checks after a retained functional-timeout
replay. PR #158 contains evidence, diagnostics and project-plan updates; its
current checks and ordinary review remain applicable before integration.

Freeze the reviewed source revision, immutable image/profile/lock, app release,
audience/data bindings and exact provider/host/registry/ingress identities for
acceptance. Review the [measured GCP qualification](dashboard-gcp-qualification-2026-12-28.md)
and [release evidence](dashboard-release-qualification-2026-12-28.md), including
retained failures and the scope of each measurement. Re-run a technical gate only
when changed code/configuration, a failure or unresolved finding warrants it;
the duration withdrawal does not qualify an untested subject or provider.

## Technical operating rubric

Use only the reviewed synthetic fixture. Exercise publish/status and authenticated
readiness before activation; stable URL access for direct/group viewers with the
author workspace stopped; independent widget state; denied third-user/copied routes;
current membership/data revocation; failed candidate preserving the working release;
successful update, rollback and unpublish. Check bounded overload, cancellation,
idle/absolute leases, cleanup and retained charges. Independently restore registry
and replacement host under current authority and reproduce the reviewed metrics.

Keep the existing numeric gates: ten viewers with one in-flight query each;
120-second cold readiness; two-second warm p95 on the fixed host; 30-second query
timeout; five-second active-session revocation; registry RPO five minutes and
service RTO 15 minutes. Shared-runner functional CI supplies no capacity acceptance.
Keep 900-second absolute leases and the declared resource/admission/query limits.
Qualify the declared browser/client and provider matrix under DASH-006/REX-008;
GCP synthetic evidence does not establish AWS/Azure or production support.

Retain source/image/configuration/policy identities, actual timings, aggregate
results, failures and exact cleanup readbacks. Exclude source contents, query rows,
widget payloads, credentials and private browser state. Stop owned viewer processes
and reconcile owned resources after each bounded qualification. Preserve release,
source/audit retention and legal holds. Failed gates remain failures.

## Owner decision and resources

Joshua Myers reviews the actual retained dashboard evidence and records explicit
research/security/data/operations acceptance through normal review, without waiting
for dated observations. No decision is supplied by the duration withdrawal. Normal
release controls, full relevant CI and distinct production/provider decisions remain.
The legacy five-day launch/review packet and its acceptance prompt are historical;
they must not be used to reintroduce a mandatory calendar or manufacture acceptance.

The exact GCP deployment, `dash005.jarvis.internal`/wildcard hostname and
[scoped private TLS reference](evidence/research/dash005-gcp-2026-12-28/tls-reference.json)
remain approved. The [revised estimate](dashboard-pilot-cost-readiness-2026-12-28.md)
removes five unused compute/IP hours and models USD 7.9835; the USD 11 allocation,
USD 25 total, USD 5 cleanup reserve and USD 9 uncommitted allocation are unchanged.
No new cloud run follows from the withdrawal. The VM remains stopped. Retention
cleanup remains scheduled for January 12, 19 and 27; no retention is shortened.
