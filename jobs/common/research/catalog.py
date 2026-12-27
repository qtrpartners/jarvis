"""Resolve catalog snapshots and saved run references through approved databases."""

from __future__ import annotations

import hashlib
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from posixpath import normpath
from urllib.parse import unquote, urlsplit

from jobs.common.analysis import AnalysisPolicy, catalog, client
from jobs.common.config import get_settings
from jobs.common.data_access.models import DataAccessError
from jobs.common.research.models import RunManifest


def window(
    dataset: str, start: date, end: date, *, now: datetime | None = None, env: dict | None = None
) -> dict:
    entries = catalog() if env is None else catalog(env)
    if dataset not in entries:
        raise DataAccessError("dataset is outside the approved catalog grants")
    entry = entries[dataset]
    approved = client() if env is None else client(env)
    publications = approved.publications(dataset, start, end)
    entry["snapshots"] = publications
    entry["window"] = {"start": start.isoformat(), "end_exclusive": end.isoformat()}
    if publications:
        published = max(
            x["published_at"]
            if isinstance(x["published_at"], datetime)
            else datetime.fromisoformat(x["published_at"])
            for x in publications
        )
        age = ((now or datetime.now(UTC)) - published).total_seconds()
        limit = entry["freshness"]["sla_seconds"]
        entry["freshness"].update(
            {
                "latest_in_requested_window": published.isoformat(),
                "age_seconds": age,
                "state": "unknown"
                if limit is None or age < 0
                else ("fresh" if 0 <= age <= limit else "stale"),
            }
        )
    return entry


def resolve(manifest_uri: str) -> dict:
    from jobs.common import storage

    root = urlsplit(get_settings().root_uri)
    location = urlsplit(manifest_uri)
    if (
        (root.scheme, root.netloc) != (location.scheme, location.netloc)
        or location.query
        or location.fragment
        or not normpath(unquote(location.path)).startswith(normpath(root.path).rstrip("/") + "/")
        or not location.path.endswith("/run-manifest.json")
    ):
        raise DataAccessError("run manifest is outside the approved result storage boundary")
    if not location.scheme and not Path(location.path).resolve().is_relative_to(
        Path(root.path).resolve()
    ):
        raise DataAccessError("local run manifest escapes the approved storage boundary")
    manifest = RunManifest.model_validate(storage.read_bounded_json(manifest_uri))
    prefix = manifest_uri.removesuffix("/run-manifest.json")
    if not prefix.endswith("/artifacts/research/" + manifest.request.run_id):
        raise DataAccessError("manifest reference differs from its immutable research run")
    marker = storage.read_bounded_json(prefix + "/_SUCCESS")
    if (marker.get("job"), marker.get("run_id")) != ("research", manifest.request.run_id):
        raise DataAccessError("manifest has no matching successful research publication")
    recorded = [x for x in marker.get("artifacts", []) if x["path"] == "run-manifest.json"]
    actual = [x for x in storage.artifact_manifest(prefix) if x["path"] == "run-manifest.json"]
    if len(recorded) != 1 or actual != recorded:
        raise DataAccessError("published run manifest changed")
    policy = AnalysisPolicy.from_env()
    if (manifest.request.environment, manifest.request.project, manifest.request.actor) != (
        policy.environment,
        policy.project,
        policy.principal,
    ):
        raise DataAccessError("run manifest belongs to another environment, project or actor")
    approved = client()
    resolved = []
    for pin in manifest.inputs:
        mapping = approved.describe(pin.dataset)
        if hashlib.sha256(mapping.model_dump_json().encode()).hexdigest() != pin.mapping_hash:
            raise DataAccessError("approved dataset mapping changed")
        candidates = approved.publications(
            pin.dataset, pin.partition, pin.partition + timedelta(days=1)
        )
        rows = [row for row in candidates if row["snapshot_id"] == pin.snapshot_id]
        if len(rows) != 1 or any(
            rows[0][key] != getattr(pin, key)
            for key in ("checksum", "contract_hash", "source_revision")
        ):
            raise DataAccessError(
                "retained input snapshot does not resolve to its approved database"
            )
        resolved.append(
            {
                "dataset": pin.dataset,
                "source": mapping.source,
                "snapshot_id": pin.snapshot_id,
                "checksum": pin.checksum,
                "contract_hash": pin.contract_hash,
                "documentation": pin.documentation.model_dump(mode="json"),
            }
        )
    return {
        "run_id": manifest.request.run_id,
        "manifest_uri": manifest_uri,
        "environment": policy.environment,
        "project": policy.project,
        "inputs": resolved,
        "outputs": [x.model_dump(mode="json") for x in manifest.outputs],
    }
