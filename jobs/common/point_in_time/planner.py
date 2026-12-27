"""Build a version-bound request from approved calendar and dataset publications."""

from __future__ import annotations

from datetime import UTC, date, datetime

from jobs.common.analysis import client
from jobs.common.point_in_time.calendar import input_partition, sessions
from jobs.common.point_in_time.clock import tzdata_version, utc
from jobs.common.point_in_time.engine import policy_hash
from jobs.common.point_in_time.models import SnapshotSelection, TemporalError, TemporalPlan


def prepare_inputs(
    policy, configured: list[dict], run_date: date, known_at, mode, selections, universe_role
):
    from jobs.common.research.models import InputPin
    from jobs.common.research.runner import pin

    temporal = policy.temporal_policy
    assert temporal is not None
    cutoff = (
        utc(known_at)
        if known_at is not None
        else datetime.combine(run_date, datetime.max.time(), UTC)
    )
    chosen = {role: SnapshotSelection.model_validate(value) for role, value in selections.items()}
    all_sessions, calendar_pins = {}, []
    requested_roles = {item["role"] for item in configured}
    if requested_roles.intersection(spec.role for spec in temporal.calendars.values()):
        raise TemporalError("project inputs cannot replace approved calendar roles")
    allowed_roles = requested_roles | {x.role for x in temporal.calendars.values()}
    if not set(chosen) <= allowed_roles:
        raise TemporalError("snapshot selections refer to an unknown input role")
    for calendar, spec in temporal.calendars.items():
        selection = chosen.get(spec.role)
        selected = pin(
            policy,
            spec.dataset,
            spec.role,
            spec.partition,
            cutoff,
            snapshot=selection.snapshot_id if selection else None,
            source_revision=selection.source_revision if selection else None,
        )
        table, _ = client().read_partition(
            spec.dataset, spec.partition, snapshot=selected.snapshot_id, as_of=cutoff
        )
        all_sessions[calendar] = sessions(calendar, spec, table)
        calendar_pins.append(selected)
    decision = all_sessions[temporal.decision_calendar].get(run_date)
    if decision is None:
        raise TemporalError("decision date is closed or absent from its approved calendar")
    cutoff = utc(known_at) if known_at is not None else decision.closes_at
    if mode == "as_known" and cutoff > decision.closes_at:
        raise TemporalError("later knowledge requires explicit restatement of the trading session")
    selected_sessions = {(decision.calendar, decision.trade_date): decision}
    items = []
    for item in configured:
        spec = temporal.datasets.get(item["dataset"])
        if spec is None:
            raise TemporalError("input has no approved temporal contract")
        partition = input_partition(all_sessions[spec.calendar], run_date, item)
        if spec.kind != "universe":
            session = all_sessions[spec.calendar].get(partition)
            if session is None:
                raise TemporalError(
                    "observation/action date is closed or absent from source calendar"
                )
            selected_sessions[(spec.calendar, partition)] = session
        items.append((item, spec, partition))
    for selected in calendar_pins:
        calendar = next(
            name for name, spec in temporal.calendars.items() if spec.role == selected.role
        )
        relevant = [s.opens_at for s in selected_sessions.values() if s.calendar == calendar]
        gate = min([cutoff, *relevant]) if mode == "as_known" else cutoff
        if selected.published_at > gate:
            raise TemporalError(
                "calendar revision was not known before the session; select an earlier snapshot"
            )
        calendar_pins[calendar_pins.index(selected)] = InputPin.model_validate(
            selected.model_dump() | {"known_at": gate}
        )
    universe_cutoffs: dict[str, datetime] = {}
    for item, spec, partition in items:
        if spec.kind != "universe":
            role = item.get("universe_role", universe_role)
            opening = selected_sessions[(spec.calendar, partition)].opens_at
            universe_cutoffs[role] = min(universe_cutoffs.get(role, opening), opening)
    inputs = []
    for item, spec, partition in items:
        role = item["role"]
        selected_at = min(cutoff, universe_cutoffs[role]) if spec.kind == "universe" else cutoff
        selection = chosen.get(role)
        inputs.append(
            pin(
                policy,
                item["dataset"],
                role,
                partition,
                selected_at,
                universe_role=item.get("universe_role"),
                snapshot=selection.snapshot_id if selection else item.get("snapshot_id"),
                source_revision=selection.source_revision
                if selection
                else item.get("source_revision"),
            )
        )
    plan = TemporalPlan(
        policy_hash=policy_hash(temporal),
        tzdata_version=tzdata_version(),
        decision_calendar=temporal.decision_calendar,
        calendar_inputs={name: spec.role for name, spec in temporal.calendars.items()},
        sessions=tuple(
            sorted(selected_sessions.values(), key=lambda s: (s.calendar, s.trade_date))
        ),
    )
    return cutoff, tuple([*inputs, *calendar_pins]), plan
