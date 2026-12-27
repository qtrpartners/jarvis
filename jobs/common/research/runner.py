"""One maintained function and explicit point-in-time inputs for preview and batch."""

from __future__ import annotations

import importlib
import importlib.metadata
import math
import os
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
from jobs.common.point_in_time.actions import Action
from jobs.common.point_in_time.models import TemporalEvidence, TemporalPolicy
from jobs.common.research.models import BuildContract, InputPin, ResearchError, ResearchRequest
from jobs.common.research.project import sha, verify_source


class ResearchContext:
    def __init__(self, tables: dict[str, pa.Table], parameters: dict[str, Any], seed: int):
        self._tables, self.parameters, self.seed = tables, parameters, seed
        self.temporal_evidence: TemporalEvidence | None = None
        self._request: ResearchRequest | None = None
        self._policy: TemporalPolicy | None = None
        self._actions: dict[str, tuple[Action, ...]] | None = None

    def table(self, role: str) -> pa.Table:
        return self._tables[role]

    def configure_temporal(self, request, policy, actions, evidence):
        self._request, self._policy, self._actions = request, policy, actions
        self.temporal_evidence = evidence

    def split_adjusted(
        self, role: str, price_column: str, *, through=None, actions_role: str | None = None
    ) -> pa.Table:
        from jobs.common.point_in_time.actions import split_adjusted
        from jobs.common.point_in_time.models import TemporalError

        if (
            self._request is None
            or self._policy is None
            or self._actions is None
            or self._request.point_in_time is None
        ):
            raise TemporalError("split adjustment requires a validated temporal plan")
        pin = next((p for p in self._request.inputs if p.role == role), None)
        if pin is None or self._policy.datasets[pin.dataset].kind != "observation":
            raise TemporalError("split adjustment requires a declared raw observation role")
        spec = self._policy.datasets[pin.dataset]
        if price_column not in spec.price_columns:
            raise TemporalError("adjustment price column is not declared by the source owner")
        decision = self._request.point_in_time.session(
            self._request.point_in_time.decision_calendar, self._request.run_date
        )
        from jobs.common.point_in_time.clock import utc

        horizon = (
            utc(through) if through is not None else min(self._request.known_at, decision.closes_at)
        )
        if horizon > min(self._request.known_at, decision.closes_at):
            raise TemporalError("adjustment horizon looks beyond the declared decision session")
        selected_role = actions_role or self._request.corporate_actions_role
        if selected_role not in self._actions:
            raise TemporalError(
                "split adjustment requires an explicit pinned corporate-action role"
            )
        action_pin = next(p for p in self._request.inputs if p.role == selected_role)
        if self._policy.datasets[action_pin.dataset].calendar != spec.calendar:
            raise TemporalError("adjustment requires pinned actions for the same source calendar")
        actions = self._actions[selected_role]
        result = split_adjusted(
            self.table(role),
            actions,
            spec,
            price_column,
            through=horizon,
            known_at=self._request.known_at,
        )
        if self.temporal_evidence is not None:
            self.temporal_evidence = self.temporal_evidence.model_copy(
                update={
                    "operations": (
                        *self.temporal_evidence.operations,
                        "split_adjustment_v1:" + role,
                    )
                }
            )
        return result

    def roll_holdings(
        self, holdings: dict[str, float], *, start, end, actions_role: str | None = None
    ) -> dict:
        from jobs.common.point_in_time.actions import roll_holdings
        from jobs.common.point_in_time.clock import utc
        from jobs.common.point_in_time.models import TemporalError

        if (
            self._request is None
            or self._policy is None
            or self._actions is None
            or self._request.point_in_time is None
        ):
            raise TemporalError("holdings transformation requires a validated temporal plan")
        selected_role = actions_role or self._request.corporate_actions_role
        if selected_role not in self._actions:
            raise TemporalError("holdings transformation requires an explicit pinned action role")
        decision = self._request.point_in_time.session(
            self._request.point_in_time.decision_calendar, self._request.run_date
        )
        if utc(end) > min(self._request.known_at, decision.closes_at):
            raise TemporalError("holdings horizon looks beyond the decision session")
        result = roll_holdings(
            holdings,
            self._actions[selected_role],
            start=start,
            end=end,
            known_at=self._request.known_at,
        )
        if self.temporal_evidence is not None:
            self.temporal_evidence = self.temporal_evidence.model_copy(
                update={
                    "operations": (
                        *self.temporal_evidence.operations,
                        "holdings_actions_v1:" + selected_role,
                    )
                }
            )
        return result


def pin(
    policy: AnalysisPolicy,
    dataset: str,
    role: str,
    partition,
    known_at,
    universe_role=None,
    *,
    snapshot=None,
    source_revision=None,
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
    _, evidence = approved.read_partition(dataset, partition, snapshot=snapshot, as_of=known_at)
    publication = evidence["contract_validation"]["publication"]
    if source_revision is not None and publication["source_revision"] != source_revision:
        raise ResearchError("selected source correction revision differs from the publication")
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


def evaluate(
    request: ResearchRequest,
    project: Path,
    build: BuildContract,
    *,
    temporal_receipt: dict | None = None,
    cache_receipt: dict | None = None,
    cache_mode: str | None = None,
    validate_only: bool = False,
    env: dict[str, str] | None = None,
) -> dict[str, float]:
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
    selected_cache = cache_mode or request.cache_mode
    if selected_cache not in {"off", "use", "refresh", "bypass"}:
        raise ResearchError("invalid research result cache mode")
    settings = config.get("cache", {})
    if not isinstance(settings.get("deterministic", False), bool):
        raise ResearchError("cache determinism must be a committed boolean declaration")
    cache_enabled = (
        not validate_only
        and selected_cache in {"use", "refresh"}
        and settings.get("deterministic") is True
    )
    if cache_enabled and not isinstance(settings.get("policy"), str):
        raise ResearchError("deterministic caching requires an owner-approved retention policy")
    if cache_receipt is not None:
        cache_receipt.update(
            state=(
                "disabled"
                if selected_cache == "off" or validate_only
                else "bypass"
                if selected_cache == "bypass"
                else "nondeterministic"
            )
        )
    jsonschema.Draft202012Validator(config["parameters"]["schema"]).validate(request.parameters)
    environment = dict(os.environ if env is None else env)
    policy = AnalysisPolicy.from_env(environment)
    if (request.environment, request.project, request.actor) != (
        policy.environment,
        policy.project,
        policy.principal,
    ):
        raise ResearchError(
            "research actor/project/environment differs from approved analysis policy"
        )
    expected_inputs = {item["role"]: item for item in config["inputs"]}
    calendar_roles = set()
    if policy.temporal_policy is not None:
        calendar_roles = {value.role for value in policy.temporal_policy.calendars.values()}
    actual_inputs = {p.role: p for p in request.inputs if p.role not in calendar_roles}
    if (
        set(actual_inputs) != set(expected_inputs)
        or request.universe_role != config["project"]["universe_role"]
        or request.corporate_actions_role != config["project"].get("corporate_actions_role")
        or any(
            (actual_inputs[role].dataset, actual_inputs[role].universe_role)
            != (value["dataset"], value.get("universe_role"))
            for role, value in expected_inputs.items()
        )
    ):
        raise ResearchError("request input roles differ from the committed research project")
    approved = client(environment)
    tables = {}
    with validation_session() as reads:
        for selected in request.inputs:
            from jobs.common.research.models import CatalogEntry

            documentation = CatalogEntry.model_validate(policy.catalog.get(selected.dataset, {}))
            if documentation != selected.documentation:
                raise ResearchError("approved dataset documentation changed")
            mapping = approved.describe(selected.dataset)
            if (
                mapping.contract is None
                or mapping.contract.owner != documentation.owner
                or mapping.calendar != documentation.calendar
            ):
                raise ResearchError("source ownership/calendar differs from approved catalog")
            if (
                request.point_in_time is None
                and documentation.adjustments == "point_in_time_adjusted"
            ):
                raise ResearchError("adjusted research requires explicit temporal source semantics")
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
        context = ResearchContext(tables, request.parameters, request.seed)
        if request.point_in_time is not None:
            from jobs.common.point_in_time.engine import validate_inputs

            actions, receipt = validate_inputs(request, policy, tables, configured=config)
            context.configure_temporal(request, policy.temporal_policy, actions, receipt)
        elif policy.temporal_policy is not None:
            raise ResearchError("approved temporal inputs require an explicit version-bound plan")
        else:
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
                    raise ResearchError(
                        "data includes instruments outside the point-in-time universe"
                    )
        if len(reads) != len(request.inputs) or any(
            not item.get("completed") or not item.get("contract_validation", {}).get("verified")
            for item in reads
        ):
            raise ResearchError("research inputs were not fully validated")
        if validate_only:
            if temporal_receipt is not None and context.temporal_evidence is not None:
                temporal_receipt.update(context.temporal_evidence.model_dump(mode="json"))
            return {}
        cache_runtime_hash = None
        if cache_enabled:
            from jobs.common.research import result_cache
            from jobs.common.research.publication_store import PublicationStore

            _, cache_runtime_hash = runtime_identity()
            with PublicationStore(policy, environment) as cache:
                cache.require_inputs(request.inputs, "cache")
                saved = (
                    result_cache.lookup(cache, request, cache_runtime_hash)
                    if selected_cache == "use"
                    else None
                )
            if saved is not None:
                payload = saved["value"]
                retained_temporal = payload.get("temporal")
                fresh_temporal = context.temporal_evidence
                if fresh_temporal is not None:
                    restored_temporal = TemporalEvidence.model_validate(retained_temporal)
                    if restored_temporal.model_dump(
                        exclude={"operations"}
                    ) != fresh_temporal.model_dump(exclude={"operations"}):
                        raise ResearchError(
                            "cached temporal evidence differs from revalidated inputs"
                        )
                    if temporal_receipt is not None:
                        temporal_receipt.update(restored_temporal.model_dump(mode="json"))
                elif retained_temporal is not None:
                    raise ResearchError("unexpected cached temporal evidence")
                if cache_receipt is not None:
                    cache_receipt.update(
                        state="hit",
                        key=payload["key"],
                        record_id=saved["id"],
                        producer_run_id=saved["metadata"]["producer_run_id"],
                    )
                return payload["metrics"]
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
            metrics = getattr(module, function_name)(context)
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
    if temporal_receipt is not None and context.temporal_evidence is not None:
        temporal_receipt.update(context.temporal_evidence.model_dump(mode="json"))
    if cache_enabled:
        from jobs.common.research import result_cache
        from jobs.common.research.publication_store import PublicationStore

        _, after_runtime = runtime_identity()
        if cache_runtime_hash != after_runtime:
            raise ResearchError("runtime changed while computing a cacheable result")
        with PublicationStore(policy, environment) as cache:
            cache.require_inputs(request.inputs, "cache")
            identifier = result_cache.save(
                cache,
                request,
                after_runtime,
                metrics,
                context.temporal_evidence.model_dump(mode="json")
                if context.temporal_evidence
                else None,
                settings["policy"],
            )
            saved = cache.get(identifier)
            if cache_receipt is not None:
                cache_receipt.update(
                    state="refresh" if selected_cache == "refresh" else "miss",
                    key=saved["logical_key"],
                    record_id=identifier,
                    producer_run_id=saved["metadata"]["producer_run_id"],
                )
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
