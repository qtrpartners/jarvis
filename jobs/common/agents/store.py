"""Scoped native controller functions; the agent never receives DB credentials."""

import psycopg

from jobs.common.agents.admin import TABLES
from jobs.common.projects.models import (
    ProjectCapacity,
    ProjectConflict,
    ProjectError,
    ProjectForbidden,
    ProjectUnavailable,
)
from jobs.common.projects.service import Registry as Projects
from jobs.common.studies.privacy import configure as private_database


class Registry(Projects):
    def __exit__(self, *args):
        # ES-03 discards a native connection after SQL errors. Its already-closed
        # transaction must not replace a known conflict/denial with a rollback error.
        if self.db.closed:
            self.state.close()
        else:
            super().__exit__(*args)

    def __enter__(self):
        super().__enter__()
        try:
            private_database(self.db)
            safe = self.db.execute(
                "SELECT count(*)=%s AND coalesce(bool_and(relrowsecurity AND relforcerowsecurity "
                "AND NOT pg_has_role(session_user,relowner,'MEMBER') "
                "AND NOT has_table_privilege(session_user,oid,"
                "'SELECT,INSERT,UPDATE,DELETE,TRUNCATE') "
                "AND NOT has_any_column_privilege(session_user,oid,"
                "'SELECT,INSERT,UPDATE,REFERENCES')"
                "),FALSE) FROM pg_class WHERE relnamespace='public'::regnamespace "
                "AND relname=ANY(%s)",
                (len(TABLES), list(TABLES)),
            ).fetchone()
            if safe != (True,):
                raise ProjectError("agent authority unavailable")
            self.db.commit()
            return self
        except Exception:
            self.state.close()
            raise

    def call(self, statement, params):
        try:
            row = self.db.execute(statement, params).fetchone()
            self.db.commit()
            if not row or row[0] is None:
                raise ProjectUnavailable("agent unavailable")
            return row[0]
        except psycopg.Error as error:
            if not self.db.closed:
                self.db.rollback()
            if error.sqlstate == "P0002":
                raise ProjectUnavailable("agent unavailable") from None
            if error.sqlstate in {"40001", "23505"}:
                raise ProjectConflict("agent context changed") from None
            if error.sqlstate == "54000":
                raise ProjectCapacity("agent capacity exceeded") from None
            if error.sqlstate == "42501":
                raise ProjectForbidden("current human action approval required") from None
            if error.sqlstate == "22023":
                raise ValueError("invalid agent request") from None
            raise ProjectError("agent authority unavailable") from None
