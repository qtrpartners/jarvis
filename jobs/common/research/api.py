"""Notebook-facing preview and request preparation, without browser-owned workers."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from jobs.common.analysis import AnalysisPolicy
from jobs.common.profiles import ProfileIdentity
from jobs.common.research.models import ResearchRequest
from jobs.common.research.project import configuration, source_contract
from jobs.common.research.runner import evaluate, pin


def prepare(
    project: Path,
    run_date: date,
    *,
    image_digest: str,
    image_reference: str | None = None,
    parameters: dict[str, Any] | None = None,
    seed: int = 0,
    known_at: datetime | None = None,
    mode: Literal["as_known", "restatement"] = "as_known",
    resource: str | None = None,
    clean: bool = True,
    selections: dict[str, dict[str, str]] | None = None,
    runtime_profile: ProfileIdentity | None = None,
    cache_mode: Literal["off", "use", "refresh", "bypass"] = "off",
) -> ResearchRequest:
    if runtime_profile is None and Path("/app/runtime-profile.json").is_file():
        from jobs.common.profiles import read

        runtime_profile = read()
    config = configuration(project)
    build = source_contract(project, clean=clean)
    policy = AnalysisPolicy.from_env()
    if selections:
        from jobs.common.point_in_time.models import SnapshotSelection

        selections = {
            role: SnapshotSelection.model_validate(value).model_dump()
            for role, value in selections.items()
        }
        allowed = {item["role"] for item in config["inputs"]}
        if policy.temporal_policy is not None:
            allowed.update(c.role for c in policy.temporal_policy.calendars.values())
        if not set(selections) <= allowed:
            raise ValueError("snapshot selections refer to unknown roles")
    temporal_plan = None
    if policy.temporal_policy is not None:
        from jobs.common.point_in_time.planner import prepare_inputs

        cutoff, inputs, temporal_plan = prepare_inputs(
            policy,
            config["inputs"],
            run_date,
            known_at,
            mode,
            selections or {},
            config["project"]["universe_role"],
        )
    else:
        cutoff = known_at or datetime.combine(run_date, datetime.max.time(), UTC)
        inputs = []
        # A universe must already have been published when each associated day opened.
        universe_cutoffs = {config["project"]["universe_role"]: run_date}
        for item in config["inputs"]:
            role = item.get("universe_role", config["project"]["universe_role"])
            day = run_date + timedelta(days=item["day_offset"])
            if item["role"] != role:
                universe_cutoffs[role] = min(universe_cutoffs.get(role, day), day)
        for item in config["inputs"]:
            partition = run_date + timedelta(days=item["day_offset"])
            selected = (
                min(
                    cutoff,
                    datetime.combine(universe_cutoffs[item["role"]], datetime.min.time(), UTC),
                )
                if item["role"] in universe_cutoffs
                else cutoff
            )
            inputs.append(
                pin(
                    policy,
                    item["dataset"],
                    item["role"],
                    partition,
                    selected,
                    universe_role=item.get("universe_role"),
                    snapshot=(selections or {})
                    .get(item["role"], {})
                    .get("snapshot_id", item.get("snapshot_id")),
                    source_revision=(selections or {})
                    .get(item["role"], {})
                    .get("source_revision", item.get("source_revision")),
                )
            )
    return ResearchRequest(
        run_id=uuid.uuid4().hex,
        project=build.project,
        actor=policy.principal,
        environment=policy.environment,
        run_date=run_date,
        known_at=cutoff,
        mode=mode,
        resource_class=resource
        or (
            "gpu-l4"
            if runtime_profile is not None and runtime_profile.profile == "gpu"
            else "medium"
        ),
        runtime_profile=runtime_profile,
        code_commit=build.code_commit,
        code_tree_hash=build.code_tree_hash,
        dependency_lock_hash=build.dependency_lock_hash,
        image_digest=image_digest,
        image_reference=image_reference or image_digest,
        entrypoint=build.entrypoint,
        parameters=parameters if parameters is not None else config["parameters"]["defaults"],
        seed=seed,
        universe_role=config["project"]["universe_role"],
        corporate_actions_role=config["project"].get("corporate_actions_role"),
        inputs=tuple(inputs),
        point_in_time=temporal_plan,
        cache_mode=cache_mode,
    )


def preview(
    project: str | Path, run_date: date, *, parameters: dict | None = None, seed: int = 0
) -> dict[str, float]:
    """Development preview only; it neither submits nor publishes a completed run."""
    project = Path(project).resolve()
    request = prepare(
        project,
        run_date,
        image_digest="sha256:" + "0" * 64,
        parameters=parameters,
        seed=seed,
        clean=False,
    )
    return evaluate(request, project, source_contract(project, clean=False))
