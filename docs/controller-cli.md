# Controller CLI behavior

The implemented `ctl` command serves contributors/operators. The checkout's
`./jarvis` command is the checkout-dependent local development launcher.
The installed `jarvis`/`ctl start` interface now provides a separate human/JSON
startup facade; see [Installed terminal startup](terminal-start.md) for the
implemented slice and remaining qualification.

`ctl shell local --tag <tag>`, `ctl shell notebook`, and
`ctl logs notebook --no-follow` preserve the Docker/SSH exit code. Normal exit is
0, a child exit of 42 remains 42, and an SSH connection failure remains 255.
On POSIX, signal termination becomes `128 + signal` (SIGINT/Ctrl+C is 130).
A missing/unstartable executable returns 127 and a subprocess timeout returns
124. A configuration failure returns 1; invalid CLI arguments return 2.

Shell/log output remains the existing child stream plus controller command echo.
It is not wrapped in JSON. Existing structured research/configuration interfaces
retain their schemas. Use `ctl <command> --help` for the applicable interface;
do not parse the interactive shell/log stream as a structured status document.

## Local shell configuration

Local shell loads the selected `.env` and any `RP_CONFIG_FILE` mapping, then uses
the existing deployment runtime allowlist. It sends a private temporary env file
to Docker and removes it on exit, child failure or interruption. Operator SSH
coordinates, credential paths and the generated-file pointer are excluded.
Prohibited raw credentials are rejected instead of forwarded. Existing runtime
mapping validation still applies.

Selected generated configuration must match its manifest and local overlays;
missing, edited or stale files fail before Docker starts. Local shell checks
without refreshing Terraform, so this is not a live cloud-state/authorization
check. Use `ctl config status --help` and the
[configuration guide](declarative-configuration.md) to inspect and re-render the
selected configuration. Direct development `.env` files remain supported;
production requires generated configuration. Approved local database/output
paths use the existing host-to-container mapping: source files are read-only,
writable state/output directories are explicit, and the container uses the
native host user mapping. Operator credential files are not automatically mounted.

## Optional completion

Generate a completion script without editing your shell profile automatically:

```bash
mkdir -p "$HOME/.local/share"
ctl completion zsh > "$HOME/.local/share/ctl-completion.zsh"
```

Review the file and source it from your zsh profile. Bash, fish, PowerShell and
pwsh scripts are also available via `ctl completion <shell>`. For bash, the
generated script requires bash 4.4 or newer. No new top-level completion flags
are added to the existing interface.
