"""Bounded publication reads through the individual's existing native SQL role."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime

from psycopg.types.json import Jsonb

from jobs.common.cloud import fetch_secret
from jobs.common.projects.models import (
    ProjectError,
    ProjectUnavailable,
    Reference,
    ReportFormat,
    RepositorySnapshot,
)
from jobs.common.research.publication_store import PublicationStore
from jobs.common.research.report_renderer import verify_bundle
from jobs.common.research.source_archive import decode


@dataclass(frozen=True)
class Artifact:
    body: bytes
    media_type: str
    filename: str
    version: str
    sha256: str


@dataclass(frozen=True)
class Published:
    report: Reference
    run: Reference


@dataclass(frozen=True)
class Source:
    reference: Reference
    snapshot: RepositorySnapshot


class Publications:
    def __init__(self, config, user, env):
        self.config, self.user, self.env = config, user, env

    def __enter__(self):
        source = self.user.analysis.governance.authority
        key = source.credential_env
        reference = self.user.secret_refs[key]
        # Deliberately resolve just the registered individual authority. Ambient
        # database credentials, source/audit secrets and controller roles are not
        # projected into this native publication connection.
        secret = (
            json.loads(self.env.get("RP_WORKSPACE_TEST_SECRETS", "{}"))[reference]
            if self.config.secret_provider == "test"
            else fetch_secret(self.config.secret_provider, reference, self.env)
        )
        self.store = PublicationStore(
            self.user.analysis, {"RP_ENV": self.config.environment, key: secret}
        )
        self.store.__enter__()
        try:
            self.store.connection.execute(
                "SET statement_timeout='5s'; SET lock_timeout='1s'", prepare=False
            )
            self.store.connection.commit()
            return self
        except Exception:
            self.store.__exit__(None, None, None)
            raise

    def __exit__(self, *args):
        self.store.__exit__(*args)

    def candidates(self, query="", *, kind=None, identifier=None, version=None, manifest=None):
        self.store.controls.check_identity()
        rows = self.store.connection.execute(
            "SELECT id,sha256,left(metadata#>>'{spec,title}',201),"
            "left(metadata#>>'{manifest,request,run_id}',33),"
            "left(metadata#>>'{manifest,started_at}',65),"
            "left(metadata#>>'{manifest,completed_at}',65) "
            "FROM publication_record WHERE kind='report' AND payload IS NOT NULL "
            "AND environment=%s AND project=%s "
            "AND (expires_at IS NULL OR expires_at>clock_timestamp()) "
            "AND strpos(lower(coalesce(metadata#>>'{spec,title}','')||' '||"
            "coalesce(metadata#>>'{manifest,request,run_id}','')),lower(%s))>0 "
            "AND (%s::text IS NULL OR sha256=%s) "
            "AND (%s::text IS NULL OR CASE WHEN %s='report' THEN id=%s "
            "ELSE metadata#>>'{manifest,request,run_id}'=%s END) "
            "AND (%s::jsonb IS NULL OR metadata->'manifest'=%s) "
            "ORDER BY created_at DESC,id LIMIT 101",
            (
                self.config.environment,
                self.config.project,
                query,
                version,
                version,
                kind,
                kind,
                identifier,
                identifier,
                Jsonb(manifest) if manifest is not None else None,
                Jsonb(manifest) if manifest is not None else None,
            ),
        ).fetchall()
        self.store.connection.commit()
        result = []
        for record_id, digest, title, run_id, started, completed in rows:
            # Native published metadata is still validated before claiming that
            # it represents a completed run. Full bundles are verified on open.
            if (
                not isinstance(title, str)
                or len(title) > 200
                or not isinstance(run_id, str)
                or not re.fullmatch(r"[0-9a-f]{32}", run_id)
            ):
                raise ProjectError("report metadata unavailable")
            begin, end = datetime.fromisoformat(started), datetime.fromisoformat(completed)
            if begin.tzinfo is None or end.tzinfo is None or end < begin:
                raise ProjectError("report run metadata unavailable")
            result.append(
                Published(
                    report=Reference(
                        kind="report",
                        id=record_id,
                        version=digest,
                        title=title[:160],
                        description="Reviewed report for completed run " + run_id,
                        state="published",
                    ),
                    run=Reference(
                        kind="run",
                        id=run_id,
                        version=digest,
                        title="Research run " + run_id,
                        description="Completed " + end.isoformat() + " · " + title,
                        state="completed",
                    ),
                )
            )
        return result

    def check(self, identifier, version):
        row = self.store._call(
            "SELECT 1 FROM publication_record WHERE id=%s AND sha256=%s AND kind='report' "
            "AND payload IS NOT NULL AND (expires_at IS NULL OR expires_at>clock_timestamp())",
            (identifier, version),
        )
        if row is None:
            raise ProjectUnavailable("project reference unavailable")

    def sources(self, query="", identifier=None, version=None, repository=None):
        self.store.controls.check_identity()
        rows = self.store.connection.execute(
            "SELECT id,sha256,left(metadata#>>'{manifest,code,code_commit}',65),"
            "left(metadata#>>'{manifest,code,code_tree_hash}',65),"
            "left(metadata#>>'{manifest,request,run_id}',33) "
            "FROM publication_record WHERE kind='report' AND payload IS NOT NULL "
            "AND environment=%s AND project=%s "
            "AND (expires_at IS NULL OR expires_at>clock_timestamp()) "
            "AND (%s::text IS NULL OR id=%s) AND (%s::text IS NULL OR sha256=%s) "
            "AND strpos(lower(coalesce(metadata#>>'{manifest,code,code_commit}','')||' '||"
            "coalesce(metadata#>>'{spec,title}','')||' '||%s),lower(%s))>0 "
            "ORDER BY created_at DESC,id LIMIT 101",
            (
                self.config.environment,
                self.config.project,
                identifier,
                identifier,
                version,
                version,
                repository or "",
                query,
            ),
        ).fetchall()
        self.store.connection.commit()
        results = []
        for report, digest, commit, tree, run in rows:
            snapshot = RepositorySnapshot(
                commit=commit, code_tree_hash=tree, report=report, run=run, repository=repository
            )
            results.append(
                Source(
                    Reference(
                        kind="repository",
                        id=report,
                        version=digest,
                        title="Retained source commit " + snapshot.commit[:12],
                        description=(repository + " · " if repository else "") + snapshot.commit,
                        state="retained",
                    ),
                    snapshot,
                )
            )
        return results

    def verified_source(self, selected):
        draft, _ = self.verified(selected.reference.id, selected.reference.version)
        if (
            draft.manifest.code.code_commit != selected.snapshot.commit
            or draft.manifest.code.code_tree_hash != selected.snapshot.code_tree_hash
            or draft.manifest.request.run_id != selected.snapshot.run
        ):
            raise ProjectError("Retained source metadata unavailable")
        self.check(selected.reference.id, selected.reference.version)

    def verified(self, identifier, version):
        row = self.store._call(
            "SELECT payload,environment,project,login,principal,"
            "metadata#>>'{manifest,request,run_id}',metadata#>>'{spec,title}' "
            "FROM publication_record WHERE id=%s AND sha256=%s AND kind='report' "
            "AND payload IS NOT NULL AND (expires_at IS NULL OR expires_at>clock_timestamp())",
            (identifier, version),
        )
        if row is None:
            raise ProjectUnavailable("project reference unavailable")
        raw = bytes(row[0])
        if hashlib.sha256(raw).hexdigest() != version:
            raise ProjectError("report integrity unavailable")
        draft, _, files = verify_bundle(json.loads(raw))
        decode(draft.source, draft.manifest.code)
        request = draft.manifest.request
        if (
            request.environment,
            request.project,
            draft.author_login,
            draft.author,
            request.run_id,
            draft.spec.title,
        ) != tuple(row[1:]):
            raise ProjectError("report scope unavailable")
        self.check(identifier, version)
        return draft, files

    def artifact(self, identifier, version, format: ReportFormat):
        _, files = self.verified(identifier, version)
        body = files["report." + format]
        return Artifact(
            body=body,
            media_type="text/html; charset=UTF-8" if format == "html" else "application/pdf",
            filename="report-" + identifier + "." + format,
            version=version,
            sha256=hashlib.sha256(body).hexdigest(),
        )
