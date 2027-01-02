"""Only scoped native functions; no runtime table reads/writes for study content."""

from __future__ import annotations

import hashlib

import psycopg

from jobs.common.data_access.contracts import canonical_json
from jobs.common.projects.models import (
    ProjectCapacity,
    ProjectConflict,
    ProjectError,
    ProjectForbidden,
    ProjectUnavailable,
)
from jobs.common.projects.service import Registry as ProjectRegistry
from jobs.common.studies.admin import TABLES
from jobs.common.studies.models import MAX_BYTES, Envelope, Template
from jobs.common.studies.privacy import configure as private_database


class Registry(ProjectRegistry):
    def __enter__(self):
        super().__enter__()
        try:
            private_database(self.db)
            safe = self.db.execute(
                "SELECT count(*)=%s AND coalesce(bool_and(relrowsecurity AND relforcerowsecurity "
                "AND NOT pg_has_role(session_user,relowner,'MEMBER') "
                "AND NOT has_table_privilege(session_user,oid,'INSERT,UPDATE,DELETE,TRUNCATE') "
                "AND NOT has_any_column_privilege(session_user,oid,"
                "'INSERT,UPDATE,REFERENCES')),false) "
                "FROM pg_class WHERE relnamespace='public'::regnamespace AND relname=ANY(%s)",
                (len(TABLES) + 1, [*TABLES, "publication_record"]),
            ).fetchone()
            if safe != (True,):
                raise ProjectError("research record authority unavailable")
            self.db.commit()
            return self
        except Exception:
            self.state.close()
            raise

    def call(self, statement, params, *, many=False):
        try:
            cursor = self.db.execute(statement, params)
            result = cursor.fetchall() if many else cursor.fetchone()
            self.db.commit()
            return result
        except psycopg.Error as error:
            self.db.rollback()
            if error.sqlstate == "P0002":
                raise ProjectUnavailable("research record unavailable") from None
            if error.sqlstate == "40001":
                raise ProjectConflict(
                    "research record changed; read its current revision"
                ) from None
            if error.sqlstate == "42501":
                raise ProjectForbidden("research record mutation unavailable") from None
            if error.sqlstate == "22023":
                raise ValueError("invalid research record request") from None
            if error.sqlstate == "54000":
                raise ProjectCapacity("approved research record capacity exceeded") from None
            raise ProjectError("research record authority unavailable") from None

    def options(self, actor, project):
        value = self.call("SELECT study_options(%s,%s,%s)", (self.config.hub, actor, project))
        if not value or value[0] is None:
            raise ProjectError("research record authority not configured")
        return value[0]

    def template(self, actor, project, pin):
        row = self.call(
            "SELECT study_template_get(%s,%s,%s,%s,%s)",
            (self.config.hub, actor, project, pin.id, pin.revision),
        )
        if not row or row[0] is None:
            raise ProjectUnavailable("research template unavailable")
        raw = bytes(row[0])
        if len(raw) > 32000 or hashlib.sha256(raw).hexdigest() != pin.sha256:
            raise ProjectError("research template integrity unavailable")
        template = Template.model_validate_json(raw)
        if template.id != pin.id:
            raise ProjectError("research template identity unavailable")
        return template

    def read(self, actor, project, identifier, revision=None, version=None):
        return self.call(
            "SELECT * FROM study_read(%s,%s,%s,%s,%s,%s)",
            (self.config.hub, actor, project, identifier, revision, version),
        )

    def head(self, actor, project, identifier):
        row = self.call(
            "SELECT study_head(%s,%s,%s,%s)", (self.config.hub, actor, project, identifier)
        )
        if not row or row[0] is None:
            raise ProjectUnavailable("research record unavailable")
        return row[0]

    def write(self, actor, project, identifier, request):
        value = Envelope(
            record=identifier,
            revision=request.expected_revision + 1,
            operation=request.operation,
            author=actor,
            policy=request.policy,
            template=request.template,
            content=request.content,
        )
        raw = canonical_json(value.model_dump(mode="json"))
        if len(raw) > MAX_BYTES:
            raise ValueError("research record byte limit")
        return self.call(
            "SELECT study_write(%s,%s,%s,%s,%s,%s,%s)",
            (
                self.config.hub,
                actor,
                project,
                identifier,
                request.expected_revision,
                request.expected_etag,
                raw,
            ),
        )[0]
