# Approved agent inspection: TEAM-003

This opt-in first slice connects one human-approved synthetic workspace revision to
an agent through a local stdio MCP adapter. It reads exact retained source and native
run/report/evidence metadata with current permissions checked before returning it.
The [editing slice](agent-editing.md) adds separately approved revision-checked
source changes and recovery through adapter contract 1.1.0. Kernel execution,
durable-run submission and the Git/GitHub broker remain subsequent milestones.

The selected reference is Codex CLI **0.180.0**, adapter **1.0.0**, running locally
against an approved development/staging managed Hub. The Jarvis project owner
maintains and approves the integration; Codex implements it for Josh. The local
verification covers native SQL, HTTP, packaged CLI/stdio protocol replay and Codex
configuration parsing. It does not establish a live model round trip, deployed
identity/proxy behavior or acceptance for other harness/client versions.

## Authority and disclosure

The schema owner approves an immutable policy for one human, Hub, project and
environment, with exact checkpoint IDs/digests, named source paths and optional
exact evidence references. The owner must verify that **all approved content is
synthetic**. Policy labels are an explicit owner attestation, not automatic content
classification. Only `classification: synthetic` and `model_access: disabled` are
accepted. Real research/model access stays disabled until a separately implemented
and approved disclosure policy exists. No provider/model is invoked by these tests.

A human using their own current Hub identity then explicitly issues an expiring
grant. Its binding includes the native principal, project version, workspace
policy/image/profile, session/state and checkpoint. Default expiry is 15 minutes,
with at most 256 calls, four active grants per human/Hub, 64 policies and 10,000
grant records per project/Hub. Each request consumes its atomic call allowance and
rechecks native identity/project/source/session authority and current evidence/data
disclosure. Policy disable/re-enable rotates the project epoch; old tokens do not
revive. Changed source/session/bindings require a new approved policy/grant.

Only these capability names and tools exist in this slice:

| Capability | MCP tool | Result |
|---|---|---|
| `inspect.context` | `jarvis_context` | Exact workspace/checkpoint and approved evidence references |
| `inspect.source` | `jarvis_source` | One approved text file or notebook source view |
| `inspect.evidence` | `jarvis_evidence` | One exact approved native object and authorized related references |

Notebook views remove outputs, execution counts, attachments and notebook/cell
metadata. Original-file and returned-view SHA-256 values are separate. The original
checkpoint is not changed. Evidence inspection returns native metadata; opening a
report or notebook still uses the existing human-authorized entrypoint. No arbitrary
URL, source path, actor override or automatic substitution of a newer object is
accepted. Source/evidence arguments travel in JSON bodies, outside URL logs.

Source, evidence and tool text are untrusted data. They cannot grant capabilities
or authorize other operations. MCP permissions constrain this Jarvis endpoint;
configure the harness's independent shell/filesystem/network permissions separately.
An expiring/revoked grant cannot recall content already returned to a client.

## Owner provisioning

Use the existing project/workspace/publication authorities and registered scoped
Hub controller. The schema-owner connection is separate from the controller and
individual research logins. Its existing `RP_WORKSPACE_OWNER_CONFIG` and declared
credential references configure the owner commands; do not place credentials on a
command line or give them to an agent.

```sh
python -m jobs.common.agents.admin install
python -m jobs.common.agents.admin controller REGISTERED_CONTROLLER_LOGIN
python -m jobs.common.agents.admin initialize --hub HUB --project PROJECT
```

Enable `project_hub: true` and `agent_bridge: true` in the matching Hub configuration.
Both default off. Editing authority needs its separately documented owner migration/policy. Install and grant the functions before enabling the routes. The
four new tables force row-level security; the runtime controller gets scoped
functions and no table reads/writes. Individual research users get neither. Missing,
misconfigured or excessively privileged authority fails closed.

The human can inspect their exact current binding with:

```sh
ctl projects agents options PROJECT
```

An owner policy JSON uses this shape, substituting the exact approved synthetic
binding/checkpoint and identifiers. Do not paste real source bodies into a policy.

```json
{
  "id": "synthetic_codex_v1",
  "hub": "approved_hub",
  "project": "approved_project",
  "environment": "dev",
  "human": "alice",
  "checkpoints": [{"id": "<32 hex>", "version": "<64 hex>"}],
  "paths": ["study.py", "study.ipynb"],
  "evidence": [],
  "approved_by": "project_owner"
}
```

```sh
python -m jobs.common.agents.admin policy /private/approved-policy.json
```

Policy IDs are immutable. A changed definition needs a new ID. Unknown capabilities,
production environments, unsupported clients and non-synthetic classifications are
rejected. File paths must be approved `.py`, `.ipynb`, `.md`, `.txt` or `.toml`
paths; hidden paths and named agent/credential configuration files are excluded.

## Human connection and local adapter

Use the existing installed Jarvis setup context/login or explicit legacy individual
Hub URL/token configuration. Installed target project/environment/Hub/profile/image
must match. No saved login or unrelated Hub is tried as a fallback.

```sh
ctl projects agents prepare PROJECT /private/agent-intent.json --policy synthetic_codex_v1
ctl projects agents connect PROJECT /private/agent-intent.json /private/agent-connection.json
ctl projects agents status /private/agent-connection.json
ctl projects agents source /private/agent-connection.json study.py
ctl projects agents config /private/agent-connection.json
```

`prepare` generates the secret locally. `connect` sends only its hash and the exact
expected binding through the human-authorized issuance route. It saves the returned
grant with the secret in a private file, never prints the token, and preserves the
issuance intent for an uncertain-response retry. Reusing its ID with different
arguments conflicts. Use a new empty destination for a retry; do not generate a new
intent merely because a response was lost.

Store these files outside a checkout, shared/synchronized directory and notebook
home; protect their parent directory too. Keep the human credential separate and
unavailable to the adapter/harness. On the qualified POSIX path, credential reads
use directory descriptors, reject symlinks, multiple hard links, foreign ownership
and group/world permissions. Replacing a connection file during an active adapter
session requires an explicit reconnect. Transport ignores ambient proxy settings,
does not follow redirects and accepts only the fixed approved HTTPS origin (explicit
loopback HTTP exists for synthetic tests).

The `config` command prints a TOML fragment with executable/argument/file paths,
following the [Codex MCP configuration guide](https://developers.openai.com/codex/mcp/).
Review it and use it in an appropriately restricted local Codex configuration.
It does not edit global settings. `serve` starts the stdio process directly:

```sh
ctl projects agents serve /private/agent-connection.json
```

The server accepts the declared Codex client/version, bounded JSON-RPC messages and
three read tools. It never forwards human Hub, cloud, model or GitHub credentials.
The adapter's synthetic protocol tests do not authorize live model access.

## Revocation, rollback and recovery

A human may revoke their grant even after the source/policy binding has changed:

```sh
ctl projects agents revoke PROJECT /private/agent-connection.json
```

Current project authority is still required. If the human no longer has project
access, an owner disables the policy/project authority instead:

```sh
python -m jobs.common.agents.admin state --hub HUB --project PROJECT --disable
python -m jobs.common.agents.admin state --hub HUB --project PROJECT --policy POLICY --disable
```

Disable `agent_bridge` and restart/reconcile the Hub to remove the routes. Retain
immutable policies, hashed grants and metadata-only events according to approved
retention; no source bodies, paths or bearer values belong in the audit events.

A publication-only or study-only backup is **not** a complete agent/environment
backup. Full recovery must include the four `agent_*` tables, native project/user/
workspace authorities, retained checkpoints/publications and matching artifacts.
Restore in isolation with the adapter routes disabled. Disable each restored agent
control with the owner `state --disable` command before allowing network access;
this rotates the epoch and fences all restored grants. Reconcile current identities,
permissions, source retention and owner policies, then explicitly re-enable and
issue new grants. Never restore local credential files into a shared environment.
Full deployed backup/restore and login/proxy/client qualification remain pending
the staging URL, test-access mechanism and resource limits.
