# Authorized direct qualification retry: system tools and permissions

Owner explicitly approved: “approved to run this again correctly.”
[Receipt](owner-client-plan.json), [context](owner-client-plan-context.json).
The prior scheduled worker failed local preflight, with no VM start. This is one
new direct invocation using the SAME unused VM start, within the existing December30
UTC window ending02:00Z. No LaunchAgent, automatic retry or cap increase.

The [correction](system-tools-change.patch) pins/usr/bin/codesign and/usr/sbin/spctl,
includes standard system sbin directories and preserves native_control.py mode0700.
The direct worker skips schedule removal but preserves exact approval/time/source,
exclusive claim,2700s watchdog/120s grace and independent2100s provider STOP.
All runtime overlays, browser/observer/numeric gates, snapshot policy and cleanup
are unchanged. [Exact delta](freeze.json).

Actual local preflight passes under the minimal unattended environment: strict
Chrome159.0.8154.113 signature/Gatekeeper and Firefox146.0.1 native cache/version/
architecture, adapter permissions; read-only GitHub/GCP commands pass there too.
[Native proof](prepared-native-client-preflight.json), [361 tests plus2 subtests](QUALIFICATION-TESTS.txt)
pass in10.37s; changed Python/tests Ruff pass. Candidate46add40 retains all50 CI
checks passing. These are preparation results, not a new GCP client pass.

Existing limits:8573/10800s used, worst10793s, USD2.65;2100s provider STOP, full400s
Firefox then actual Chrome, first required failure stops later clients. Approved
64MB SQL/2MB config/69MB archive bounds, native new-day quota and all snapshot/live
PID/capture/cleanup gates remain. Original frozen plans/claims remain preserved.
No actual restore, merge, rollout, support waiver or full owner acceptance.

Manifest SHA256 `f4feb9dff4ec31736803d466d4d07cfc3dae940e723fd9af650470537448218d`; archive SHA256 `54c4a468ade89e67dc4365cec89cb9fde428adeb1700c6e907cc433fdbf87016`.
The source archive contains80 bound files plus manifest, no approvals/claims/runs,
private config, credential, browser profile, SQL body or backup contents.
