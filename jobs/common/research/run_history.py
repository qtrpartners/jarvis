"""Explicit verified completion registration under individual native authority."""

from __future__ import annotations

import hashlib

from jobs.common.analysis import AnalysisPolicy
from jobs.common.data_access.contracts import canonical_json
from jobs.common.research.models import ResearchError, RunManifest
from jobs.common.research.publication_store import PublicationStore


def retain(manifest: RunManifest, policy: str, env: dict[str, str]) -> dict:
    # Revalidate even Python callers holding a model_copy with unchecked updates.
    manifest = RunManifest.model_validate_json(manifest.model_dump_json())
    analysis = AnalysisPolicy.from_env(env)
    if (
        manifest.request.actor != analysis.principal
        or manifest.request.project != analysis.project
        or manifest.request.environment != analysis.environment
    ):
        raise ResearchError("completed run identity differs from individual authority")
    raw = canonical_json(manifest.model_dump(mode="json"))
    if len(raw) > 4_000_000:
        raise ResearchError("completed run manifest exceeds its byte ceiling")
    with PublicationStore(analysis, env) as native:
        native.require_inputs(manifest.inputs, "report")
        identifier = native._call("SELECT public.publication_run_put(%s,%s)", (policy, raw))[0]
    return {
        "record_id": identifier,
        "run_id": manifest.request.run_id,
        "version": hashlib.sha256(raw).hexdigest(),
    }


def record(uri: str, policy: str, env: dict[str, str]) -> dict:
    from ctl.research.service import from_manifest

    # Existing protocol verifies _SUCCESS, immutable run prefix, submitted
    # request, artifact inventory and every bounded output's size/digest.
    _, manifest = from_manifest(uri)
    return retain(manifest, policy, env)
