# Managed real-time notebook editing

REX-007 uses locked `jupyter-collaboration==5.0.4` and its maintained CRDT
implementation on a dedicated JupyterHub account for each approved notebook.
Individual users authenticate through the existing PAM/OIDC Hub. The room has a
separate UID, bounded filesystem, scratch, resource admission, watchdog and
network. It receives no individual source/database credentials, private home or
cloud identity. Collaborators edit source; they review and execute downloaded
snapshots in their own private workspaces. Marimo stays private.

The implementation is opt-in. Private notebook and legacy pilot configurations
disable both the RTC server extension and its frontend. Updating source does not
deploy a new image or change the accepted single-user pilot digest.

## Provision an approved document

The schema owner applies `jobs/common/collaboration/schema.sql` after the
governance, publication and workspace migrations, then grants the existing trusted
controller access. End-user SQL roles receive no collaboration grants. The owner
CLI uses the existing private `RP_WORKSPACE_OWNER_CONFIG` connection and does not
print its credentials:

```sh
python -m jobs.common.workspaces.admin collaboration-install
python -m jobs.common.workspaces.admin collaboration-controller CONTROLLER_LOGIN
python -m jobs.common.workspaces.admin collaboration-document document.json
```

An example owner-reviewed `document.json` is:

```json
{
  "id": "team_study",
  "hub": "research_stage",
  "owner": "alice",
  "uid": 100101,
  "policy_id": "workspace_stage_v1",
  "filename": "study.ipynb"
}
```

The owner must already be an enabled workspace identity. Use a unique native UID;
the database rejects UID/account collisions in both registries, including
concurrent owner writes. Document IDs and filenames are constrained names, never
paths. The assigned immutable workspace policy controls the locked image/profile,
CPU/memory/PIDs, home/scratch, admission, idle/absolute lease and approved snapshot
retention. Rooms share workspace aggregate limits and the normal per-owner cost
ledger. A finished attempt retains its reserved charges.

Set `"collaboration": true` in the trusted Hub configuration after provisioning.
This requires the Linux controller and a new qualified shared image. No production
or provider rollout is performed by this repository change. Browser TLS, real
identity-provider registration, capacity and storage/backup acceptance remain
deployment gates under REX-008.

## Use a room

Use an individual's private Hub API token through `RP_WORKSPACE_TOKEN_FILE` and
the HTTPS Hub origin in `RP_WORKSPACE_URL`, as for `ctl workspace`. The token needs
the user's normal self scopes for management; direct room access additionally
requires the narrow room scope granted by Hub group membership. Never give the
bot a password, provider identity or participant token.

```sh
ctl collaboration initialize team_study study.ipynb
ctl collaboration grant team_study bob edit
ctl collaboration start team_study
ctl collaboration status team_study
ctl collaboration snapshot team_study
ctl collaboration download team_study SNAPSHOT_ID restored.ipynb
ctl collaboration grant team_study bob revoke
ctl collaboration stop team_study
```

Open the returned room URL in each participant's individually authenticated
browser. The initial notebook can be set once, by its owner, before starting the
room. When Jupyter asks for a kernel, choose **No Kernel**. Shared editing exposes
no kernel choices; execute reviewed snapshots in a private workspace. Owners
manage grants; editors can start, edit and request snapshots. `view`
permits retained snapshot downloads only, without a live CRDT connection. Revoking
a grant removes room scope and is rechecked on every HTTP request, every incoming
update and queued update, plus a one-second active-connection poll. Authority
failure denies access. Already downloaded copies cannot be recalled.

Only the approved `.ipynb` is available. The room rejects execution, kernel/session
creation, terminals, proxy/Marimo routes, arbitrary contents/files, forks/timelines
and ordinary HTTP content replacement. The shared protocol remains trusted to
edit the whole approved notebook; it does not provide per-cell permissions.
Presence identities are replaced with the authenticated user's identity and
cannot claim another connection's client ID. The room has an 8 MB message and
32-message queue ceiling; oversized source/snapshot publication is rejected at
4 MB and 1,000 cells. Execution outputs are excluded from retained source.

## Save and recover

Hub authority and recovery registry phases execute in bounded workers. No native
registry connection spans an awaited Hub shutdown or startup. Restore completion
rechecks the live owner, generation, restoring barrier and absence of sessions
under the native document lock. Cancellation or a stale completion leaves the
generation unready for inspected recovery. See [ES-04 qualification and
limits](es04-bounded-registry-qualification.md); a lost mutation response does not
prove rollback.

Snapshots pause incoming updates at an explicit queue barrier, capture the
authoritative maintained CRDT model, flush changed source, and verify canonical
source agreement. Unchanged source is not rewritten, preserving idle detection.
Merely reading an autosaved file does not establish an authoritative snapshot. Periodic checkpoints use the same path. Immutable PostgreSQL
publications retain a source hash, document, generation, session, requester and
explicit user/platform attribution. They reuse REX-005 policy, hold, recovery and
purge controls. No notebook bodies, protocol payloads or credentials are copied
into operational evidence/logs. Local CRDT state is bounded working storage, not
the durable recovery authority.

```sh
ctl collaboration restore team_study SNAPSHOT_ID --epoch 1
ctl collaboration start team_study
```

An owner-only restore first retains an undo snapshot from the running room, checks
the expected generation, blocks further access, stops the server and creates a
new generation of source plus independent CRDT/file-ID/session persistence. Old
offline clients cannot submit their old generation into the restored document.
Participants reload the room after restoration. Snapshot bytes are available only
under a current grant and must still exist in the retained database.

A failed restore remains blocked. After fixing the storage/controller fault,
`ctl collaboration recover team_study --epoch 2` retries the already selected
retained snapshot without selecting another source or reviving the old room.
Quota exhaustion fails closed; the owner handles working-storage disposition
under the approved retention/hold policy. Routine stop preserves working state;
restoration always rotates its generation. Private execution is an explicit user
action and uses that user's original governed credentials and isolation.

The [verification plan](research-collaboration-plan.md) defines the blocking
PostgreSQL and real Linux/two-browser gates. The [qualification record](research-collaboration-qualification-2026-12-27.md)
retains their passing native evidence. Native cloud IAM, regional storage/backup
operations and the integrated research workflow remain REX-008.

## Maintained implementation references

- [JupyterLab RTC installation](https://jupyterlab.readthedocs.io/en/stable/user/rtc.html).
- [Dedicated Hub collaboration accounts](https://jupyterhub.readthedocs.io/en/stable/tutorial/collaboration-users.html).
- [Upstream collaboration access behavior](https://jupyterlab-realtime-collaboration.readthedocs.io/en/latest/).
