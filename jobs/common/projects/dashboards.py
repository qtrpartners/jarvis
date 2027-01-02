"""Bounded active dashboard projection through native audience/disclosure authority."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import cast

from jobs.common.dashboard.models import Release
from jobs.common.dashboard.pins import ReleasePin
from jobs.common.dashboard.store import Registry
from jobs.common.data_access.contracts import canonical_json
from jobs.common.projects.models import (
    DashboardSnapshot,
    ProjectError,
    ProjectUnavailable,
    Reference,
    WorkspaceState,
)
from jobs.common.workspaces.store import LIVE


@dataclass(frozen=True)
class Dashboard:
    reference: Reference
    snapshot: DashboardSnapshot


def viewer_path(snapshot):
    pin = ReleasePin(
        release=snapshot.release,
        generation=snapshot.generation,
        sha256=snapshot.release_sha256,
    )
    return "/hub/dashboards/" + snapshot.app + "?" + pin.query()


class Dashboards:
    def __init__(self, config, env, actor):
        self.config, self.env, self.actor = config, env, actor

    def __enter__(self):
        self.registry = Registry(self.config, self.env)
        self.registry.__enter__()
        try:
            self.registry.db.execute(
                "SET statement_timeout='5s'; SET lock_timeout='1s'", prepare=False
            )
            self.registry.db.commit()
            return self
        except Exception:
            self.registry.__exit__(None, None, None)
            raise

    def __exit__(self, *args):
        self.registry.__exit__(*args)

    def candidates(self, query="", identifier=None):
        rows = self.registry.db.execute(
            "SELECT a.id,a.active_release,a.version,r.sha256,"
            "left(r.authorization_envelope->>'data_disclosure',2001),"
            "r.authorization_envelope->>'state_notice',s.status,s.deadline,clock_timestamp() "
            "FROM dashboard_app a JOIN dashboard_release r ON r.id=a.active_release "
            "JOIN dashboard_viewer v ON v.app_id=a.id AND v.username=%s "
            "LEFT JOIN LATERAL (SELECT ws.status,ws.deadline FROM dashboard_session ds "
            "JOIN workspace_session ws ON ws.id=ds.session_id "
            "WHERE ds.app_id=a.id AND ds.username=%s AND ds.account=v.account "
            "AND ds.release_id=a.active_release AND ds.version=a.version "
            "AND ws.username=v.account AND ws.hub=a.hub AND ws.status=ANY(%s) "
            "ORDER BY ws.created_at DESC,ws.id DESC LIMIT 1) s ON TRUE "
            "WHERE a.hub=%s AND dashboard_allowed(%s,%s,a.id) "
            "AND (%s::text IS NULL OR a.active_release=%s) "
            "AND strpos(lower(a.id||' '||(r.authorization_envelope->>'data_disclosure')),"
            "lower(%s))>0 "
            "ORDER BY a.id LIMIT 101",
            (
                self.actor,
                self.actor,
                list(LIVE),
                self.config.hub,
                self.config.hub,
                self.actor,
                identifier,
                identifier,
                query,
            ),
        ).fetchall()
        self.registry.db.commit()
        result = []
        for app, release, generation, digest, disclosure, notice, status, deadline, now in rows:
            state: WorkspaceState = "stopped"
            if status in LIVE:
                state = cast(WorkspaceState, status) if deadline > now else "unavailable"
            snapshot = DashboardSnapshot(
                app=app,
                release=release,
                generation=generation,
                release_sha256=digest,
                data_disclosure=disclosure,
                state_notice=notice,
                viewer_state=state,
            )
            version = hashlib.sha256(
                canonical_json(
                    {
                        "protocol": "team001_dashboard_v1",
                        "app": app,
                        "release": release,
                        "generation": generation,
                        "sha256": digest,
                    }
                )
            ).hexdigest()
            result.append(
                Dashboard(
                    Reference(
                        kind="dashboard",
                        id=release,
                        version=version,
                        title="Dashboard " + app,
                        description=disclosure,
                        state="active",
                    ),
                    snapshot,
                )
            )
        return result

    def check(self, snapshot):
        row = self.registry.db.execute(
            "SELECT 1 FROM dashboard_app a JOIN dashboard_release r ON r.id=a.active_release "
            "WHERE a.hub=%s AND a.id=%s AND a.active_release=%s AND a.version=%s "
            "AND r.sha256=%s AND dashboard_allowed(%s,%s,a.id)",
            (
                self.config.hub,
                snapshot.app,
                snapshot.release,
                snapshot.generation,
                snapshot.release_sha256,
                self.config.hub,
                self.actor,
            ),
        ).fetchone()
        self.registry.db.commit()
        if row is None:
            raise ProjectUnavailable("Dashboard exact release unavailable")

    def verify(self, snapshot):
        self.check(snapshot)
        raw = bytes(
            self.registry.db.execute(
                "SELECT dashboard_release_get(%s)",
                (snapshot.release,),
            ).fetchone()[0]
        )
        self.registry.db.commit()
        if hashlib.sha256(raw).hexdigest() != snapshot.release_sha256:
            raise ProjectError("Dashboard release unavailable")
        release = Release.model_validate_json(raw)
        if (
            release.app != snapshot.app
            or release.data_disclosure != snapshot.data_disclosure
            or release.state_notice != snapshot.state_notice
            or release.manifest.request.project != self.config.project
            or release.manifest.request.environment != self.config.environment
        ):
            raise ProjectError("Dashboard scope unavailable")
        self.check(snapshot)
