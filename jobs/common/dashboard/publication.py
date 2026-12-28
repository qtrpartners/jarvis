"""Typed live-app source closure and independent native SQL review."""

from __future__ import annotations

import base64
import os
from pathlib import Path

from jobs.common.analysis import AnalysisPolicy
from jobs.common.dashboard.models import Release
from jobs.common.data_access.contracts import canonical_json
from jobs.common.research.models import ResearchError
from jobs.common.research.project import check_notebooks, verify_source
from jobs.common.research.publication_store import PublicationStore


class DashboardStore(PublicationStore):
    def __enter__(self):
        super().__enter__()
        try:
            from jobs.common.dashboard.admin import TABLES

            safe = self.connection.execute(
                "SELECT count(*)=%s AND coalesce(bool_and(c.relrowsecurity "
                "AND c.relforcerowsecurity "
                "AND NOT pg_has_role(session_user,c.relowner,'MEMBER') "
                "AND NOT has_table_privilege(session_user,c.oid,"
                "'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') "
                "AND NOT has_any_column_privilege(session_user,c.oid,"
                "'INSERT,UPDATE,REFERENCES')),FALSE) "
                "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname='public' AND c.relname=ANY(%s)",
                (len(TABLES), list(TABLES)),
            ).fetchone()
            if safe != (True,):
                raise ResearchError("unsafe or missing dashboard authority")
            self.connection.commit()
            return self
        except Exception:
            self.controls.close()
            raise

    def get_release(self, identifier) -> Release:
        raw = self._call("SELECT dashboard_release_get(%s)", (identifier,))[0]
        return Release.model_validate_json(bytes(raw))

    def prepare(self, release: Release, retention: str):
        return str(
            self._call(
                "SELECT dashboard_prepare(%s,%s,%s)",
                (release.app, canonical_json(release.model_dump(mode="json")), retention),
            )[0]
        )

    def review(self, identifier, ttl=3600):
        # Decode and validate the exact retained bytes before asking the actual
        # independent native database login to record its immutable approval.
        self.get_release(identifier)
        return str(self._call("SELECT dashboard_review_release(%s,%s)", (identifier, ttl))[0])

    def revoke_review(self, identifier):
        self._call("SELECT dashboard_review_revoke(%s)", (identifier,))

    def grant(self, hub, app, kind, target, *, enabled=True):
        who = self._call("SELECT dashboard_person()")[0]
        self._call(
            "SELECT dashboard_grant_set(%s,%s,%s,%s,%s,%s)", (hub, who, app, kind, target, enabled)
        )


def prepare_release(
    manifest_uri: str, project: Path, configuration: dict, retention: str, env=None
):
    from ctl.research.service import from_manifest

    values = dict(os.environ if env is None else env)
    policy = AnalysisPolicy.from_env(values)
    _, manifest = from_manifest(manifest_uri)
    verify_source(project, manifest.code)
    check_notebooks(project)
    source = {
        name: base64.b64encode((project / name).read_bytes()).decode()
        for name in manifest.code.source_files
    }
    release = Release.model_validate(configuration | {"manifest": manifest, "source": source})
    # No application execution before independent approval. These operations
    # verify provenance, bounds and current author input rights only.
    if release.manifest.request.actor != policy.principal:
        raise ResearchError("dashboard source author differs from native caller")
    with DashboardStore(policy, values) as store:
        store.require_inputs(manifest.inputs, "report")
        return store.prepare(release, retention)
