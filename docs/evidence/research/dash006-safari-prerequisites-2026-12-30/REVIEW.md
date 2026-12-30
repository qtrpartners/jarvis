# Safari prerequisite diagnosis — prepared local controls

The installed Safari18.1 driver manual documents capability presence semantics.
The prior diagnostic sent acceptInsecureCerts:false together with its proxy request;
that can enable the certificate bypass by presence and does not independently
isolate routing. No native rerun or proxy-support conclusion is claimed yet.
[Driver manual](https://manp.gs/mac/1/safaridriver),
[Apple WebDriver safeguards](https://developer.apple.com/documentation/webkit/about-webdriver-for-safari).
The exact installed manual/version was inspected locally; it is not replaced by
an assumed capability contract from a different driver.

The [prepared local diagnostic](diagnose.py) omits the bypass key and requires an
explicit returned boolean false. It checks:

1. Native session, credential-free loopback HTTP positive control and a controlled
   open-shadow editor positive/negative test using the maintained deep selector.
2. Explicit insecure-certificate rejection against a newly generated untrusted
   localhost certificate, with zero application requests; a trusted public
   https://example.com positive control. No certificate bypass is permitted.
3. Session-only proxy separately, with no bypass key: a unique .invalid HTTP
   sentinel must actually hit the task proxy, and HTTPS must traverse its CONNECT
   relay to the sole allowed public target example.com:443 with normal TLS.
   Capability/session rejection is recorded independently, without changing the
   system proxy. No GCP origin or existing private certificate/key is accessed.
4. Actual native Marimo0.26.1 two-backend login/widget/independent-state flow and
   the corrected deep editor-absence assertion. This is a native macOS synthetic
   component, not qualification of the frozen Linux image or GCP ingress.

The run has a600-second alarm,60-second cleanup allowance and one exclusive local
attempt. Only task listeners/processes, ephemeral notebook/certificate/key material
and private logs are created; task processes/listeners are stopped and temporary
material removed. No GCP start, Docker image download, global trust/keychain, DNS,
proxy, Safari preference or user-browsing changes are made by the harness.
[Tests](TESTS.txt):9 pass; Ruff passes. [Bindings](prepared.json).

Native execution awaits the owner's confirmation that Safari Settings → Developer
→ Allow remote automation is enabled for this local run. The owner last confirmed
it Disabled; the setting persists, so this diagnostic does not enable it itself.
The listener will be stopped afterward and the owner asked to restore Disabled.
No administrator password is requested. This local authorization is not a cloud
lease, merge approval, support waiver or full owner acceptance.

Even successful local proxy/public-TLS controls do not yet establish private GCP
CA trust/routing. Resolve that remaining boundary explicitly before any GCP plan.
The existing VM remains stopped,9399/10800 seconds used, USD2.65 cap, no further
GCP start approved. The completed Firefox/Chrome result remains unchanged.
