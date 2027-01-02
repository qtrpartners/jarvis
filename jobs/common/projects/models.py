"""Version-one project metadata and reference contracts; no credentials or data rows."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, field_validator

from jobs.common.data_access.models import Model, Name

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Version = Annotated[int, Field(ge=1, le=9007199254740991)]
Kind = Literal[
    "dataset",
    "checkpoint",
    "run",
    "report",
    "workspace",
    "dashboard",
    "document",
    "repository",
    "study",
]
ReportFormat = Literal["html", "pdf"]
ObjectID = Annotated[str, Field(pattern=r"^[A-Za-z0-9_][A-Za-z0-9_-]{0,127}$")]
Username = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,62}$")]
WorkspaceState = Literal["starting", "running", "stopping", "stopped", "unavailable"]
CheckpointState = Literal["none", "retained", "unavailable"]


class ProjectError(RuntimeError):
    """Safe registry failure; do not expose native exceptions or private metadata."""


class ProjectCapacity(ProjectError):
    """The approved resource or admission bound is currently full."""


class ProjectUnavailable(ProjectError):
    """Absent, changed and denied resources have one public outcome."""


class ProjectConflict(ProjectError):
    """A current-state or expected-version conflict requires refresh."""


class ProjectForbidden(ProjectError):
    """The current context permits inspection but not the requested handoff."""


class Definition(Model):
    schema_version: Literal[1] = 1
    id: Name
    hub: Name
    environment: Literal["dev", "stage", "prod"]
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)
    team: Name
    owner: Name
    backup_owner: Name | None = None
    repository: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$"
    )
    enabled: bool = True


class Project(Definition):
    version: Version


class Reference(Model):
    kind: Kind
    id: ObjectID
    version: Digest
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)
    state: Literal[
        "registered",
        "retained",
        "completed",
        "published",
        "starting",
        "running",
        "stopping",
        "stopped",
        "unavailable",
        "active",
    ]


class WorkspaceSession(Model):
    id: Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
    policy_id: Name
    status: Literal[
        "starting", "running", "stopping", "stopped", "revoked", "failed", "ttl", "idle"
    ]
    created_at: AwareDatetime
    deadline: AwareDatetime


class WorkspaceSnapshot(Model):
    username: Username
    policy_id: Name
    profile: Name
    resource: Literal["small", "medium", "large-memory"]
    session: WorkspaceSession | None = None
    latest_checkpoint: Reference | None = None
    checkpoint_state: CheckpointState
    can_open: bool


class DashboardSnapshot(Model):
    app: str = Field(pattern=r"^[a-z][a-z0-9_]{0,31}$")
    release: str = Field(pattern=r"^[0-9a-f]{32}$")
    release_sha256: Digest
    generation: Version
    status: Literal["active"] = "active"
    viewer_state: WorkspaceState
    data_disclosure: str = Field(min_length=1, max_length=2000)
    state_notice: Literal["Session state resets on reconnect or deployment."]


class Projects(Model):
    schema_version: Literal[1] = 1
    items: tuple[Project, ...] = Field(max_length=100)


class DocumentSnapshot(Model):
    document: str = Field(pattern=r"^[a-z][a-z0-9_]{0,47}$")
    snapshot: str = Field(pattern=r"^[0-9a-f]{32}$")
    sha256: Digest
    epoch: Version
    filename: str = Field(pattern=r"^[a-z][a-z0-9_]{0,47}\.ipynb$")
    mode: Literal["view", "edit"]


class RepositorySnapshot(Model):
    commit: str = Field(pattern=r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
    code_tree_hash: Digest
    report: str = Field(pattern=r"^[0-9a-f]{32}$")
    run: str = Field(pattern=r"^[0-9a-f]{32}$")
    repository: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$"
    )


class RunSnapshot(Model):
    record: str = Field(pattern=r"^[0-9a-f]{32}$")
    origin: Literal["retained_manifest"] = "retained_manifest"
    started_at: AwareDatetime
    completed_at: AwareDatetime
    commit: str = Field(pattern=r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
    code_tree_hash: Digest
    runtime_hash: Digest


class Page(Model):
    schema_version: Literal[1] = 1
    project: Project
    objects: tuple[Reference, ...] = Field(max_length=100)
    truncated: bool = False


class ObjectPage(Model):
    schema_version: Literal[1] = 1
    project: Project
    object: Reference
    related: tuple[Reference, ...] = Field(default=(), max_length=100)
    workspace: WorkspaceSnapshot | None = None
    dashboard: DashboardSnapshot | None = None
    document: DocumentSnapshot | None = None
    repository: RepositorySnapshot | None = None
    run: RunSnapshot | None = None


class WorkspaceHandoff(Model):
    schema_version: Literal[1] = 1
    project: Project
    object: Reference
    workspace: WorkspaceSnapshot
    url: str = Field(pattern=r"^/hub/user/[a-z][a-z0-9_]{0,62}/lab$")


class DashboardHandoff(Model):
    schema_version: Literal[1] = 1
    project: Project
    object: Reference
    dashboard: DashboardSnapshot
    url: str = Field(max_length=512)


class Search(Model):
    q: str = Field(default="", max_length=200)
    limit: int = Field(default=50, ge=1, le=100)
    kind: Kind | None = None

    @field_validator("q")
    @classmethod
    def single_line(cls, value: str) -> str:
        if any(ord(character) < 32 for character in value):
            raise ValueError("search must be a bounded single-line string")
        return value.strip()
