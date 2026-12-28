"""Owner-reviewed app source, data disclosure and strict resource/audience envelopes."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Literal

from pydantic import Field, model_validator

from jobs.common.data_access.models import Model, Name
from jobs.common.research.models import Digest, RunManifest
from jobs.common.research.source_archive import decode


class App(Model):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,31}$")
    hub: Name
    owner: Name


class Viewer(Model):
    app: str = Field(pattern=r"^[a-z][a-z0-9_]{0,31}$")
    username: Name
    account: Name


class Limits(Model):
    max_viewers: int = Field(default=10, ge=1, le=10)
    max_starting: int = Field(default=2, ge=1, le=2)
    query_seconds: int = Field(default=30, ge=1, le=30)
    cold_seconds: int = Field(default=120, ge=1, le=120)
    revocation_seconds: int = Field(default=5, ge=1, le=5)
    ttl_seconds: int = Field(default=900, ge=10, le=900)
    idle_seconds: int = Field(default=120, ge=5, le=120)
    widget_bytes: int = Field(default=32768, ge=1024, le=32768)
    max_parameters: int = Field(default=16, ge=1, le=16)


class Release(Model):
    schema_version: Literal[1] = 1
    kind: Literal["live_dashboard"] = "live_dashboard"
    app: str = Field(pattern=r"^[a-z][a-z0-9_]{0,31}$")
    manifest: RunManifest
    source: dict[str, str] = Field(min_length=1, max_length=1000)
    entrypoint: str = Field(min_length=1, max_length=200)
    workspace_policy: Name
    data_bindings: dict[Name, Digest] = Field(min_length=1, max_length=100)
    audience_users: tuple[Name, ...] = Field(default=(), max_length=100)
    audience_groups: tuple[Name, ...] = Field(default=(), max_length=32)
    limits: Limits = Field(default_factory=Limits)
    parameter_schema: dict = Field(
        default_factory=lambda: {"type": "object", "additionalProperties": False}
    )
    data_disclosure: str = Field(min_length=1, max_length=2000)
    state_notice: Literal["Session state resets on reconnect or deployment."] = (
        "Session state resets on reconnect or deployment."
    )
    cache_mode: Literal["bypass"] = "bypass"
    readiness_parameters: dict = Field(default_factory=dict)
    readiness_metrics_sha256: Digest | None = None

    @model_validator(mode="after")
    def closure(self):
        files = decode(self.source, self.manifest.code)
        path = PurePosixPath(self.entrypoint)
        if (
            self.entrypoint not in files
            or not self.entrypoint.startswith("notebooks/marimo/")
            or path.suffix != ".py"
            or not (self.audience_users or self.audience_groups)
            or len(set(self.audience_users)) != len(self.audience_users)
            or len(set(self.audience_groups)) != len(self.audience_groups)
        ):
            raise ValueError("dashboard entrypoint or audience is invalid")
        from jobs.common.dashboard.parameters import schema

        schema(self.parameter_schema, maximum=self.limits.max_parameters)
        from jobs.common.dashboard.parameters import validate

        validate(
            self.readiness_parameters, self.parameter_schema, byte_limit=self.limits.widget_bytes
        )
        return self
