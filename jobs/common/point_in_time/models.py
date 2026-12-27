"""Temporal semantics belong to approved source policy, never inferred from rows."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from jobs.common.data_access.models import DataAccessError, Model, Name

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Identity = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}$")]


class TemporalError(DataAccessError):
    pass


class CalendarContract(Model):
    owner: Name
    version: Identity
    timezone: str = Field(min_length=1, max_length=100)
    dataset: Name
    partition: date
    role: Name
    date_column: Name = "session_date"
    open_column: Name = "opens_at"
    close_column: Name = "closes_at"
    is_open_column: Name = "is_open"
    version_column: Name = "calendar_version"
    open_day_offset: Literal[-1, 0] = 0
    close_day_offset: Literal[0, 1] = 0

    @field_validator("timezone")
    @classmethod
    def supported_zone(cls, value):
        from jobs.common.point_in_time.clock import zone

        zone(value)
        return value


class DatasetSemantics(Model):
    owner: Name
    kind: Literal["observation", "universe", "corporate_actions"]
    calendar: Name
    instrument_column: Name = "instrument_id"
    instrument_identity: Literal["permanent_id"]
    observation_column: Name | None = None
    price_columns: tuple[Name, ...] = ()
    valid_from_column: Name | None = None
    valid_until_column: Name | None = None
    action_id_column: Name | None = None
    action_version_column: Name | None = None
    action_kind_column: Name | None = None
    announced_column: Name | None = None
    effective_column: Name | None = None
    split_ratio_column: Name | None = None
    cash_amount_column: Name | None = None
    currency_column: Name | None = None
    new_symbol_column: Name | None = None
    cash_currency: Literal["USD"] | None = None
    cash_terms: Literal["per_share_at_effective_time"] | None = None
    split_terms: Literal["new_shares_per_old_share"] | None = None

    @model_validator(mode="after")
    def complete(self):
        required = {
            "observation": (self.observation_column,),
            "universe": (self.valid_from_column, self.valid_until_column),
            "corporate_actions": (
                self.action_id_column,
                self.action_version_column,
                self.action_kind_column,
                self.announced_column,
                self.effective_column,
                self.split_ratio_column,
                self.cash_amount_column,
                self.currency_column,
                self.new_symbol_column,
                self.cash_currency,
                self.cash_terms,
                self.split_terms,
            ),
        }
        if any(x is None for x in required[self.kind]):
            raise ValueError("source temporal semantics are incomplete")
        return self


class TemporalPolicy(Model):
    schema_version: Literal[1] = 1
    decision_calendar: Name
    calendars: dict[Name, CalendarContract] = Field(min_length=1, max_length=16)
    datasets: dict[Name, DatasetSemantics] = Field(min_length=1, max_length=256)

    @model_validator(mode="after")
    def references(self):
        if self.decision_calendar not in self.calendars or any(
            value.calendar not in self.calendars for value in self.datasets.values()
        ):
            raise ValueError("source refers to an undeclared calendar")
        roles = [value.role for value in self.calendars.values()]
        datasets = [value.dataset for value in self.calendars.values()]
        if len(set(roles)) != len(roles) or len(set(datasets)) != len(datasets):
            raise ValueError("calendar roles and datasets must be distinct")
        return self


class Session(Model):
    calendar: Name
    version: Identity
    timezone: str
    trade_date: date
    opens_at: datetime
    closes_at: datetime
    previous_open_date: date | None

    @field_validator("opens_at", "closes_at")
    @classmethod
    def aware(cls, value):
        from jobs.common.point_in_time.clock import utc

        return utc(value)

    @model_validator(mode="after")
    def order(self):
        if self.opens_at >= self.closes_at or (
            self.previous_open_date is not None and self.previous_open_date >= self.trade_date
        ):
            raise ValueError("invalid session ordering")
        return self


class TemporalPlan(Model):
    schema_version: Literal[1] = 1
    policy_hash: Digest
    tzdata_version: str
    decision_calendar: Name
    sessions: tuple[Session, ...] = Field(min_length=1, max_length=3662)
    calendar_inputs: dict[Name, Name] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def unique(self):
        if (
            self.decision_calendar not in self.calendar_inputs
            or any(s.calendar not in self.calendar_inputs for s in self.sessions)
            or len(set(self.calendar_inputs.values())) != len(self.calendar_inputs)
        ):
            raise ValueError("temporal calendar/input references are invalid")
        identities = [(s.calendar, s.trade_date) for s in self.sessions]
        if len(set(identities)) != len(identities):
            raise ValueError("duplicate session in temporal plan")
        return self

    def session(self, calendar: str, day: date) -> Session:
        matches = [s for s in self.sessions if (s.calendar, s.trade_date) == (calendar, day)]
        if len(matches) != 1:
            raise TemporalError("source calendar does not cover the requested trading session")
        return matches[0]


class SnapshotSelection(Model):
    snapshot_id: Identity
    source_revision: Identity


class MembershipEvidence(Model):
    role: Name
    as_of: datetime
    members: int = Field(ge=1)
    selection_sha256: Digest

    @field_validator("as_of")
    @classmethod
    def aware(cls, value):
        from jobs.common.point_in_time.clock import utc

        return utc(value)


class TemporalEvidence(Model):
    schema_version: Literal[1] = 1
    policy_hash: Digest
    tzdata_version: str
    memberships: tuple[MembershipEvidence, ...] = Field(min_length=1, max_length=3662)
    corporate_actions: int = Field(ge=0)
    corporate_actions_sha256: Digest
    operations: tuple[Annotated[str, Field(max_length=500)], ...] = Field(
        default=(), max_length=100
    )
