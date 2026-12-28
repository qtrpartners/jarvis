# Marimo deployment and operations

JPR-026/027 are implemented. Jupyter remains the default; enabling Marimo adds a
second authenticated single-user editor on the same verified notebook volume.
A shared token grants code execution as the notebook identity. Use the existing
private SSH/IAP boundary and one approved researcher; multi-user isolation is a
separate required delivery milestone.

In the reviewed notebook/environment TOML overlay:

```toml
[runtime]
RP_NOTEBOOK_MARIMO_ENABLED = true
RP_MARIMO_TOKEN_SECRET_ID = "projects/PROJECT/secrets/marimo-token/versions/1"
```

Render through `ctl config render` using the existing environment command. The
toggle, secret **reference** and storage declaration enter the configuration
fingerprint. Unknown toggle values fail; absent defaults to false. Stage/prod
requires the Terraform-owned PD/EFS path and storage identity in the rendered
configuration. Do not invent a host path to bypass missing storage.

For GCP, `marimo_token_secret_name` creates an empty Secret Manager shell and an
exact-secret notebook IAM grant. Seed a 32–256 character URL-safe random token
using the established private secret workflow; never place it in Terraform,
TOML, `.env`, shell arguments, URLs, notebook files or evidence. Select the
resulting immutable version reference. Notebook private platform access needs
`notebook_private_platform_access=true` and the explicit restricted Google API
VIP TCP/443 egress rule. AWS/Azure require the corresponding exact secret read
permission on the attached notebook identity and approved private secret API
connectivity; no control/feed/vendor grants should be inherited.

Build the reviewed provider image and baked GCP host from this revision before
enablement. `ctl deploy notebook` checks the supervisor's Marimo capability,
storage mount and candidate Compose configuration before promotion. Both editors
use the same pinned release reference, non-root UID 50000 and `/data/notebooks`.
Marimo is limited to 2 CPU, 4 GiB, 256 PIDs, read-only root and bounded tmpfs/logs.
Both ports bind to host loopback only. GCP uses systemd restart ownership; AWS
uses the existing bounded CloudWatch log group overlay.

At startup, the workload identity fetches the token reference into private
`/run/marimo/token` tmpfs with mode 0600, outside persistent notebooks. The value
passes to Marimo through stdin, never command arguments or the environment.
Recreation fetches it again. Changing an immutable secret version requires a
new rendered configuration/deployment.

Tunnel host loopback port 2718 through the same approved route used for Jupyter
8888 (for SSH, `ssh -N -L 2718:127.0.0.1:2718 NOTEBOOK_HOST`). Open
`http://127.0.0.1:2718/` and enter the token through the login form. Do not put it
in a URL. These commands use the active host configuration:

```sh
ctl shell notebook                       # existing Jupyter default
ctl shell notebook --service marimo
ctl logs notebook --service marimo --no-follow --lines 200
```

The Docker healthcheck authenticates to the editor with bounded requests and
checks unauthenticated access is denied. It does not execute a notebook. Host
health includes exactly the enabled services and checks the running image;
liveness alone cannot pass Marimo. Missing mounts, unavailable/invalid secrets,
a hung editor, failed login or image drift block readiness. Existing Jupyter
health and log behavior are preserved.

A failed candidate automatically invokes the existing release rollback. Previous
image metadata, runtime configuration and Compose payload are restored together;
selection reads the restored runtime file. Disabling the editor removes its
orphaned container on activation. Keep both the previous image and secret version
available. Schema migrations retain their separate compatibility rules.

Local evidence: six real Compose render cases; fixed identity/resources/loopback
ports/shared mount; real login and WebSocket denial; shell/log selection; secret
failure redaction; a failed enablement restoring prior image/configuration/service
set; real two-editor Compose startup, shared-file restart and invalid-token
readiness failure. The full local suite passed 645 tests (119 provider/platform
skips); the explicit real-image Compose gate passed separately. CI rebuilds the
AWS variant and repeats that gate. All-provider browser/save interaction, a live
GCP host replacement/restore and owner acceptance remain JPR-028–030; these local
results do not close them.


JPR-028/029 now add Chromium edit/save/reopen and anonymous WebSocket denial to
all three image gates, bind browser results to each published GCP/AWS digest, and
supply shared-code [research templates and migration steps](notebook-workflows.md).
See the [technical qualification and acceptance procedure](notebook-pilot.md) for the
remaining JPR-030 gate. Historical local results above are not live acceptance.
