# Dashboard proxy authority delivery follow-up

2027-01-02; source delivery for TEAM-001/002/003, synthetic qualification only.
Current protected-main checks remain required; no deployed acceptance is claimed.

Repeated fixed-budget ten-viewer CI diagnostics showed an authorized dashboard
route with no widget, healthy query workers, and later idle expiry. Other already
open viewers could lose their output stream without a query-worker failure.
Inspection identified a missing transient-capacity path in the proxy: native Hub
authority has a five-second bounded lane, while the proxy used a two-second
client timeout and converted every transient HTTP503 into terminal HTTP403.
Fatal asset authorization or socket recheck failures could therefore strand a
healthy viewer. Existing runtime-query retry handling did not cover this proxy.

The proxy now gives read-only authority GETs one original five-second total
budget, with at most six fresh native attempts for HTTP503 and bounded short
backoff. It never retries a permission denial, malformed/mismatching binding,
transport failure or arbitrary status. Every new request/event rechecks current
native permissions; no positive authorization is cached across requests. The
existing one-request handshake marker remains local to that handler.

Widget activity POSTs use the same native budget but are never retried. The
authority worker/queue sizes, cold120-second, warm two-second and existing
revocation tests remain unchanged. Socket authority failures now emit only the
existing bounded error-class/stage/status diagnostic before closing.

Four new regression cases failed on the previous proxy and pass with the change:
capacity then allow, capacity then deny, repeated capacity, and exhaustion of the
original total deadline without renewal. The broader boundary/runtime/timing
subset passed **41 tests**, and Ruff/mypy passed. Fresh hosted browser checks on
this source head must establish whether the delivery failure is resolved.

The next hosted Firefox run reached readiness for all ten viewers, then failed
on a final query receipt with `finish_authority:ResearchError` and native HTTP503
capacity rejection. Reassessment increases only bounded capacity attempts from
three to six, both for read-only proxy checks and existing idempotent query audit
events. Audit retries retain the same event/query identity and native SQL rights
checks. Original total deadlines, worker/queue sizes and all acceptance thresholds
remain fixed. New burst tests require four rejected attempts to drain before
success; unchanged deadline/denial cases still close. This is not a retry of widget
activity, source edits, execution, run submission or repository mutations.

With the six-attempt correction, the fresh Firefox load gate passed. Chrome
reached all-viewer readiness but one preload input changed the slider without a
new visible result; all ten sessions remained running and worker failure counts
were empty. Reassessment adds bounded per-page widget-response/socket counts to
failure diagnostics and explicit safe proxy activity/socket-input stages. Counts
retain no URL, query, widget value, message or response body. Cohort input now
uses one element-bound native key action instead of separate focus and page-global
keyboard RPCs while other viewers open. It remains one input with no replay, and
the existing result waits and two-second warm gate remain intact; focus is now
inside the measured input operation. The privacy/routing/boundary/runtime/timing
subset passed **59 tests**. Current hosted browser qualification still decides
whether this candidate closes the gate.
