"""Typed publication content, owner retention policy and review provenance."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from jobs.common.data_access.contracts import canonical_json
from jobs.common.data_access.models import Model, Name
from jobs.common.research.models import Digest, RunManifest

Lifecycle = Literal["scratch", "active", "published", "regulated"]


class RetentionPolicy(Model):
    id: Name
    environment: Literal["dev", "stage", "prod"]
    project: Name
    lifecycle: Lifecycle
    minimum_seconds: int = Field(ge=0, le=315360000)
    expiry_seconds: int | None = Field(default=None, ge=0, le=315360000)
    delete_enabled: bool = False
    approved_by: Name
    download_roots: tuple[str, ...] = Field(default=(), max_length=16)

    @model_validator(mode="after")
    def retention(self) -> RetentionPolicy:
        if any(not Path(root).is_absolute() for root in self.download_roots):
            raise ValueError("approved download roots must be absolute paths")
        if self.expiry_seconds is not None and self.expiry_seconds < self.minimum_seconds:
            raise ValueError("expiry precedes minimum retention")
        if self.delete_enabled and self.expiry_seconds is None:
            raise ValueError("deletion requires an explicit approved expiry")
        return self


class MetricFormat(Model):
    key: str = Field(min_length=1, max_length=128)
    label: str = Field(min_length=1, max_length=150)
    decimals: int = Field(default=4, ge=0, le=10)
    unit: str = Field(default="", max_length=30)


class ReportSection(Model):
    id: Name
    title: str = Field(min_length=1, max_length=200)
    kind: Literal["text", "metrics", "bar_chart"]
    text: str = Field(default="", max_length=12000)
    metrics: tuple[MetricFormat, ...] = Field(default=(), max_length=30)

    @model_validator(mode="after")
    def content(self) -> ReportSection:
        if self.kind == "text" and (not self.text or self.metrics):
            raise ValueError("text sections require text and no metrics")
        if self.kind != "text" and (not self.metrics or self.text):
            raise ValueError("metric sections require explicit metric selections")
        if len({m.key for m in self.metrics}) != len(self.metrics):
            raise ValueError("duplicate section metric")
        return self


class ReportSpec(Model):
    schema_version: Literal[1] = 1
    title: str = Field(min_length=1, max_length=200)
    subtitle: str = Field(default="", max_length=500)
    sections: tuple[ReportSection, ...] = Field(min_length=1, max_length=24)
    accent: str = Field(default="#174b69", pattern=r"^#[0-9a-fA-F]{6}$")
    page_size: Literal["A4", "Letter"] = "A4"

    @model_validator(mode="after")
    def unique_sections(self) -> ReportSpec:
        if len({s.id for s in self.sections}) != len(self.sections):
            raise ValueError("duplicate report section")
        return self


class RendererIdentity(Model):
    format: Literal["rex005_report_v1"] = "rex005_report_v1"
    reportlab_version: str = Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    font_sha256: Digest
    source_sha256: Digest
    runtime_hash: Digest
    runtime: dict[str, str]

    @model_validator(mode="after")
    def inventory(self) -> RendererIdentity:
        if hashlib.sha256(canonical_json(self.runtime)).hexdigest() != self.runtime_hash:
            raise ValueError("renderer runtime inventory hash mismatch")
        return self


class ReportDraft(Model):
    schema_version: Literal[1] = 1
    manifest: RunManifest
    spec: ReportSpec
    source: dict[str, str] = Field(min_length=1, max_length=1000)
    renderer: RendererIdentity
    author: Name
    author_login: Name

    @model_validator(mode="after")
    def matches_run(self) -> ReportDraft:
        metrics(self.manifest.metrics)
        if len(self.manifest.inputs) > 128:
            raise ValueError("report exceeds the explicit snapshot-provenance ceiling")
        if self.author != self.manifest.request.actor:
            raise ValueError("report author differs from run actor")
        if set(self.source) != set(self.manifest.code.source_files):
            raise ValueError("report must retain every reviewed source file")
        for section in self.spec.sections:
            if any(item.key not in self.manifest.metrics for item in section.metrics):
                raise ValueError("report refers to a missing run metric")
        return self


class ReviewProvenance(Model):
    review_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    draft_sha256: Digest
    reviewer: Name
    reviewer_login: Name
    reviewed_at: AwareDatetime


class ArtifactDigest(Model):
    sha256: Digest
    bytes: int = Field(ge=1, le=8_000_000)


class ReportBundle(Model):
    schema_version: Literal[1] = 1
    draft: ReportDraft
    publication: ReviewProvenance
    html: str = Field(min_length=1, max_length=10_700_000)
    pdf: str = Field(min_length=1, max_length=10_700_000)
    artifacts: dict[Literal["report.html", "report.pdf"], ArtifactDigest]

    @model_validator(mode="after")
    def artifact_set(self) -> ReportBundle:
        if set(self.artifacts) != {"report.html", "report.pdf"}:
            raise ValueError("report requires both HTML and PDF artifact identities")
        return self


def metrics(value: object) -> dict[str, float]:
    if (
        not isinstance(value, dict)
        or not 1 <= len(value) <= 100
        or any(
            not isinstance(k, str)
            or not 1 <= len(k) <= 128
            or isinstance(v, bool)
            or not isinstance(v, (int, float))
            or not math.isfinite(v)
            for k, v in value.items()
        )
    ):
        raise ValueError("research results must be bounded finite numeric metrics")
    return {k: float(v) for k, v in value.items()}
