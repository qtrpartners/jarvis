"""Own-workspace projection over existing native bindings, sessions and checkpoints."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import cast
from urllib.parse import quote

from pydantic import TypeAdapter

from jobs.common.data_access.contracts import canonical_json
from jobs.common.projects.models import (
    CheckpointState,
    Reference,
    Username,
    WorkspaceSession,
    WorkspaceSnapshot,
    WorkspaceState,
)
from jobs.common.workspaces.store import LIVE, policy_hash


def version(user, policy):
    return hashlib.sha256(
        canonical_json(
            {
                "protocol": "team001_workspace_v1",
                "binding_sha256": hashlib.sha256(user.model_dump_json().encode()).hexdigest(),
                "policy_sha256": policy_hash(policy),
            }
        )
    ).hexdigest()


def notebook_path(username):
    TypeAdapter(Username).validate_python(username)
    return "/hub/user/" + quote(username, safe="") + "/lab"


@dataclass(frozen=True)
class Workspace:
    reference: Reference
    snapshot: WorkspaceSnapshot


def read_workspace(registry, actor, project):
    user, policy = registry.user(actor)
    row = registry.db.execute(
        "SELECT id,policy_id,status,created_at,deadline,clock_timestamp() "
        "FROM workspace_session WHERE hub=%s AND username=%s "
        "ORDER BY (status=ANY(%s)) DESC,created_at DESC,id DESC LIMIT 1",
        (registry.config.hub, actor, list(LIVE)),
    ).fetchone()
    session = None
    state: WorkspaceState = "stopped"
    if row:
        session = WorkspaceSession(
            id=row[0],
            policy_id=row[1],
            status=row[2],
            created_at=row[3],
            deadline=row[4],
        )
        if session.status in LIVE:
            valid = session.deadline > row[5] and session.policy_id == policy.id
            state = cast(WorkspaceState, session.status) if valid else "unavailable"
    registry.db.commit()
    latest = registry.latest(actor)
    checkpoint = None
    checkpoint_state: CheckpointState = "none"
    if latest:
        checkpoint_state = "unavailable"
        retained = registry.db.execute(
            "SELECT id,sha256 FROM team_project_checkpoints(%s,%s,%s,%s) WHERE id=%s AND sha256=%s",
            (registry.config.hub, actor, project, latest["id"], latest["id"], latest["sha256"]),
        ).fetchone()
        registry.db.commit()
        if retained:
            checkpoint = Reference(
                kind="checkpoint",
                id=retained[0],
                version=retained[1],
                title="Source checkpoint " + retained[0],
                description="Your retained immutable workspace source",
                state="retained",
            )
            checkpoint_state = "retained"
    reference = Reference(
        kind="workspace",
        id=actor,
        version=version(user, policy),
        title=actor + " workspace",
        description="Your managed notebook workspace · Profile "
        + policy.profile.profile
        + " · Latest checkpoint "
        + checkpoint_state,
        state=state,
    )
    snapshot = WorkspaceSnapshot(
        username=actor,
        policy_id=policy.id,
        profile=policy.profile.profile,
        resource=policy.resource,
        session=session,
        latest_checkpoint=checkpoint,
        checkpoint_state=checkpoint_state,
        can_open=registry.config.environment != "prod" and state != "unavailable",
    )
    return Workspace(reference, snapshot)
