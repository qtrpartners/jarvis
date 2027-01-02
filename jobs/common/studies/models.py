"""Bounded user-declared content, immutable configuration and exact evidence."""

from __future__ import annotations

import math
from datetime import date
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, field_validator, model_validator

from jobs.common.data_access.models import Model, Name
from jobs.common.projects.models import Digest, Project, Reference, Username, Version

ID = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
Counter = Annotated[int, Field(ge=0, le=9007199254740990)]
EvidenceKind = Literal[
    "dataset", "checkpoint", "run", "report", "workspace", "dashboard", "document", "repository"
]
BASE_FIELDS = {"title", "question", "hypothesis", "protocol", "findings", "decisions", "status"}
MAX_BYTES = 128_000


class Evidence(Model):
    kind: EvidenceKind
    id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_][A-Za-z0-9_-]{0,127}$")]
    version: Digest


class TemplatePin(Model):
    id: Name
    revision: Version
    sha256: Digest


class TemplateChange(Model):
    operation: ID
    expected_revision: Counter
    definition: Template


class TemplateReceipt(Model):
    schema_version: Literal[1] = 1
    project: Project
    pin: TemplatePin
    replayed: bool


class FieldSpec(Model):
    key: Name
    label: str = Field(min_length=1, max_length=160)
    kind: Literal["text", "integer", "number", "boolean", "choice", "date"] = "text"
    help: str = Field(default="", max_length=1000)
    required: bool = False
    choices: tuple[str, ...] = Field(default=(), max_length=32)

    @model_validator(mode="after")
    def valid(self):
        if self.key in BASE_FIELDS:
            raise ValueError("custom field shadows a standard field")
        if self.kind == "choice" and not self.choices:
            raise ValueError("choice field needs explicit choices")
        if self.kind != "choice" and self.choices:
            raise ValueError("choices require a choice field")
        if len(set(self.choices)) != len(self.choices) or any(
            not c or len(c) > 160 or "\x00" in c for c in self.choices
        ):
            raise ValueError("invalid field choices")
        return self

    @field_validator("label", "help")
    @classmethod
    def text(cls, value):
        if "\x00" in value:
            raise ValueError("text contains NUL")
        return value


class Template(Model):
    schema_version: Literal[1] = 1
    id: Name
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)
    fields: tuple[FieldSpec, ...] = Field(default=(), max_length=16)
    statuses: tuple[Name, ...] = Field(default=(), max_length=16)
    transitions: dict[Name, tuple[Name, ...]] = Field(default_factory=dict, max_length=16)
    require_status: bool = False

    @model_validator(mode="after")
    def valid(self):
        if len({f.key for f in self.fields}) != len(self.fields):
            raise ValueError("duplicate custom fields")
        statuses = set(self.statuses)
        if len(statuses) != len(self.statuses) or (self.require_status and not statuses):
            raise ValueError("invalid status configuration")
        if any(
            key not in statuses or not set(values) <= statuses or len(set(values)) != len(values)
            for key, values in self.transitions.items()
        ):
            raise ValueError("transition names must be configured statuses")
        return self


class Policy(Model):
    schema_version: Literal[1] = 1
    id: Name
    hub: Name
    project: Name
    environment: Literal["dev", "stage", "prod"]
    classification: Literal["internal", "restricted"]
    retention_policy: Name
    templates: tuple[Name, ...] = Field(min_length=1, max_length=16)
    allow_project_visibility: bool = False
    max_records: int = Field(default=1000, ge=1, le=100000)
    max_revisions: int = Field(default=1000, ge=1, le=1000000)
    max_retained_bytes: int = Field(default=16000000, ge=128000, le=4000000000)
    approved_by: Name

    @model_validator(mode="after")
    def unique(self):
        if len(set(self.templates)) != len(self.templates):
            raise ValueError("duplicate templates")
        return self


class Body(Model):
    title: str = Field(min_length=1, max_length=160)
    question: str = Field(default="", max_length=12000)
    hypothesis: str = Field(default="", max_length=12000)
    protocol: str = Field(default="", max_length=12000)
    findings: str = Field(default="", max_length=12000)
    decisions: str = Field(default="", max_length=12000)
    status: Name | None = None
    custom: dict[Name, str | int | float | bool] = Field(default_factory=dict, max_length=16)
    evidence: tuple[Evidence, ...] = Field(default=(), max_length=8)

    @field_validator("title", "question", "hypothesis", "protocol", "findings", "decisions")
    @classmethod
    def text(cls, value):
        if "\x00" in value:
            raise ValueError("text contains NUL")
        return value

    @field_validator("title")
    @classmethod
    def title_text(cls, value):
        if not value.strip():
            raise ValueError("record title is empty")
        return value

    @field_validator("custom")
    @classmethod
    def scalar(cls, values):
        for value in values.values():
            if type(value) not in {str, int, float, bool}:
                raise ValueError("custom fields contain only scalar values")
            if isinstance(value, str) and (len(value) > 4000 or "\x00" in value):
                raise ValueError("custom text exceeds its bound")
            if type(value) in {int, float} and (
                abs(value) > 9007199254740991 or not math.isfinite(value)
            ):
                raise ValueError("custom number exceeds its portable finite bound")
        return values

    @field_validator("evidence")
    @classmethod
    def unique(cls, values):
        if len({(e.kind, e.id, e.version) for e in values}) != len(values):
            raise ValueError("duplicate evidence")
        return values

    def validate_template(self, template: Template, previous: Body | None = None):
        fields = {f.key: f for f in template.fields}
        if set(self.custom) - set(fields):
            raise ValueError("unknown custom field")
        for key, field in fields.items():
            if key not in self.custom:
                if field.required:
                    raise ValueError("required custom field is missing")
                continue
            value = self.custom[key]
            valid = {
                "text": type(value) is str,
                "integer": type(value) is int,
                "number": type(value) in {int, float},
                "boolean": type(value) is bool,
                "choice": type(value) is str and value in field.choices,
                "date": type(value) is str,
            }[field.kind]
            if not valid:
                raise ValueError("custom field differs from its declared type")
            if field.kind == "date" and (
                not isinstance(value, str) or date.fromisoformat(value).isoformat() != value
            ):
                raise ValueError("date must use YYYY-MM-DD")
        if self.status is not None and self.status not in template.statuses:
            raise ValueError("unknown status")
        if template.require_status and self.status is None:
            raise ValueError("a configured status is required")
        if (
            previous
            and previous.status != self.status
            and previous.status in template.transitions
            and self.status not in template.transitions[previous.status]
        ):
            raise ValueError("status transition is not configured")


class Save(Model):
    operation: ID
    expected_revision: Counter
    expected_etag: Digest | None = None
    policy: Name
    template: TemplatePin
    content: Body

    @model_validator(mode="after")
    def expected(self):
        if (self.expected_revision == 0) != (self.expected_etag is None):
            raise ValueError("existing revisions require their observed edit token")
        return self


class Envelope(Model):
    schema_version: Literal[1] = 1
    record: ID
    revision: Version
    operation: ID
    author: Username
    policy: Name
    template: TemplatePin
    content: Body


class Head(Model):
    id: ID
    owner: Username
    policy: Name
    revision: Version
    sha256: Digest
    etag: Digest
    visibility: Literal["private", "project"]
    can_edit: bool
    can_share: bool
    created_at: AwareDatetime
    author: Username


class TemplateView(Model):
    pin: TemplatePin
    definition: Template
    enabled: bool


class TemplatePage(Model):
    schema_version: Literal[1] = 1
    project: Project
    template: TemplateView


class Options(Model):
    schema_version: Literal[1] = 1
    project: Project
    policies: tuple[Policy, ...] = Field(max_length=64)
    templates: tuple[TemplateView, ...] = Field(max_length=64)


class Record(Model):
    schema_version: Literal[1] = 1
    project: Project
    head: Head
    selected: RevisionHeader
    availability: Literal["retained", "unavailable"]
    revision: Envelope | None = None
    evidence: tuple[Reference, ...] = Field(default=(), max_length=8)


class Records(Model):
    schema_version: Literal[1] = 1
    project: Project
    records: tuple[Record, ...] = Field(max_length=100)
    truncated: bool = False


class RevisionHeader(Model):
    revision: Version
    sha256: Digest
    author: Username
    created_at: AwareDatetime


class History(Model):
    schema_version: Literal[1] = 1
    project: Project
    head: Head
    revisions: tuple[RevisionHeader, ...] = Field(max_length=50)
    truncated: bool = False


class Receipt(Model):
    schema_version: Literal[1] = 1
    project: Project
    id: ID
    revision: Version
    sha256: Digest
    etag: Digest
    replayed: bool


class Access(Model):
    operation: ID
    expected_revision: Version
    expected_etag: Digest
    action: Literal["grant", "visibility"]
    username: Username | None = None
    mode: Literal["view", "edit", "revoke"] | None = None
    visibility: Literal["private", "project"] | None = None

    @model_validator(mode="after")
    def shape(self):
        if self.action == "grant":
            if self.username is None or self.mode is None or self.visibility is not None:
                raise ValueError("grant needs only username and mode")
        elif self.visibility is None or self.username is not None or self.mode is not None:
            raise ValueError("visibility needs only the requested visibility")
        return self


class Grant(Model):
    username: Username
    mode: Literal["view", "edit"]


class Sharing(Model):
    schema_version: Literal[1] = 1
    project: Project
    head: Head
    grants: tuple[Grant, ...] = Field(max_length=100)
