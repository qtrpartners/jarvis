"""Bounded project/reference reads with fresh native checks and no authority cache."""

from __future__ import annotations

import hashlib
from typing import Any

from psycopg.types.json import Jsonb
from pydantic import TypeAdapter

from jobs.common.data_access.models import Name
from jobs.common.projects.admin import TABLES
from jobs.common.projects.dashboards import Dashboards, viewer_path
from jobs.common.projects.documents import Documents
from jobs.common.projects.models import (
    DashboardHandoff,
    Digest,
    Kind,
    ObjectID,
    ObjectPage,
    Page,
    Project,
    ProjectConflict,
    ProjectError,
    ProjectForbidden,
    Projects,
    ProjectUnavailable,
    Reference,
    ReportFormat,
    Search,
    WorkspaceHandoff,
)
from jobs.common.projects.publications import Publications
from jobs.common.projects.runs import Runs
from jobs.common.projects.workspaces import (
    notebook_path,
    read_workspace,
)
from jobs.common.projects.workspaces import (
    version as workspace_version,
)
from jobs.common.research.governance import Rule
from jobs.common.workspaces.models import HubConfig
from jobs.common.workspaces.store import Registry as WorkspaceRegistry


class Registry(WorkspaceRegistry):
    def __enter__(self):
        super().__enter__()
        try:
            self.db.execute("SET statement_timeout='5s'; SET lock_timeout='1s'", prepare=False)
            safe = self.db.execute(
                "SELECT count(*)=%s AND coalesce(bool_and(c.relrowsecurity "
                "AND c.relforcerowsecurity AND NOT pg_has_role(session_user,c.relowner,'MEMBER') "
                "AND NOT has_table_privilege(session_user,c.oid,'INSERT,UPDATE,DELETE,TRUNCATE') "
                "AND NOT has_any_column_privilege(session_user,c.oid,"
                "'INSERT,UPDATE,REFERENCES')),false) "
                "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname='public' AND c.relname=ANY(%s)",
                (len(TABLES), list(TABLES)),
            ).fetchone()
            if safe != (True,):
                raise ProjectError("project registry unavailable")
            self.db.commit()
            return self
        except Exception:
            self.state.close()
            raise


class Service:
    def __init__(self, config: HubConfig, env: dict[str, str]):
        self.config, self.env = config, dict(env)

    def _project(self, registry: Registry, actor: str, identifier: str):
        TypeAdapter(Name).validate_python(actor)
        TypeAdapter(Name).validate_python(identifier)
        user, _ = registry.user(actor)
        if user.issuer != self.config.auth_issuer or identifier != self.config.project:
            raise ProjectUnavailable("project unavailable")
        row = registry.db.execute(
            "SELECT team_project_read(%s,%s,%s)", (self.config.hub, actor, identifier)
        ).fetchone()
        if not row or row[0] is None:
            raise ProjectUnavailable("project unavailable")
        return Project.model_validate(row[0]), user

    def list(self, actor: str) -> Projects:
        try:
            with Registry(self.config, self.env) as registry:
                try:
                    project, _ = self._project(registry, actor, self.config.project)
                except ProjectUnavailable:
                    return Projects(items=())
                return Projects(items=(project,))
        except ProjectUnavailable:
            raise
        except Exception:
            raise ProjectError("project registry unavailable") from None

    def _workspace_objects(
        self, registry: Registry, actor: str, project: str, user, search: Search
    ):
        if len(user.analysis.data.datasets) > 256:
            raise ProjectError("project dataset discovery exceeds its supported bound")
        candidates = sorted(set(user.analysis.data.datasets) & set(user.analysis.grants))
        allowed = {}
        for name, authority in registry.db.execute(
            "SELECT x.name,team_project_dataset(%s,%s,%s,x.name) "
            "FROM jsonb_array_elements_text(%s::jsonb) AS x(name)",
            (self.config.hub, actor, project, Jsonb(candidates)),
        ).fetchall():
            if authority is None:
                continue
            # Reuse native governance's strict Rule contract. Discovery requires
            # a full-mapping metadata grant and never requests a data query.
            rule = Rule.model_validate(authority["rule"])
            mapping = user.analysis.data.datasets[name]
            digest = hashlib.sha256(mapping.model_dump_json().encode()).hexdigest()
            classifications = {rule.classification, *rule.fields.values()}
            if (
                authority["purpose"] == "operations"
                or digest != rule.mapping_hash
                or set(rule.fields) != set(mapping.columns)
                or "unknown" in classifications
                or ("restricted" in classifications and authority["purpose"] != "restricted")
                or "query" not in rule.operations
                or set(rule.columns) != set(mapping.columns)
            ):
                continue
            allowed[name] = hashlib.sha256((digest + "/" + rule.digest).encode()).hexdigest()
        references = []
        for name in sorted(allowed):
            documented = user.analysis.catalog.get(name, {})
            description = documented.get("description", "Registered dataset mapping")
            if not isinstance(description, str):
                raise ProjectError("project catalog metadata unavailable")
            description = description[:2000]
            reference = Reference(
                kind="dataset",
                id=name,
                version=allowed[name],
                title=name,
                description=description,
                state="registered",
            )
            if search.q.casefold() in (name + " " + description).casefold():
                references.append(reference)
        for identifier, digest in registry.db.execute(
            "SELECT id,sha256 FROM team_project_checkpoints(%s,%s,%s,%s)",
            (self.config.hub, actor, project, search.q),
        ).fetchall():
            references.append(
                Reference(
                    kind="checkpoint",
                    id=identifier,
                    version=digest,
                    title="Source checkpoint " + identifier,
                    description="Your retained immutable workspace source",
                    state="retained",
                )
            )
        workspace = read_workspace(registry, actor, project)
        reference = workspace.reference
        if (
            search.q.casefold()
            in (reference.id + " " + reference.title + " " + reference.description).casefold()
        ):
            references.append(reference)
        return references

    def page(self, actor: str, identifier: str, search: Search | None = None) -> Page:
        selected = search or Search()
        try:
            with Registry(self.config, self.env) as registry:
                project, user = self._project(registry, actor, identifier)
                references = []
                if selected.kind is None or selected.kind in {"dataset", "checkpoint", "workspace"}:
                    references = self._workspace_objects(
                        registry, actor, identifier, user, selected
                    )
                    if selected.kind:
                        references = [r for r in references if r.kind == selected.kind]
                published = []
                sources = []
                completed = []
                if selected.kind in {None, "run", "report", "repository"}:
                    with Publications(self.config, user, self.env) as publications:
                        if selected.kind in {None, "run", "report"}:
                            published = publications.candidates(selected.q)
                        if selected.kind in {None, "run"}:
                            completed = Runs(publications).candidates(selected.q)
                        if selected.kind in {None, "repository"}:
                            sources = publications.sources(
                                selected.q, repository=project.repository
                            )
                seen = set()
                for record in published:
                    for reference in (record.run, record.report):
                        if selected.kind and reference.kind != selected.kind:
                            continue
                        key = (reference.kind, reference.id, reference.version)
                        if key not in seen:
                            references.append(reference)
                            seen.add(key)
                if self.config.dashboards and selected.kind in {None, "dashboard"}:
                    with Dashboards(self.config, self.env, actor) as dashboards:
                        references.extend(d.reference for d in dashboards.candidates(selected.q))
                if self.config.collaboration and selected.kind in {None, "document"}:
                    with Documents(self.config, self.env, actor) as documents:
                        references.extend(d.reference for d in documents.candidates(selected.q))
                references.extend(s.reference for s in sources)
                references.extend(r.reference for r in completed)
                if self.config.research_records and selected.kind in {None, "study"}:
                    from jobs.common.studies.service import Service as Studies

                    references.extend(Studies(self).references(actor, identifier, selected.q))
                self._project(registry, actor, identifier)
                return Page(
                    project=project,
                    objects=tuple(references[: selected.limit]),
                    truncated=len(references) > selected.limit,
                )
        except ProjectUnavailable:
            raise
        except Exception:
            raise ProjectError("project registry unavailable") from None

    def object(self, actor: str, identifier: str, kind: Kind, object_id: str, version: str):
        TypeAdapter(Kind).validate_python(kind)
        TypeAdapter(ObjectID).validate_python(object_id)
        TypeAdapter(Digest).validate_python(version)
        # Exact identifier searches can find an older retained checkpoint even
        # when it is outside the default recent result window.
        try:
            with Registry(self.config, self.env) as registry:
                project, user = self._project(registry, actor, identifier)
                if kind == "study":
                    from jobs.common.studies.service import Service as Studies

                    return Studies(self).object(actor, identifier, object_id, version)
                if kind == "document":
                    if not self.config.collaboration:
                        raise ProjectUnavailable("Document unavailable")
                    with Documents(self.config, self.env, actor) as documents:
                        records = documents.candidates(identifier=object_id)
                        if not records or records[0].reference.version != version:
                            raise ProjectUnavailable("Document snapshot unavailable")
                        selected = records[0]
                        documents.verified(selected)
                        self._project(registry, actor, identifier)
                        documents.check(selected)
                    return ObjectPage(
                        project=project, object=selected.reference, document=selected.snapshot
                    )
                if kind == "repository":
                    with Publications(self.config, user, self.env) as publications:
                        sources = publications.sources(
                            identifier=object_id, version=version, repository=project.repository
                        )
                        if not sources:
                            raise ProjectUnavailable("Retained source unavailable")
                        source = sources[0]
                        publications.verified_source(source)
                        related = publications.candidates(
                            kind="report", identifier=object_id, version=version
                        )
                        if not related:
                            raise ProjectUnavailable("Retained source unavailable")
                        self._project(registry, actor, identifier)
                        publications.check(object_id, version)
                    return ObjectPage(
                        project=project,
                        object=source.reference,
                        repository=source.snapshot,
                        related=(related[0].run, related[0].report),
                    )
                if kind == "dashboard":
                    if not self.config.dashboards:
                        raise ProjectUnavailable("Dashboard unavailable")
                    with Dashboards(self.config, self.env, actor) as dashboards:
                        records = dashboards.candidates(identifier=object_id)
                        if not records or records[0].reference.version != version:
                            raise ProjectUnavailable("Dashboard exact release unavailable")
                        selected = records[0]
                        dashboards.verify(selected.snapshot)
                        self._project(registry, actor, identifier)
                        dashboards.check(selected.snapshot)
                    return ObjectPage(
                        project=project, object=selected.reference, dashboard=selected.snapshot
                    )
                if kind == "workspace":
                    if object_id != actor:
                        raise ProjectUnavailable("project reference unavailable")
                    workspace = read_workspace(registry, actor, identifier)
                    project, _ = self._project(registry, actor, identifier)
                    current_user, current_policy = registry.user(actor)
                    if (
                        workspace.reference.version != version
                        or workspace_version(current_user, current_policy) != version
                    ):
                        raise ProjectUnavailable("project reference unavailable")
                    return ObjectPage(
                        project=project,
                        object=workspace.reference,
                        workspace=workspace.snapshot,
                        related=(workspace.snapshot.latest_checkpoint,)
                        if workspace.snapshot.latest_checkpoint
                        else (),
                    )
                if kind in {"run", "report"}:
                    with Publications(self.config, user, self.env) as publications:
                        records = publications.candidates(
                            kind=kind,
                            identifier=object_id,
                            version=version,
                        )
                        if not records:
                            if kind == "run":
                                runs = Runs(publications)
                                completed = runs.candidates(identifier=object_id, version=version)
                                if completed:
                                    retained = completed[0]
                                    manifest = runs.verified(retained)
                                    related = runs.reports(manifest)
                                    self._project(registry, actor, identifier)
                                    runs.check(retained)
                                    for report in related:
                                        publications.check(report.id, report.version)
                                    return ObjectPage(
                                        project=project,
                                        object=retained.reference,
                                        run=retained.snapshot,
                                        related=related,
                                    )
                            raise ProjectUnavailable("project reference unavailable")
                        record = records[0]
                        draft, _ = publications.verified(record.report.id, version)
                        if kind == "run" and draft.manifest.request.run_id != object_id:
                            raise ProjectUnavailable("project reference unavailable")
                        self._project(registry, actor, identifier)
                        publications.check(record.report.id, version)
                    return ObjectPage(
                        project=project,
                        object=record.run if kind == "run" else record.report,
                        related=(record.report if kind == "run" else record.run,),
                    )
                for reference in self._workspace_objects(
                    registry, actor, identifier, user, Search(q=object_id, limit=100)
                ):
                    if (reference.kind, reference.id, reference.version) == (
                        kind,
                        object_id,
                        version,
                    ):
                        return ObjectPage(project=project, object=reference)
                raise ProjectUnavailable("project reference unavailable")
        except ProjectUnavailable:
            raise
        except Exception:
            raise ProjectError("project registry unavailable") from None

    def workspace_open(self, actor: str, identifier: str, workspace_id: str, version: str):
        value = self.object(actor, identifier, "workspace", workspace_id, version)
        if self.config.environment == "prod":
            raise ProjectForbidden("Notebook opening is unavailable in production")
        if value.workspace is None or not value.workspace.can_open:
            raise ProjectConflict("Workspace state is unavailable; refresh before opening")
        return WorkspaceHandoff(
            project=value.project,
            object=value.object,
            workspace=value.workspace,
            url=notebook_path(actor),
        )

    def dashboard_open(self, actor: str, identifier: str, release: str, version: str):
        value = self.object(actor, identifier, "dashboard", release, version)
        if value.dashboard is None:
            raise ProjectUnavailable("Dashboard unavailable")
        return DashboardHandoff(
            project=value.project,
            object=value.object,
            dashboard=value.dashboard,
            url=viewer_path(value.dashboard),
        )

    def report(
        self, actor: str, identifier: str, report_id: str, version: str, format: ReportFormat
    ):
        TypeAdapter(ObjectID).validate_python(report_id)
        TypeAdapter(Digest).validate_python(version)
        TypeAdapter(ReportFormat).validate_python(format)
        try:
            with Registry(self.config, self.env) as registry:
                _, user = self._project(registry, actor, identifier)
                with Publications(self.config, user, self.env) as publications:
                    artifact = publications.artifact(report_id, version, format)
                    self._project(registry, actor, identifier)
                    publications.check(report_id, version)
                return artifact
        except ProjectUnavailable:
            raise
        except Exception:
            raise ProjectError("project registry unavailable") from None

    def document_source(self, actor: str, identifier: str, snapshot: str, version: str):
        TypeAdapter(ObjectID).validate_python(snapshot)
        TypeAdapter(Digest).validate_python(version)
        try:
            with Registry(self.config, self.env) as registry:
                self._project(registry, actor, identifier)
                if not self.config.collaboration:
                    raise ProjectUnavailable("Document unavailable")
                with Documents(self.config, self.env, actor) as documents:
                    records = documents.candidates(identifier=snapshot)
                    if not records or records[0].reference.version != version:
                        raise ProjectUnavailable("Document snapshot unavailable")
                    artifact = documents.verified(records[0])
                    self._project(registry, actor, identifier)
                    documents.check(records[0])
                    return artifact
        except ProjectUnavailable:
            raise
        except Exception:
            raise ProjectError("project registry unavailable") from None


def json_value(value) -> dict[str, Any]:
    return value.model_dump(mode="json")
