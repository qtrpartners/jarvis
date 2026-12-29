# Confirmed widget ingress pacing correction within the existing third lease

The third diagnostic captures a successful Alice one-step query in0.845s and
Bob's failed two-step target after30s. Bob's real requested slider value is
reached, focus is present, the WebSocket stays open and the browser records
HTTP429. The unchanged `GuardedProxy.prepare` in
`jobs/common/dashboard/server.py` rejects widget POSTs separated by less
than100ms. The standalone harness had sent two rapid arrows without awaiting
the first governed result. The maintained dashboard test's `step` sends one
arrow and awaits that real result. Local component controls lack the governed
ingress guard, explaining why they passed without reproducing this boundary.

V4 corrects the harness, not the application. Each trusted arrow awaits its
actual intermediate governed result and respects the existing100ms burst limit.
The full multi-step target still has one30-second total deadline. All original
120/30/5-second, TLS, identity, audience, query, recovery and cleanup gates stay
unchanged. The service burst guard is not changed or bypassed. A focused
external-contract regression rejects inputs inside100ms or before the previous
result has been observed, and proves the corrected two-step target passes.

The original task coordinator is paused while its bounded remote case reaches
a terminal report. A source-bound continuation takes cleanup responsibility for
the same VM lease/operation, retains all earlier reports and driver bytes, and
selects V4 explicitly for new Linux/macOS trials. It starts no VM and never
resets or extends provider scheduling. Its deadline includes all elapsed time
from the original third lease's start. No fourth start or extra money is allowed.
The original coordinator and only its own SSH children are terminated after
the successor's guarded cleanup path is installed. Existing first-trial paths
are archived before an evidence-changing trial reuses the fixture.

Requalify native macOS Firefox and Linux Chrome first, then Linux Firefox if the
original lease has sufficient time. Each successful report must show exact
V4 driver bytes and unchanged frozen application identity. A failure, exhaustion
or cleanup problem is retained and stops the continuation. No result is inferred
from the diagnosis alone. Safari remains blocked at the certificate-validation
gate; its listener/backends are stopped and the owner confirms automation
disabled. Native macOS Chrome, unavailable clients and full acceptance remain open.
