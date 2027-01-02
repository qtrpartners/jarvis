"""Native retained manifests; no ambient object-store enumeration or URL fetch."""

import hashlib
import json
import re
from dataclasses import dataclass

from jobs.common.projects.models import ProjectError, ProjectUnavailable, Reference, RunSnapshot
from jobs.common.research.models import RunManifest


@dataclass(frozen=True)
class Completed:
    reference: Reference
    snapshot: RunSnapshot


def snapshot(identifier, manifest):
    return RunSnapshot(
        record=identifier,
        started_at=manifest.started_at,
        completed_at=manifest.completed_at,
        commit=manifest.code.code_commit,
        code_tree_hash=manifest.code.code_tree_hash,
        runtime_hash=manifest.runtime_hash,
    )


class Runs:
    def __init__(self, publications):
        self.publications = publications
        self.store = publications.store
        self.config = publications.config

    def candidates(self, query="", identifier=None, version=None):
        self.store.controls.check_identity()
        rows = self.store.connection.execute(
            "SELECT id,sha256,left(metadata#>>'{manifest,request,run_id}',33),"
            "left(metadata#>>'{manifest,started_at}',65),"
            "left(metadata#>>'{manifest,completed_at}',65),"
            "left(metadata#>>'{manifest,code,code_commit}',65),"
            "left(metadata#>>'{manifest,code,code_tree_hash}',65),"
            "left(metadata#>>'{manifest,runtime_hash}',65) "
            "FROM publication_record WHERE kind='run' AND payload IS NOT NULL "
            "AND environment=%s AND project=%s "
            "AND (expires_at IS NULL OR expires_at>clock_timestamp()) "
            "AND (%s::text IS NULL OR logical_key=%s) AND (%s::text IS NULL OR sha256=%s) "
            "AND strpos(lower(logical_key||' '||"
            "coalesce(metadata#>>'{manifest,code,code_commit}','')),"
            "lower(%s))>0 ORDER BY created_at DESC,id LIMIT 101",
            (
                self.config.environment,
                self.config.project,
                identifier,
                identifier,
                version,
                version,
                query,
            ),
        ).fetchall()
        self.store.connection.commit()
        results = []
        for record, digest, run, start, end, commit, tree, runtime in rows:
            if not isinstance(run, str) or not re.fullmatch(r"[0-9a-f]{32}", run):
                raise ProjectError("Run identity unavailable")
            value = RunSnapshot(
                record=record,
                started_at=start,
                completed_at=end,
                commit=commit,
                code_tree_hash=tree,
                runtime_hash=runtime,
            )
            if value.completed_at < value.started_at:
                raise ProjectError("Run completion unavailable")
            results.append(
                Completed(
                    Reference(
                        kind="run",
                        id=run,
                        version=digest,
                        title="Research run " + run,
                        description="Retained completed manifest · "
                        + value.completed_at.isoformat(),
                        state="completed",
                    ),
                    value,
                )
            )
        return results

    def check(self, selected):
        row = self.store._call(
            "SELECT 1 FROM publication_record WHERE id=%s AND sha256=%s AND kind='run' "
            "AND logical_key=%s AND payload IS NOT NULL "
            "AND (expires_at IS NULL OR expires_at>clock_timestamp())",
            (selected.snapshot.record, selected.reference.version, selected.reference.id),
        )
        if row is None:
            raise ProjectUnavailable("Completed run unavailable")

    def verified(self, selected):
        row = self.store._call(
            "SELECT payload,environment,project,principal,logical_key,metadata->'manifest' "
            "FROM publication_record WHERE id=%s AND sha256=%s AND kind='run' "
            "AND payload IS NOT NULL AND (expires_at IS NULL OR expires_at>clock_timestamp())",
            (selected.snapshot.record, selected.reference.version),
        )
        if row is None:
            raise ProjectUnavailable("Completed run unavailable")
        raw = bytes(row[0])
        if len(raw) > 4_000_000 or hashlib.sha256(raw).hexdigest() != selected.reference.version:
            raise ProjectError("Completed run integrity unavailable")
        manifest = RunManifest.model_validate_json(raw)
        if (
            (
                manifest.request.environment,
                manifest.request.project,
                manifest.request.actor,
                manifest.request.run_id,
            )
            != tuple(row[1:5])
            or row[5] != json.loads(raw)
            or manifest.request.run_id != selected.reference.id
            or snapshot(selected.snapshot.record, manifest) != selected.snapshot
        ):
            raise ProjectError("Completed run scope unavailable")
        self.check(selected)
        return manifest

    def reports(self, manifest):
        records = self.publications.candidates(
            kind="run",
            identifier=manifest.request.run_id,
            manifest=manifest.model_dump(mode="json"),
        )
        references = []
        # Bound retained bundle verification as well as the metadata query.
        for record in records[:4]:
            draft, _ = self.publications.verified(record.report.id, record.report.version)
            if draft.manifest != manifest:
                raise ProjectError("Related report manifest unavailable")
            self.publications.check(record.report.id, record.report.version)
            references.append(record.report)
        return tuple(references)
