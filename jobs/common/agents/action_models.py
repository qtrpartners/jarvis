"""Exact retained source proposals and human-only approval/recovery contracts."""

from typing import Annotated, Literal

from pydantic import Field, field_validator

from jobs.common.data_access.models import Model, Name
from jobs.common.projects.models import Digest

ID = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
ActionKind = Literal["source.write"]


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


class AgentActionPrepare(Model):
    id: ID
    binding_version: Digest
    data: AgentFileEdit


class AgentActionEnvelope(Model):
    schema_version: Literal[1] = 1
    id: ID
    grant: ID
    hub: Name
    project: Name
    human: Name
    binding_version: Digest
    data: AgentFileEdit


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
