"""Reviewed immutable report publication and workspace-loss reproduction."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import tempfile
from contextlib import suppress
from pathlib import Path, PurePosixPath, PureWindowsPath

from jobs.common.analysis import AnalysisPolicy
from jobs.common.data_access.contracts import canonical_json
from jobs.common.private_files import assert_private, secure_file
from jobs.common.research.models import ResearchError
from jobs.common.research.project import check_notebooks, verify_source
from jobs.common.research.publication_models import ReportDraft, ReportSpec, ReviewProvenance
from jobs.common.research.publication_store import PublicationStore
from jobs.common.research.report_renderer import render, renderer_identity, verify_bundle
from jobs.common.research.runner import evaluate, runtime_identity


def _source(draft: ReportDraft) -> dict[str, bytes]:
    result, total = {}, 0
    for name, encoded in draft.source.items():
        path = PurePosixPath(name)
        if (
            path.is_absolute()
            or ".." in path.parts
            or not path.parts
            or "\\" in name
            or ":" in name
            or PureWindowsPath(name).is_reserved()
            or ".git" in path.parts
        ):
            raise ResearchError("unsafe retained source path")
        raw = base64.b64decode(encoded, validate=True)
        total += len(raw)
        if (
            total > 5_000_000
            or hashlib.sha256(raw).hexdigest() != draft.manifest.code.source_files[name]
        ):
            raise ResearchError("retained source identity or size mismatch")
        result[name] = raw
    return result


def restore_source(draft: ReportDraft, destination: Path) -> None:
    sources = _source(draft)
    if destination.exists() and any(destination.iterdir()):
        raise ResearchError("source restore requires an empty destination")
    if any(p.is_symlink() for p in (destination, *destination.parents)):
        raise ResearchError("source restore cannot follow a symlink")
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    secure_file(destination)
    for name, raw in sources.items():
        path = destination / name
        if not path.resolve().is_relative_to(destination.resolve()):
            raise ResearchError("retained source escapes its recovery destination")
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        for parent in path.parents:
            if not parent.is_relative_to(destination):
                break
            secure_file(parent)
        with path.open("xb") as stream:
            secure_file(path)
            stream.write(raw)
    verify_source(destination, draft.manifest.code)


def _revalidate(draft: ReportDraft, env: dict[str, str]) -> None:
    with tempfile.TemporaryDirectory(prefix="jarvis-report-source-") as directory:
        source = Path(directory).resolve() / "source"
        restore_source(draft, source)
        evaluate(draft.manifest.request, source, draft.manifest.code, validate_only=True, env=env)


def prepare_report(
    manifest_uri: str,
    project: Path,
    spec: ReportSpec,
    policy_id: str,
    env: dict[str, str] | None = None,
) -> str:
    from ctl.research.service import from_manifest

    values = dict(os.environ if env is None else env)
    policy = AnalysisPolicy.from_env(values)
    _, manifest = from_manifest(manifest_uri)
    verify_source(project, manifest.code)
    check_notebooks(project)
    source = {}
    total = 0
    for name in manifest.code.source_files:
        raw = (project / name).read_bytes()
        total += len(raw)
        if total > 5_000_000:
            raise ResearchError("report source closure exceeds its byte ceiling")
        source[name] = base64.b64encode(raw).decode()
    with PublicationStore(policy, values) as authority:
        draft = ReportDraft(
            manifest=manifest,
            spec=spec,
            source=source,
            renderer=renderer_identity(),
            author=authority.identity.principal,
            author_login=authority.identity.login,
        )
        _source(draft)
        _revalidate(draft, values)
        authority.require_inputs(manifest.inputs, "report")
        refs: tuple[str, ...] = ()
        if manifest.result_cache and manifest.result_cache.record_id:
            refs = (manifest.result_cache.record_id,)
        return authority.put(
            "draft",
            policy_id,
            draft.model_dump(mode="json"),
            producer=manifest.request.run_id,
            refs=refs,
        )


def review_report(
    draft_id: str, policy_id: str, *, ttl_seconds: int = 3600, env: dict[str, str] | None = None
) -> dict:
    values = dict(os.environ if env is None else env)
    with PublicationStore(AnalysisPolicy.from_env(values), values) as authority:
        record = authority.get(draft_id)
        if record["kind"] != "draft" or record["payload"] is None:
            raise ResearchError("review requires a retained report draft")
        draft = ReportDraft.model_validate(record["value"])
        _source(draft)
        review = authority.reserve_review(draft_id, policy_id, ttl_seconds)
        provenance = ReviewProvenance(
            review_id=review["id"],
            draft_sha256=record["sha256"],
            reviewer=review["reviewer_principal"],
            reviewer_login=review["reviewer_login"],
            reviewed_at=review["reserved_at"],
        )
        bundle = render(draft, provenance)
        digest = authority.seal_review(review["id"], bundle)
        return {
            "review_id": review["id"],
            "draft_id": draft_id,
            "bundle_sha256": digest,
            "expires_at": review["expires_at"].isoformat(),
        }


def publish_report(review_id: str, env: dict[str, str] | None = None) -> str:
    values = dict(os.environ if env is None else env)
    with PublicationStore(AnalysisPolicy.from_env(values), values) as authority:
        row = authority._call(
            "SELECT draft_id FROM public.publication_review WHERE id=%s", (review_id,)
        )
        if row is None:
            raise ResearchError("report review is unavailable")
        record = authority.get(row[0])
        draft = ReportDraft.model_validate(record["value"])
        _revalidate(draft, values)
        authority.require_inputs(draft.manifest.inputs, "report")
        return authority.publish(review_id)


def get_report(
    record_id: str, env: dict[str, str] | None = None
) -> tuple[dict, ReportDraft, ReviewProvenance, dict[str, bytes]]:
    values = dict(os.environ if env is None else env)
    with PublicationStore(AnalysisPolicy.from_env(values), values) as authority:
        record = authority.get(record_id)
        if record["kind"] != "report" or record["payload"] is None:
            raise ResearchError("report payload is unavailable or has expired")
        draft, review, files = verify_bundle(record["value"])
        _source(draft)
        return record, draft, review, files


def download_report(record_id: str, destination: Path, env: dict[str, str] | None = None) -> dict:
    values = dict(os.environ if env is None else env)
    record, draft, review, files = get_report(record_id, values)
    with PublicationStore(AnalysisPolicy.from_env(values), values) as authority:
        row = authority._call(
            "SELECT download_roots FROM public.publication_policy WHERE id=%s",
            (record["policy_id"],),
        )
        roots = json.loads(row[0]) if row else []
        target = Path(os.path.abspath(destination))
        if not any(
            Path(root).is_absolute()
            and target.is_relative_to(Path(os.path.abspath(root)))
            and target != Path(os.path.abspath(root))
            for root in roots
        ):
            raise ResearchError("report download destination is not owner-approved")
        if any(p.is_symlink() for p in (target, *target.parents)):
            raise ResearchError("report download cannot follow a symlink")
        assert_private(target.parent)
        target.mkdir(mode=0o700, parents=False, exist_ok=False)
        secure_file(target)
        assert_private(target)
        files.update(
            {
                "run-manifest.json": canonical_json(draft.manifest.model_dump(mode="json")),
                "report-provenance.json": canonical_json(review.model_dump(mode="json")),
                "source.json": canonical_json(draft.source),
            }
        )
        created = {}
        directory_identity = target.stat()
        try:
            for name, raw in files.items():
                path = target / name
                with path.open("xb") as stream:
                    created[path] = os.fstat(stream.fileno())
                    secure_file(path)
                    stream.write(raw)
            # Recheck native authorization before a download can report success.
            authority.get(record_id)
        except Exception:
            for path, identity in created.items():
                try:
                    current = path.lstat()
                    if (current.st_dev, current.st_ino) == (identity.st_dev, identity.st_ino):
                        path.unlink()
                except FileNotFoundError:
                    pass
            current = target.lstat()
            if (current.st_dev, current.st_ino) == (
                directory_identity.st_dev,
                directory_identity.st_ino,
            ):
                with suppress(OSError):
                    target.rmdir()
            raise
    return {
        "record_id": record_id,
        "bundle_sha256": record["sha256"],
        "files": {
            name: {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
            for name, raw in files.items()
        },
    }


def reproduce_report(
    record_id: str,
    destination: Path,
    *,
    recompute: bool = True,
    recomputed_manifest: str | None = None,
    env: dict[str, str] | None = None,
) -> dict:
    record, draft, review, files = get_report(record_id, env)
    restore_source(draft, destination)
    regenerated = render(draft, review)
    _, _, new_files = verify_bundle(regenerated)
    if new_files != files:
        raise ResearchError("regenerated report differs from its immutable publication")
    if recompute:
        if recomputed_manifest is not None:
            from ctl.research.service import from_manifest

            _, recomputed = from_manifest(recomputed_manifest)
            excluded = {"run_id", "expected_runtime_hash", "cache_mode"}
            bypassed = recomputed.request.cache_mode == "bypass" or (
                draft.manifest.result_cache is None
                and recomputed.result_cache is None
                and recomputed.request.cache_mode == "off"
            )
            if (
                recomputed.runtime_hash != draft.manifest.runtime_hash
                or recomputed.inputs != draft.manifest.inputs
                or not bypassed
                or recomputed.request.model_dump(exclude=excluded)
                != draft.manifest.request.model_dump(exclude=excluded)
                or recomputed.code != draft.manifest.code
            ):
                raise ResearchError(
                    "recomputed run does not match the original pinned research identity"
                )
            result = recomputed.metrics
        else:
            if runtime_identity()[1] != draft.manifest.runtime_hash:
                raise ResearchError(
                    "recompute in the original pinned runtime and supply its verified manifest"
                )
            result = evaluate(
                draft.manifest.request,
                destination,
                draft.manifest.code,
                cache_mode="bypass",
                env=env,
            )
        if result != draft.manifest.metrics:
            raise ResearchError("recomputed result differs from published metrics")
    return {
        "record_id": record_id,
        "bundle_sha256": record["sha256"],
        "html_pdf_byte_identical": True,
        "metrics_recomputed": recompute,
        "run_id": draft.manifest.request.run_id,
    }
