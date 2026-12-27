"""Validate approved semantic bindings and historical membership before user code."""

from __future__ import annotations

import hashlib
from datetime import datetime

import pyarrow as pa

from jobs.common.data_access.contracts import canonical_json
from jobs.common.point_in_time.actions import read_actions
from jobs.common.point_in_time.calendar import input_partition, sessions
from jobs.common.point_in_time.clock import tzdata_version, utc
from jobs.common.point_in_time.models import (
    MembershipEvidence,
    TemporalError,
    TemporalEvidence,
    TemporalPolicy,
)


def policy_hash(policy: TemporalPolicy) -> str:
    return hashlib.sha256(canonical_json(policy.model_dump(mode="json"))).hexdigest()


def validate_policy(policy, temporal: TemporalPolicy) -> None:
    calendar_names = {x.dataset for x in temporal.calendars.values()}
    if calendar_names.intersection(temporal.datasets):
        raise ValueError("calendar datasets cannot masquerade as research observations")
    for calendar, spec in temporal.calendars.items():
        mapping = policy.data.datasets.get(spec.dataset)
        if (
            mapping is None
            or not mapping.contract
            or mapping.contract.owner != spec.owner
            or mapping.calendar != calendar
            or spec.dataset not in policy.grants
        ):
            raise ValueError("calendar ownership, mapping or grants differ from source policy")
        expected = {
            spec.date_column: "date",
            spec.open_column: "timestamp",
            spec.close_column: "timestamp",
            spec.is_open_column: "bool",
            spec.version_column: "string",
        }
        if any(
            name not in mapping.columns or mapping.columns[name].dtype != kind
            for name, kind in expected.items()
        ):
            raise ValueError("calendar mapping has incompatible semantic columns")
        if any(
            mapping.columns[name].nullable
            for name in (spec.date_column, spec.is_open_column, spec.version_column)
        ):
            raise ValueError("calendar identity and open/closed classification must be non-null")
    for name, semantics in temporal.datasets.items():
        mapping = policy.data.datasets.get(name)
        if (
            mapping is None
            or not mapping.contract
            or mapping.contract.owner != semantics.owner
            or mapping.calendar != semantics.calendar
            or name not in policy.grants
            or mapping.columns[mapping.contract.partition_column].dtype != "date"
        ):
            raise ValueError("dataset semantics differ from approved ownership/calendar/grants")
        for price in semantics.price_columns:
            if (
                semantics.kind != "observation"
                or price not in mapping.columns
                or mapping.columns[price].dtype != "float64"
                or mapping.columns[price].unit != "USD"
            ):
                raise ValueError("adjustable prices require source-declared USD float columns")
        expected_columns: dict[str | None, str] = {semantics.instrument_column: "string"}
        if semantics.kind == "observation":
            expected_columns[semantics.observation_column] = "timestamp"
        elif semantics.kind == "universe":
            expected_columns.update(
                {
                    semantics.valid_from_column: "timestamp",
                    semantics.valid_until_column: "timestamp",
                }
            )
        else:
            expected_columns.update(
                {
                    semantics.action_id_column: "string",
                    semantics.action_version_column: "int64",
                    semantics.action_kind_column: "string",
                    semantics.announced_column: "timestamp",
                    semantics.effective_column: "timestamp",
                    semantics.split_ratio_column: "float64",
                    semantics.cash_amount_column: "float64",
                    semantics.currency_column: "string",
                    semantics.new_symbol_column: "string",
                }
            )
            if mapping.contract.source_timestamp != semantics.announced_column:
                raise ValueError("corporate-action availability must use source announcement time")
        if any(
            column is None or column not in mapping.columns or mapping.columns[column].dtype != kind
            for column, kind in expected_columns.items()
        ):
            raise ValueError("dataset mapping has incompatible semantic columns")
        required: list[str | None] = [semantics.instrument_column]
        if semantics.kind == "observation":
            required.append(semantics.observation_column)
        elif semantics.kind == "universe":
            required.append(semantics.valid_from_column)
        else:
            required.extend(
                [
                    semantics.action_id_column,
                    semantics.action_version_column,
                    semantics.action_kind_column,
                    semantics.announced_column,
                    semantics.effective_column,
                ]
            )
            assert semantics.split_ratio_column and semantics.cash_amount_column
            if (
                mapping.columns[semantics.split_ratio_column].unit != "new_shares_per_old_share"
                or mapping.columns[semantics.cash_amount_column].unit
                != "USD_per_share_at_effective_time"
            ):
                raise ValueError("corporate-action units differ from the explicit source terms")
        if any(name is None or mapping.columns[name].nullable for name in required):
            raise ValueError("temporal identity and availability columns must be non-null")


def validate_inputs(request, policy, tables: dict[str, pa.Table], *, configured: dict):
    temporal = policy.temporal_policy
    plan = request.point_in_time
    if temporal is None or plan is None or plan.policy_hash != policy_hash(temporal):
        raise TemporalError("approved temporal policy changed or is missing")
    if plan.calendar_inputs != {name: spec.role for name, spec in temporal.calendars.items()}:
        raise TemporalError("calendar input roles differ from the approved policy")
    if plan.tzdata_version != tzdata_version():
        raise TemporalError("frozen timezone database differs from the request")
    pins = {pin.role: pin for pin in request.inputs}
    calendars = {}
    for calendar, spec in temporal.calendars.items():
        pin = pins.get(spec.role)
        if pin is None or (pin.dataset, pin.partition) != (spec.dataset, spec.partition):
            raise TemporalError("request lacks its approved calendar publication")
        calendars[calendar] = sessions(calendar, spec, tables[spec.role])
    for saved in plan.sessions:
        if saved.calendar not in calendars:
            raise TemporalError("request contains an unapproved calendar")
        actual = calendars[saved.calendar].get(saved.trade_date)
        if actual != saved:
            raise TemporalError("saved session differs from the pinned calendar")
    if plan.decision_calendar != temporal.decision_calendar:
        raise TemporalError("request changed the approved decision calendar")
    decision = calendars[temporal.decision_calendar].get(request.run_date)
    if decision is None or (request.mode == "as_known" and request.known_at > decision.closes_at):
        raise TemporalError("decision cutoff exceeds the approved trading session")
    for calendar, spec in temporal.calendars.items():
        relevant = [s.opens_at for s in plan.sessions if s.calendar == calendar]
        gate = (
            min([request.known_at, *relevant]) if request.mode == "as_known" else request.known_at
        )
        if pins[spec.role].known_at > gate or pins[spec.role].published_at > gate:
            raise TemporalError("calendar information was not known at the session cutoff")
    for item in configured["inputs"]:
        pin = pins[item["role"]]
        spec = temporal.datasets.get(pin.dataset)
        if spec is None:
            raise TemporalError("input lacks its source semantic contract")
        expected = input_partition(calendars[spec.calendar], request.run_date, item)
        if pin.partition != expected:
            raise TemporalError("input session differs from the committed research project")
    memberships = {}
    evidence = []
    universe_roles = {request.universe_role} | {
        p.universe_role for p in request.inputs if p.universe_role
    }
    for role in sorted(universe_roles):
        pin = pins[role]
        spec = temporal.datasets.get(pin.dataset)
        if spec is None or spec.kind != "universe":
            raise TemporalError("universe role is not an approved historical membership source")
        related = [
            p
            for p in request.inputs
            if (p.universe_role or request.universe_role) == role
            and p.role not in universe_roles
            and p.role not in {x.role for x in temporal.calendars.values()}
        ]
        relevant = [
            plan.session(temporal.datasets[p.dataset].calendar, p.partition) for p in related
        ]
        if not relevant:
            raise TemporalError("historical universe has no associated observation session")
        if len({(s.calendar, s.trade_date) for s in relevant}) != 1:
            raise TemporalError("distinct sessions require separate historical universe roles")
        instant = min(x.opens_at for x in relevant)
        if any(x.calendar != spec.calendar for x in relevant):
            raise TemporalError("universe and observations require the same source calendar")
        first = min(relevant, key=lambda x: x.opens_at)
        if (
            pin.partition not in {first.trade_date, first.previous_open_date}
            or pin.known_at > instant
        ):
            raise TemporalError(
                "historical universe is later than or stale for its trading session"
            )
        active = []
        intervals: dict[str, list[tuple[datetime, datetime | None]]] = {}
        spec_from, spec_until = spec.valid_from_column, spec.valid_until_column
        assert spec_from and spec_until
        for row in tables[role].to_pylist():
            identity = row[spec.instrument_column]
            begin, end = row[spec_from], row[spec_until]
            if not isinstance(identity, str) or not identity:
                raise TemporalError("universe needs explicit permanent instrument identities")
            begin = utc(begin)
            end = utc(end) if end is not None else None
            if end is not None and begin >= end:
                raise TemporalError("invalid historical membership interval")
            for previous_begin, previous_end in intervals.setdefault(identity, []):
                if (end is None or previous_begin < end) and (
                    previous_end is None or begin < previous_end
                ):
                    raise TemporalError("overlapping historical membership versions")
            intervals[identity].append((begin, end))
            active.append(begin <= instant and (end is None or instant < end))
        selected = tables[role].filter(pa.array(active))
        identities = selected.column(spec.instrument_column).to_pylist()
        if not identities or len(set(identities)) != len(identities):
            raise TemporalError("historical membership is empty or ambiguous")
        memberships[role] = set(identities)
        tables[role] = selected
        evidence.append(
            MembershipEvidence(
                role=role,
                as_of=instant,
                members=len(identities),
                selection_sha256=hashlib.sha256(canonical_json(sorted(identities))).hexdigest(),
            )
        )
    actions = {}
    for pin in request.inputs:
        if pin.role in {x.role for x in temporal.calendars.values()}:
            continue
        spec = temporal.datasets.get(pin.dataset)
        if spec is None:
            raise TemporalError("input has no approved temporal semantics")
        if pin.role in universe_roles:
            continue
        if spec.kind == "universe":
            raise TemporalError("membership source cannot be used as an observation")
        session = plan.session(spec.calendar, pin.partition)
        if spec.kind == "corporate_actions":
            actions[pin.role] = read_actions(tables[pin.role], spec, pin.known_at)
            continue
        if pin.documentation.adjustments != "unadjusted":
            raise TemporalError(
                "opaque pre-adjusted observations require an explicit upstream audit contract"
            )
        assert spec.observation_column
        for row in tables[pin.role].to_pylist():
            instant = utc(row[spec.observation_column])
            if not session.opens_at <= instant <= min(session.closes_at, utc(pin.known_at)):
                raise TemporalError("observation is outside its source session or looks ahead")
            if (
                row[spec.instrument_column]
                not in memberships[pin.universe_role or request.universe_role]
            ):
                raise TemporalError("observation is outside the historical universe")
    flat = [a.model_dump(mode="json") for role in sorted(actions) for a in actions[role]]
    receipt = TemporalEvidence(
        policy_hash=plan.policy_hash,
        tzdata_version=plan.tzdata_version,
        memberships=tuple(evidence),
        corporate_actions=len(flat),
        corporate_actions_sha256=hashlib.sha256(canonical_json(flat)).hexdigest(),
    )
    return actions, receipt
