# ADR 0003: External credential broker for research GitHub operations

- Status: accepted design; implementation and deployment pending
- Date: 2026-12-20
- Decision owner: Joshua Myers, by explicit direction in the credential-placement discussion

## Context and options

Jarvis needs GitHub operations for private research source shared by Jupyter,
marimo and Mos. Git is already installed; production promotion has separate
GitHub App custody. Notebook code executes under the notebook service identity,
so a token file, environment variable, credential-helper endpoint or forwarded
SSH-agent socket available to that identity also grants access to notebook code.

Options considered: laptop-only operations, host-user credentials, SSH-agent
forwarding, temporary notebook-container credentials, an external broker, and
CI-only automation. The owner selected the external broker. Existing deployment
credentials and the production release bot must not acquire research access.

ADR 0002 remains reserved by the existing marimo runtime milestone. This decision
adds a research integration boundary without replacing ADR 0001's artifact-driven
production deployment model.

## Decision

1. A broker outside notebook containers holds or obtains GitHub credentials and
   performs explicitly permitted operations. It never returns GitHub tokens, App
   keys, SSH-agent sockets, or a generic authenticated proxy to notebooks or Mos.
2. Use a dedicated research GitHub App installed only on explicitly selected
   research repositories. Keep its signing key in the managed secret store,
   readable only by the broker workload identity. Installation tokens remain in
   broker process memory. Do not reuse CI-reader/release-bot keys or grant the
   broker access to `jarvis-live`, promotion, merge/bypass or workflow changes.
3. Run the first broker on a separate host/service identity outside the notebook
   VM. No notebook service account receives broker-secret access. Local development
   may use an isolated host process with a distinct OS principal; this is not
   production isolation from a compromised host administrator.
4. Start with host-operated authenticated requests: a host client authenticates
   the human to the broker independently of notebook kernels and binds approval to
   the exact requested action/content. Notebook code has no broker session or
   socket. A later browser integration requires an independently authenticated
   approval relay; access to Jupyter or its UID is not sufficient authorization.
5. Initially support repository/PR/check metadata reads and publication of an
   approved source snapshot to a broker-owned branch plus a draft PR. Use a fixed
   operation schema, repository allowlist, branch namespace and allowed paths.
   Local status/diff/branch/commit remain ordinary credential-free Git operations.
   This API is not a transparent `git push/pull` credential helper.
6. Keep candidate validation and local publication under existing Mos controls.
   GitHub publication additionally binds approved content, base SHA, target repo,
   operation ID and expiry; it does not replace implementation review or grant
   notebook execution, arbitrary shell, deployment, or broader filesystem access.
7. Persist bounded operation identity and outcome without credentials or private
   source in public logs. Reconcile uncertain remote writes before any repeat.
   Deny operations when authorization, source binding or outcome is uncertain.

The [broker delivery plan](../git-github-broker-plan.md) defines JPR-035–039,
threat cases, custody, failure recovery and acceptance evidence.

## Consequences and verification

This choice keeps GitHub capability outside notebook execution and adds an
authenticated service, operation journal and approval client to maintain.
Authorized source still leaves Jarvis for its selected private GitHub repository.
Broker compromise can exercise its App's repository permissions; narrow scope and
revocation are necessary even though ordinary clients never receive a token.

Verify denied notebook identities, cross-repository/path escalation, stale source,
exact-action authorization, duplicate/uncertain PR creation, token redaction and
revocation; demonstrate one synthetic source change as a draft research PR.
Live credentials and deployment require their own implementation acceptance.
If transparent Git transport or browser-only operation becomes required, revisit
the operation/authentication design before widening the broker interface.
