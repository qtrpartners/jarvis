"""Current record/project/evidence rights over immutable, retained product content."""

from __future__ import annotations

import hashlib
from contextlib import contextmanager
from types import SimpleNamespace

import psycopg
from psycopg.types.json import Jsonb
from pydantic import TypeAdapter

from jobs.common.analysis import AnalysisDenied
from jobs.common.data_access.contracts import canonical_json
from jobs.common.data_access.models import Name
from jobs.common.projects.models import (
    Digest,
    ObjectPage,
    ProjectConflict,
    ProjectError,
    ProjectForbidden,
    ProjectUnavailable,
    Reference,
    Search,
)
from jobs.common.projects.publications import Publications
from jobs.common.studies.models import (
    ID,
    MAX_BYTES,
    Access,
    Envelope,
    Grant,
    Head,
    History,
    Options,
    Policy,
    Receipt,
    Record,
    Records,
    RevisionHeader,
    Save,
    Sharing,
    TemplateChange,
    TemplatePage,
    TemplatePin,
    TemplateReceipt,
    TemplateView,
)
from jobs.common.studies.store import Registry
from jobs.common.workspaces.models import WorkspaceError


def checked(model, value, *, raw=False):
    try:
        return model.model_validate_json(value) if raw else model.model_validate(value)
    except (ValueError, TypeError):
        raise ProjectError("research record integrity unavailable") from None


class Service:
    def __init__(self, projects):
        self.projects = projects
        self.config, self.env = projects.config, projects.env

    @contextmanager
    def scoped(self, actor, project):
        TypeAdapter(Name).validate_python(actor)
        TypeAdapter(Name).validate_python(project)
        if not self.config.research_records:
            raise ProjectUnavailable("research records unavailable")
        try:
            with Registry(self.config, self.env) as registry:
                definition, user = self.projects._project(registry, actor, project)
                yield registry, definition, user
        except (psycopg.Error, WorkspaceError):
            raise ProjectError("research record authority unavailable") from None

    def options(self, actor, project):
        with self.scoped(actor, project) as (registry, definition, _):
            values = registry.options(actor, project)
            policies = []
            for item in values["policies"]:
                value = checked(Policy, item["definition"])
                if (value.hub, value.project, value.environment) != (
                    self.config.hub,
                    project,
                    self.config.environment,
                ) or hashlib.sha256(
                    canonical_json(value.model_dump(mode="json"))
                ).hexdigest() != item["sha256"]:
                    raise ProjectError("research policy scope unavailable")
                policies.append(value)
            templates = []
            for item in values["templates"]:
                value = checked(TemplateView, item)
                registry.template(actor, project, value.pin)
                templates.append(value)
            self.projects._project(registry, actor, project)
            return Options(project=definition, policies=tuple(policies), templates=tuple(templates))

    def evidence(self, actor, project, links, user):
        references = []
        for link in links:
            value = self.projects.object(actor, project, link.kind, link.id, link.version)
            if link.kind == "dataset":
                # A metadata query grant alone does not approve storing derived
                # findings. Reuse the individual's native report-disclosure guard.
                mapping = user.analysis.data.datasets[link.id]
                pin = SimpleNamespace(
                    dataset=link.id,
                    mapping_hash=hashlib.sha256(mapping.model_dump_json().encode()).hexdigest(),
                )
                try:
                    with Publications(self.config, user, self.env) as native:
                        native.store.require_inputs((pin,), "report")
                except AnalysisDenied:
                    raise ProjectUnavailable("research evidence unavailable") from None
            references.append(value.object)
        return tuple(references)

    def template_view(self, actor, project, pin):
        pin = TemplatePin.model_validate(pin)
        with self.scoped(actor, project) as (registry, _, _):
            enabled = any(t.pin.id == pin.id for t in self.options(actor, project).templates)
            return TemplateView(
                pin=pin, definition=registry.template(actor, project, pin), enabled=enabled
            )

    def publish_template(self, actor, project, identifier, request):
        TypeAdapter(Name).validate_python(identifier)
        request = TemplateChange.model_validate(request)
        if request.definition.id != identifier:
            raise ValueError("template identity differs from its route")
        if self.config.environment == "prod":
            raise ProjectForbidden("research configuration is read only in production")
        raw = canonical_json(request.definition.model_dump(mode="json"))
        if len(raw) > 32000:
            raise ValueError("template byte limit")
        with self.scoped(actor, project) as (registry, definition, _):
            if actor not in {definition.owner, definition.backup_owner}:
                raise ProjectUnavailable("research configuration unavailable")
            result = registry.call(
                "SELECT study_template_publish(%s,%s,%s,%s,%s,%s)",
                (
                    self.config.hub,
                    actor,
                    project,
                    raw,
                    request.expected_revision,
                    request.operation,
                ),
            )[0]
            return checked(TemplateReceipt, {"project": definition, **result})

    def template_page(self, actor, project, identifier, pin=None):
        TypeAdapter(Name).validate_python(identifier)
        if pin is not None:
            pin = TemplatePin.model_validate(pin)
        with self.scoped(actor, project) as (registry, definition, _):
            if pin is None:
                options = self.options(actor, project)
                view = next((t for t in options.templates if t.pin.id == identifier), None)
                if view is None:
                    raise ProjectUnavailable("research template unavailable")
            else:
                if pin.id != identifier:
                    raise ValueError("template identity mismatch")
                view = self.template_view(actor, project, pin)
            self.projects._project(registry, actor, project)
            return TemplatePage(project=definition, template=view)

    def _read(self, registry, definition, user, actor, identifier, revision=None, version=None):
        project = definition.id
        row = registry.read(actor, project, identifier, revision, version)
        if not row:
            raise ProjectUnavailable("research record unavailable")
        head = checked(Head, row[0])
        selected = RevisionHeader(revision=row[3], sha256=row[2], created_at=row[4], author=row[5])
        value, evidence = None, ()
        if row[1] is not None:
            raw = bytes(row[1])
            if len(raw) > MAX_BYTES or hashlib.sha256(raw).hexdigest() != row[2]:
                raise ProjectError("research revision integrity unavailable")
            candidate = checked(Envelope, raw, raw=True)
            if (candidate.record, candidate.revision, candidate.author) != (
                identifier,
                selected.revision,
                selected.author,
            ):
                raise ProjectError("research revision identity unavailable")
            template = registry.template(actor, project, candidate.template)
            try:
                candidate.content.validate_template(template)
            except ValueError:
                raise ProjectError("research revision schema unavailable") from None
            try:
                evidence = self.evidence(actor, project, candidate.content.evidence, user)
                value = candidate
            except ProjectUnavailable:
                pass
        if value is None and head.owner != actor:
            raise ProjectUnavailable("research record unavailable")
        current = checked(Head, registry.head(actor, project, identifier))
        if (
            revision is None
            and version is None
            and (current.revision != selected.revision or current.sha256 != selected.sha256)
        ):
            raise ProjectConflict("research record changed while reading")
        self.projects._project(registry, actor, project)
        return Record(
            project=definition,
            head=current,
            selected=selected,
            availability="retained" if value is not None else "unavailable",
            revision=value,
            evidence=evidence,
        )

    def read(self, actor, project, identifier, revision=None, version=None):
        TypeAdapter(ID).validate_python(identifier)
        if revision is not None and (
            type(revision) is not int or not 1 <= revision <= 9007199254740991
        ):
            raise ValueError("invalid revision")
        if version is not None:
            TypeAdapter(Digest).validate_python(version)
        if revision is not None and version is None:
            raise ValueError("exact revision reads require their digest")
        with self.scoped(actor, project) as (registry, definition, user):
            return self._read(registry, definition, user, actor, identifier, revision, version)

    def list(self, actor, project, search=None):
        selected = search or Search()
        with self.scoped(actor, project) as (registry, definition, user):
            rows = registry.call(
                "SELECT * FROM study_list(%s,%s,%s,%s)",
                (self.config.hub, actor, project, selected.q),
                many=True,
            )
            records = []
            for (identifier,) in rows:
                try:
                    record = self._read(registry, definition, user, actor, identifier)
                except ProjectUnavailable:
                    continue
                if record.revision is None and selected.q:
                    continue
                records.append(record)
                if len(records) > selected.limit:
                    break
            self.projects._project(registry, actor, project)
            return Records(
                project=definition,
                records=tuple(records[: selected.limit]),
                truncated=len(records) > selected.limit,
            )

    def save(self, actor, project, identifier, request):
        TypeAdapter(ID).validate_python(identifier)
        request = Save.model_validate(request)
        if self.config.environment == "prod":
            raise ProjectForbidden("research records are read only in production")
        with self.scoped(actor, project) as (registry, definition, user):
            template = registry.template(actor, project, request.template)
            request.content.validate_template(template)
            self.evidence(actor, project, request.content.evidence, user)
            self.projects._project(registry, actor, project)
            result = registry.write(actor, project, identifier, request)
            return checked(Receipt, {"project": definition, **result})

    def history(self, actor, project, identifier, before=None, limit=20):
        TypeAdapter(ID).validate_python(identifier)
        if not 1 <= limit <= 50 or (before is not None and not 1 <= before <= 9007199254740991):
            raise ValueError("invalid history window")
        with self.scoped(actor, project) as (registry, definition, user):
            self._read(registry, definition, user, actor, identifier)
            rows = registry.call(
                "SELECT * FROM study_history(%s,%s,%s,%s,%s,%s)",
                (self.config.hub, actor, project, identifier, before, limit + 1),
                many=True,
            )
            revisions = tuple(
                RevisionHeader(revision=r[0], sha256=r[1], author=r[2], created_at=r[3])
                for r in rows[:limit]
            )
            head = checked(Head, registry.head(actor, project, identifier))
            return History(
                project=definition, head=head, revisions=revisions, truncated=len(rows) > limit
            )

    def sharing(self, actor, project, identifier):
        TypeAdapter(ID).validate_python(identifier)
        with self.scoped(actor, project) as (registry, definition, _):
            head = checked(Head, registry.head(actor, project, identifier))
            if head.owner != actor:
                raise ProjectUnavailable("research sharing unavailable")
            rows = registry.call(
                "SELECT * FROM study_sharing(%s,%s,%s,%s)",
                (self.config.hub, actor, project, identifier),
                many=True,
            )
            if len(rows) > 100:
                raise ProjectError("research grant limit")
            self.projects._project(registry, actor, project)
            return Sharing(
                project=definition,
                head=head,
                grants=tuple(Grant(username=r[0], mode=r[1]) for r in rows),
            )

    def access(self, actor, project, identifier, request):
        TypeAdapter(ID).validate_python(identifier)
        request = Access.model_validate(request)
        if self.config.environment == "prod":
            raise ProjectForbidden("research records are read only in production")
        with self.scoped(actor, project) as (registry, definition, _):
            result = registry.call(
                "SELECT study_access(%s,%s,%s,%s,%s)",
                (
                    self.config.hub,
                    actor,
                    project,
                    identifier,
                    Jsonb(request.model_dump(mode="json")),
                ),
            )[0]
            return checked(Receipt, {"project": definition, **result})

    def references(self, actor, project, query=""):
        page = self.list(actor, project, Search(q=query, limit=100))
        return tuple(self.reference(record) for record in page.records)

    @staticmethod
    def reference(record):
        return Reference(
            kind="study",
            id=record.head.id,
            version=record.selected.sha256,
            title=record.revision.content.title
            if record.revision
            else "Research record unavailable",
            description="Versioned research record · revision " + str(record.selected.revision),
            state="retained" if record.revision else "unavailable",
        )

    def object(self, actor, project, identifier, version):
        record = self.read(actor, project, identifier, version=version)
        return ObjectPage(
            project=record.project, object=self.reference(record), related=record.evidence
        )
