"""Deterministic aggregate-result reuse through the approved PostgreSQL authority."""

from __future__ import annotations

import hashlib
import json
from typing import Literal

from jobs.common.data_access.contracts import canonical_json
from jobs.common.research.models import ResearchRequest
from jobs.common.research.publication_models import metrics
from jobs.common.research.publication_store import PublicationStore

CacheMode = Literal["off", "use", "refresh", "bypass"]


def identity(
    request: ResearchRequest, runtime_hash: str, source_profiles: dict[str, str] | None = None
) -> tuple[str, dict]:
    value = request.model_dump(
        mode="json", exclude={"run_id", "expected_runtime_hash", "cache_mode"}
    )
    value["cache_protocol"] = "rex005_metrics_v1"
    value["runtime_hash"] = runtime_hash
    value["source_profile_hashes"] = source_profiles or {}
    raw = canonical_json(value)
    return hashlib.sha256(raw).hexdigest(), value


def profiles(store: PublicationStore, request: ResearchRequest) -> dict[str, str]:
    aliases = {store.policy.data.datasets[p.dataset].source for p in request.inputs}
    return {
        name: hashlib.sha256(store.policy.data.sources[name].model_dump_json().encode()).hexdigest()
        for name in sorted(aliases)
    }


def lookup(store: PublicationStore, request: ResearchRequest, runtime_hash: str) -> dict | None:
    key, expected = identity(request, runtime_hash, profiles(store, request))
    record = store.cache(key)
    if record is None:
        return None
    payload = record["value"]
    if (
        payload.get("key") != key
        or payload.get("identity") != expected
        or payload.get("identity_canonical") != canonical_json(expected).decode()
        or json.loads(payload["identity_canonical"]) != expected
    ):
        raise ValueError("cache identity or content-address mismatch")
    payload["metrics"] = metrics(payload["metrics"])
    return record


def save(
    store: PublicationStore,
    request: ResearchRequest,
    runtime_hash: str,
    result: dict,
    temporal: dict | None,
    policy: str,
) -> str:
    key, selected = identity(request, runtime_hash, profiles(store, request))
    payload = {
        "schema_version": 1,
        "key": key,
        "identity": selected,
        "identity_canonical": canonical_json(selected).decode(),
        "metrics": metrics(result),
        "temporal": temporal,
    }
    return store.put("cache", policy, payload, producer=request.run_id)
