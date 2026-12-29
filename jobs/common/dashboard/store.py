"""Controller-side native app/session authority; all human grants remain SQL-owned."""

from jobs.common.dashboard.models import Release
from jobs.common.workspaces.models import WorkspaceError
from jobs.common.workspaces.store import LIVE
from jobs.common.workspaces.store import Registry as WorkspaceRegistry


class Registry(WorkspaceRegistry):
    def __enter__(self):
        super().__enter__()
        try:
            from jobs.common.dashboard.admin import TABLES

            safe = self.db.execute(
                "SELECT count(*)=%s AND coalesce(bool_and(c.relrowsecurity "
                "AND c.relforcerowsecurity "
                "AND NOT pg_has_role(session_user,c.relowner,'MEMBER') "
                "AND NOT has_table_privilege(session_user,c.oid,"
                "'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') "
                "AND NOT has_any_column_privilege(session_user,c.oid,"
                "'INSERT,UPDATE,REFERENCES')),FALSE) FROM pg_class c "
                "JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname='public' AND c.relname=ANY(%s)",
                (len(TABLES), list(TABLES)),
            ).fetchone()
            if safe != (True,):
                raise WorkspaceError("unsafe or missing native dashboard authority")
            self.db.commit()
            return self
        except Exception:
            self.state.close()
            raise

    def users(self):
        rows = self.db.execute(
            "SELECT v.account FROM dashboard_viewer v JOIN dashboard_app a ON a.id=v.app_id "
            "WHERE a.hub=%s ORDER BY v.account",
            (self.config.hub,),
        ).fetchall()
        self.db.commit()
        return [x[0] for x in rows]

    def is_viewer_account(self, account):
        # This binding outlives grants, publication and native session cleanup.
        # A retired route must still be recognized without authorizing access.
        row = self.db.execute(
            "SELECT EXISTS(SELECT 1 FROM dashboard_viewer v "
            "JOIN dashboard_app a ON a.id=v.app_id WHERE v.account=%s AND a.hub=%s)",
            (account, self.config.hub),
        ).fetchone()
        self.db.commit()
        return row == (True,)

    def account(self, username, *, live=True):
        row = self.db.execute(
            "SELECT v.app_id,v.username,a.active_release,a.version FROM dashboard_viewer v "
            "JOIN dashboard_app a ON a.id=v.app_id WHERE v.account=%s AND a.hub=%s",
            (username, self.config.hub),
        ).fetchone()
        if row is None or (live and not self.allowed(row[1], row[0])):
            raise WorkspaceError("dashboard account unavailable or revoked")
        return dict(zip(("app", "viewer", "release", "version"), row, strict=True))

    def allowed(self, username, app):
        row = self.db.execute(
            "SELECT dashboard_allowed(%s,%s,%s)", (self.config.hub, username, app)
        ).fetchone()
        return row == (True,)

    def user(self, username, *, require_live=True, commit=True):
        if require_live:
            self.account(username)
        return super().user(username, require_live=require_live, commit=commit)

    def before_claim(self, user, policy):
        # Inherited claim holds the same project lock used by activation/grants.
        record = self.account(user.username)
        release = self.release(record["release"])
        count = self.db.execute(
            "SELECT count(*) FROM workspace_session s "
            "JOIN dashboard_viewer v ON v.account=s.username "
            "WHERE v.app_id=%s AND s.status=ANY(%s)",
            (record["app"], list(LIVE)),
        ).fetchone()[0]
        if count >= release.limits.max_viewers:
            raise WorkspaceError("dashboard viewer capacity exhausted")
        if not self.cold_capacity(record["app"]):
            raise WorkspaceError("dashboard cold-start capacity is busy")

    def cold_capacity(self, app):
        row = self.db.execute(
            "SELECT active_release FROM dashboard_app WHERE id=%s AND hub=%s AND state='active'",
            (app, self.config.hub),
        ).fetchone()
        if row is None:
            raise WorkspaceError("dashboard unavailable")
        release = self.release(row[0])
        # A container being alive is insufficient: reserve its startup slot
        # until the first governed query really finishes, or its lease ends.
        cold = self.db.execute(
            "SELECT count(*) FROM workspace_session s "
            "JOIN dashboard_viewer v ON v.account=s.username "
            "JOIN dashboard_app a ON a.id=v.app_id WHERE a.hub=%s AND s.status=ANY(%s) "
            "AND NOT EXISTS(SELECT 1 FROM workspace_event e WHERE e.session_id=s.id "
            "AND e.operation LIKE 'dashboard_query_finished:%%')",
            (self.config.hub, list(LIVE)),
        ).fetchone()[0]
        return cold < release.limits.max_starting

    def release(self, identifier):
        raw = self.db.execute("SELECT dashboard_release_get(%s)", (identifier,)).fetchone()
        if raw is None:
            raise WorkspaceError("dashboard release unavailable")
        return Release.model_validate_json(bytes(raw[0]))

    def sessions(self):
        cursor = self.db.execute(
            "SELECT s.* FROM workspace_session s JOIN dashboard_viewer v ON v.account=s.username "
            "JOIN dashboard_app a ON a.id=v.app_id WHERE a.hub=%s AND s.status=ANY(%s)",
            (self.config.hub, list(LIVE)),
        )
        columns = [x.name for x in cursor.description]
        result = [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]
        self.db.commit()
        return result

    def bind_session(self, sid, account, record):
        self.db.execute(
            "SELECT dashboard_session_bind(%s,%s,%s,%s,%s,%s,%s)",
            (
                self.config.hub,
                sid,
                record["app"],
                record["viewer"],
                account,
                record["release"],
                record["version"],
            ),
        )
        self.db.commit()

    def session_binding(self, sid):
        row = self.db.execute(
            "SELECT d.app_id,d.username,d.account,d.release_id,d.version "
            "FROM dashboard_session d JOIN workspace_session s ON s.id=d.session_id "
            "WHERE d.session_id=%s AND s.hub=%s AND s.status=ANY(%s)",
            (sid, self.config.hub, list(LIVE)),
        ).fetchone()
        self.db.commit()
        if row is None:
            raise WorkspaceError("dashboard session binding unavailable")
        return dict(zip(("app", "viewer", "account", "release", "version"), row, strict=True))

    def viewer_account(self, username, app):
        if not self.allowed(username, app):
            raise WorkspaceError("dashboard viewer unavailable or revoked")
        row = self.db.execute(
            "SELECT account FROM dashboard_viewer WHERE app_id=%s AND username=%s",
            (app, username),
        ).fetchone()
        self.db.commit()
        if row is None:
            raise WorkspaceError("dashboard viewer binding unavailable")
        return row[0]

    def authorize_session(self, app, sid):
        # One fresh native snapshot checks the same binding, account, active
        # release, running state and current audience/data/review predicates.
        # The human's exact identity/policy is still checked by the caller.
        row = self.db.execute(
            "SELECT d.app_id,d.username,d.account,d.release_id,d.version "
            "FROM dashboard_session d JOIN workspace_session s ON s.id=d.session_id "
            "JOIN dashboard_viewer v ON v.account=d.account AND v.app_id=d.app_id "
            "AND v.username=d.username JOIN dashboard_app a ON a.id=v.app_id "
            "WHERE d.session_id=%s AND d.app_id=%s AND s.hub=%s AND a.hub=%s "
            "AND s.username=d.account AND s.status='running' "
            "AND d.release_id=a.active_release AND d.version=a.version "
            "AND dashboard_allowed(%s,d.username,d.app_id)",
            (sid, app, self.config.hub, self.config.hub, self.config.hub),
        ).fetchone()
        self.db.commit()
        if row is None:
            raise WorkspaceError("dashboard session is not the current running release")
        return dict(zip(("app", "viewer", "account", "release", "version"), row, strict=True))
