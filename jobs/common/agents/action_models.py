"""Exact retained source proposals and human-only approval/recovery contracts."""

from typing import Annotated, Literal

from pydantic import Field, field_validator

from jobs.common.data_access.models import Model, Name
from jobs.common.projects.models import Digest
from jobs.common.research.models import ResearchRequest

ID = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
ActionKind = Literal["source.write", "kernel.execute", "run.submit"]


class AgentFileEdit(Model):
    kind: Literal["source.write"] = "source.write"
    path: str = Field(min_length=1, max_length=240)
    expected_sha256: Digest
    content: str = Field(max_length=100000)

    @field_validator("path")
    @classmethod
    def approved_path(cls, value):
        from jobs.common.agents.models import source_path

        return source_path(value)


class AgentKernelScope(Model):
    id: str = Field(pattern=r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
    dedicated_workspace: Literal[True]
    stop_on_unconfirmed_cancel: Literal[True]


class AgentKernelExecution(Model):
    kind: Literal["kernel.execute"] = "kernel.execute"
    path: str = Field(min_length=1, max_length=240)
    source_sha256: Digest
    cell: int | None = Field(default=None, ge=0, le=999)
    kernel: str = Field(pattern=r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
    code: str = Field(min_length=1, max_length=64000)
    seconds: int = Field(default=10, ge=1, le=15)


class AgentRunApproval(Model):
    id: Name
    profile: Name
    profile_sha256: Digest
    request: ResearchRequest


class AgentRunSubmission(Model):
    kind: Literal["run.submit"] = "run.submit"
    approval: Name
    request: ResearchRequest


ActionData = Annotated[
    AgentFileEdit | AgentKernelExecution | AgentRunSubmission, Field(discriminator="kind")
]


class AgentActionPrepare(Model):
    id: ID
    binding_version: Digest
    data: ActionData


class AgentActionEnvelope(Model):
    schema_version: Literal[1] = 1
    id: ID
    grant: ID
    hub: Name
    project: Name
    human: Name
    binding_version: Digest
    data: ActionData


class AgentActionReceipt(Model):
    schema_version: Literal[1] = 1
    id: ID
    grant: ID
    kind: ActionKind
    request_sha256: Digest
    state: Literal["proposed", "approved", "running", "complete", "failed", "uncertain"]
    approved_by: Name | None
    result: dict[str, str | int | bool | None] = Field(default_factory=dict, max_length=16)


class AgentActionView(Model):
    receipt: AgentActionReceipt
    proposal: AgentActionEnvelope | None


class AgentActionApproval(Model):
    request_sha256: Digest


class AgentActionID(Model):
    id: ID


class AgentActionObservation(Model):
    receipt: AgentActionReceipt
    observed_sha256: Digest
    checkpoint_id: ID | None
    checkpoint_sha256: Digest | None


class AgentActionReconcile(AgentActionApproval):
    observed_sha256: Digest


class AgentKernelReconcile(AgentActionApproval):
    confirm_stopped_session: Literal[True]


class AgentRunReconcile(AgentActionApproval):
    execution: str = Field(
        pattern=r"^projects/[a-z][a-z0-9-]{4,62}/locations/[a-z0-9-]{1,32}/jobs/[a-z][a-z0-9-]{0,62}/executions/[a-z][a-z0-9-]{0,62}$"
    )
