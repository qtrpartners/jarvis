"""One maintained function and explicit point-in-time inputs for preview and batch."""

from __future__ import annotations

import importlib
import importlib.metadata
import math
import platform
import random
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa

from jobs.common.analysis import AnalysisPolicy, client
from jobs.common.data_access.contracts import canonical_json, validation_session
from jobs.common.research.models import BuildContract, InputPin, ResearchError, ResearchRequest
from jobs.common.research.project import sha, verify_source


class ResearchContext:
    def __init__(self, tables: dict[str, pa.Table], parameters: dict[str, Any], seed: int):
        self._tables, self.parameters, self.seed = tables, parameters, seed

    def table(self, role: str) -> pa.Table:
        return self._tables[role]


def pin(
    policy: AnalysisPolicy, dataset: str, role: str, partition, known_at, universe_role=None
) -> InputPin:
    approved = client()
    mapping = approved.describe(dataset)
    if not mapping.contract:
        raise ResearchError("research publication requires a registered contract")
    from jobs.common.research.models import CatalogEntry

    documentation = CatalogEntry.model_validate(policy.catalog.get(dataset, {}))
    if documentation.quality != "validated":
        raise ResearchError("research cannot publish from unqualified dataset metadata")
    if documentation.owner != mapping.contract.owner or documentation.calendar != mapping.calendar:
        raise ResearchError("catalog owner/calendar differs from the approved mapping")
    _, evidence = approved.read_partition(dataset, partition, as_of=known_at)
    publication = evidence["contract_validation"]["publication"]
    return InputPin(
        role=role,
        universe_role=universe_role,
        dataset=dataset,
        partition=partition,
        known_at=known_at,
        documentation=documentation,
        mapping_hash=evidence["mapping_hash"],
        **{
            key: publication[key]
            for key in (
                "snapshot_id",
                "checksum",
                "contract_hash",
                "source_revision",
                "published_at",
            )
        },
    )


def evaluate(request: ResearchRequest, project: Path, build: BuildContract) -> dict[str, float]:
    import jsonschema

    verify_source(project, build)
    if any(
        getattr(request, field) != getattr(build, field)
        for field in (
            "project",
            "entrypoint",
            "code_commit",
            "code_tree_hash",
            "dependency_lock_hash",
        )
    ):
        raise ResearchError("request differs from the built project identity")
    from jobs.common.research.project import configuration

    config = configuration(project)
    jsonschema.Draft202012Validator(config["parameters"]["schema"]).validate(request.parameters)
    policy = AnalysisPolicy.from_env()
    if (request.environment, request.project, request.actor) != (
        policy.environment,
        policy.project,
        policy.principal,
    ):
        raise ResearchError(
            "research actor/project/environment differs from approved analysis policy"
        )
    approved = client()
    tables = {}
    with validation_session() as reads:
        for selected in request.inputs:
            from jobs.common.research.models import CatalogEntry

            documentation = CatalogEntry.model_validate(policy.catalog.get(selected.dataset, {}))
            if documentation != selected.documentation:
                raise ResearchError("approved dataset documentation changed")
            table, evidence = approved.read_partition(
                selected.dataset,
                selected.partition,
                snapshot=selected.snapshot_id,
                as_of=selected.known_at,
            )
            publication = evidence["contract_validation"]["publication"]
            if (
                publication.get("source_max")
                and datetime.fromisoformat(publication["source_max"]) > selected.known_at
            ):
                raise ResearchError("input contains future source events")
            if evidence["mapping_hash"] != selected.mapping_hash or any(
                publication[key]
                != (
                    getattr(selected, key).isoformat().replace("+00:00", "Z")
                    if key == "published_at"
                    else getattr(selected, key)
                )
                for key in (
                    "snapshot_id",
                    "checksum",
                    "contract_hash",
                    "source_revision",
                    "published_at",
                )
            ):
                raise ResearchError("retained research input identity changed")
            tables[selected.role] = table
        universe_roles = {request.universe_role} | {
            item.universe_role for item in request.inputs if item.universe_role is not None
        }
        memberships = {}
        for role in universe_roles:
            universe = tables[role]
            if "symbol" not in universe.column_names:
                raise ResearchError("universe snapshot must identify canonical symbols")
            symbols = universe.column("symbol").to_pylist()
            if len(symbols) != len(set(symbols)) or not symbols:
                raise ResearchError("universe membership must be explicit and unique")
            memberships[role] = set(symbols)
        for selected in request.inputs:
            table = tables[selected.role]
            if (
                selected.role not in universe_roles
                and "symbol" in table.column_names
                and not set(table.column("symbol").to_pylist())
                <= memberships[selected.universe_role or request.universe_role]
            ):
                raise ResearchError("data includes instruments outside the point-in-time universe")
        random.seed(request.seed)
        np.random.seed(request.seed)
        source = str((project / "src").resolve())
        sys.path.insert(0, source)
        try:
            module_name, function_name = request.entrypoint.split(":")
            package = module_name.split(".")[0]
            for cached in list(sys.modules):
                if cached == package or cached.startswith(package + "."):
                    del sys.modules[cached]
            importlib.invalidate_caches()
            module = importlib.import_module(module_name)
            if not Path(module.__file__ or "").resolve().is_relative_to(project.resolve() / "src"):
                raise ResearchError("entrypoint resolved outside the built project")
            metrics = getattr(module, function_name)(
                ResearchContext(tables, request.parameters, request.seed)
            )
        finally:
            sys.path.remove(source)
        if len(reads) != len(request.inputs) or any(
            not item.get("completed") or not item.get("contract_validation", {}).get("verified")
            for item in reads
        ):
            raise ResearchError("function performed unplanned or unfinished market-data reads")
    if (
        not isinstance(metrics, dict)
        or not metrics
        or len(metrics) > 100
        or any(
            not isinstance(key, str)
            or isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            for key, value in metrics.items()
        )
    ):
        raise ResearchError("research function must return bounded finite numeric metrics")
    return {key: float(value) for key, value in metrics.items()}


def runtime_identity() -> tuple[dict[str, str], str]:
    runtime = {
        "python": platform.python_version(),
        "platform": platform.system(),
        "architecture": platform.machine(),
    }
    runtime.update(
        {
            distribution.metadata["Name"].lower(): distribution.version
            for distribution in importlib.metadata.distributions()
            if distribution.metadata.get("Name")
        }
    )
    return runtime, sha(canonical_json(runtime))
