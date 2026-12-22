"""Whole-result validation, canonical content digests, lineage and quarantine."""

from __future__ import annotations

import hashlib
import json
import operator
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime
from typing import Annotated, Any, Literal
from uuid import uuid4

from pydantic import Field, ValidationError, model_validator

from jobs.common.data_access.models import DataContract, Model, Name, Query, ResultError, Source
from jobs.common.data_access.values import wire_value

Identity = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}$")]
_READS: ContextVar[list[dict[str, Any]] | None] = ContextVar("validated_reads", default=None)


class ContractError(ResultError):
    def __init__(self, code: str, context: dict[str, Any] | None = None) -> None:
        super().__init__(f"data contract violation: {code}")
        self.code = code
        self.context = context or {}
        self.quarantined = False


@contextmanager
def validation_session() -> Iterator[list[dict[str, Any]]]:
    reads: list[dict[str, Any]] = []
    token = _READS.set(reads)
    try:
        yield reads
    finally:
        _READS.reset(token)


def track_read(metadata: dict[str, Any]) -> None:
    reads = _READS.get()
    if reads is not None:
        reads.append(metadata)


class Publication(Model):
    dataset: Name
    contract_id: Name
    contract_version: int = Field(ge=1)
    contract_hash: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    partition: date
    snapshot_id: Identity
    is_current: bool
    status: Literal["complete"]
    row_count: int = Field(ge=0, le=10_000_000)
    checksum: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    source_revision: Identity
    published_at: datetime
    source_min: datetime | None
    source_max: datetime | None
    ingestion_min: datetime | None
    ingestion_max: datetime | None

    @model_validator(mode="after")
    def valid_times(self) -> Publication:
        times = (self.source_min, self.source_max, self.ingestion_min, self.ingestion_max)
        for value in (*times, self.published_at):
            if value is not None and (value.tzinfo is None or value.utcoffset() is None):
                raise ValueError("publication timestamps must be aware")
        if self.row_count == 0 and any(value is not None for value in times):
            raise ValueError("empty publication bounds must be null")
        if self.row_count > 0 and any(value is None for value in times):
            raise ValueError("nonempty publication requires all timestamp bounds")
        if self.row_count:
            assert self.source_min is not None and self.source_max is not None
            assert self.ingestion_min is not None and self.ingestion_max is not None
            if (
                self.source_min > self.source_max
                or self.ingestion_min > self.ingestion_max
                or self.ingestion_max > self.published_at
            ):
                raise ValueError("invalid publication timestamp bounds")
        return self


class QuarantineConfig(Model):
    state: Source
    initialize: bool = False

    @model_validator(mode="after")
    def valid_state(self) -> QuarantineConfig:
        if self.state.plugin not in {"sqlite", "postgresql"}:
            raise ValueError("quarantine requires a supported database state profile")
        return self


def quarantine(error: ContractError, env: Mapping[str, str], context: dict[str, Any]) -> None:
    """Reject the entire input scope by reference, without copying raw rows/logs."""
    from jobs.common.data_access.incremental import StateStore

    store = None
    try:
        raw = env.get("RP_DATA_QUARANTINE_CONFIG", "")
        if not raw or len(raw) > 65536:
            raise ValueError
        config = QuarantineConfig.model_validate_json(raw)
        store = StateStore(config.state, env)
        if config.initialize:
            store.initialize()
        store.quarantine(
            "contract_" + uuid4().hex,
            -1,
            error.code,
            {**context, **error.context, "status": "rejected"},
        )
        error.quarantined = True
    except Exception:
        raise ContractError("quarantine_unavailable", {"violation_code": error.code}) from None
    finally:
        if store is not None:
            store.close()


def canonical_json(value: Any) -> bytes:
    return json.dumps(
        value,
        default=wire_value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


class ContentDigest:
    """jarvis-content-v1: canonical schema header then canonical rows in contract order."""

    def __init__(self, contract: DataContract) -> None:
        self.contract = contract
        self._hash = hashlib.sha256()
        self._hash.update(b"jarvis-content-v1\n")
        self._hash.update(
            canonical_json(
                {
                    "contract_id": contract.contract_id,
                    "version": contract.version,
                    "order_by": contract.order_by,
                    "columns": {
                        name: {"dtype": field.dtype, "nullable": field.nullable, "unit": field.unit}
                        for name, field in contract.columns.items()
                    },
                }
            )
            + b"\n"
        )

    def update(self, row: dict[str, Any]) -> None:
        values = {
            name: (0.0 if type(row[name]) is float and row[name] == 0 else row[name])
            for name in self.contract.columns
        }
        self._hash.update(canonical_json(values) + b"\n")

    def hexdigest(self) -> str:
        return self._hash.hexdigest()


def contract_hash(contract: DataContract) -> str:
    return hashlib.sha256(canonical_json(contract.model_dump(mode="json"))).hexdigest()


def publication_for_rows(
    contract: DataContract,
    dataset: str,
    partition: date,
    snapshot_id: str,
    source_revision: str,
    rows: list[dict[str, Any]],
    published_at: datetime,
    *,
    is_current: bool = True,
) -> dict[str, Any]:
    """Producer helper; callers must supply canonical rows in declared order.

    This computes metadata, not approval or validation of a producer's semantics.
    Consumers independently validate rows against these declared expectations.
    """
    digest = ContentDigest(contract)
    for row in rows:
        digest.update(row)
    source = [row[contract.source_timestamp] for row in rows]
    ingestion = [row[contract.ingestion_timestamp] for row in rows]
    return Publication(
        dataset=dataset,
        contract_id=contract.contract_id,
        contract_version=contract.version,
        contract_hash=contract_hash(contract),
        partition=partition,
        snapshot_id=snapshot_id,
        is_current=is_current,
        status="complete",
        row_count=len(rows),
        checksum=digest.hexdigest(),
        source_revision=source_revision,
        published_at=published_at,
        source_min=min(source) if source else None,
        source_max=max(source) if source else None,
        ingestion_min=min(ingestion) if ingestion else None,
        ingestion_max=max(ingestion) if ingestion else None,
    ).model_dump()


class ContractValidator:
    def __init__(self, contract: DataContract, query: Query, now: datetime) -> None:
        self.contract, self.query, self.now = contract, query, now
        self.publication: Publication | None = None
        self.digest = ContentDigest(contract)
        self.rows = 0
        self.seen: list[set[tuple[Any, ...]]] = [set() for _ in contract.unique_keys]
        self.source_min: datetime | None = None
        self.source_max: datetime | None = None
        self.ingestion_min: datetime | None = None
        self.ingestion_max: datetime | None = None

    def bind(self, row: dict[str, Any]) -> Publication:
        try:
            publication = Publication.model_validate(row)
        except ValidationError:
            raise ContractError("invalid_publication_manifest") from None
        if (
            publication.dataset != self.query.dataset
            or publication.contract_id != self.contract.contract_id
            or publication.contract_version != self.contract.version
            or publication.contract_hash != contract_hash(self.contract)
            or publication.partition != self.query.partition
            or (self.query.snapshot is not None and publication.snapshot_id != self.query.snapshot)
            or (publication.published_at - self.now).total_seconds()
            > self.contract.max_future_seconds
        ):
            raise ContractError("publication_identity_or_time_mismatch")
        if self.query.as_of is not None and (
            publication.published_at > self.query.as_of
            or publication.ingestion_max is not None
            and publication.ingestion_max > self.query.as_of
        ):
            raise ContractError("publication_not_known_at_cutoff")
        if not self.contract.min_rows <= publication.row_count <= self.contract.max_rows:
            raise ContractError("publication_row_bounds")
        self.publication = publication
        return publication

    def observe(self, row: dict[str, Any]) -> None:
        contract = self.contract
        self.rows += 1
        if self.rows > contract.max_rows:
            raise ContractError("contract_row_limit")
        for name, field in contract.columns.items():
            value = row[name]
            if value is not None and (
                (field.minimum is not None and value < field.minimum)
                or (field.maximum is not None and value > field.maximum)
            ):
                raise ContractError("value_range", {"column": name})
        for index, key in enumerate(contract.unique_keys):
            value = tuple(row[name] for name in key)
            if value in self.seen[index]:
                raise ContractError("duplicate_key", {"columns": list(key)})
            self.seen[index].add(value)
        for rule in contract.comparisons:
            left, right = row[rule.left], row[rule.right]
            if (
                left is not None
                and right is not None
                and not {
                    "lt": operator.lt,
                    "le": operator.le,
                    "eq": operator.eq,
                    "ge": operator.ge,
                    "gt": operator.gt,
                }[rule.op](left, right)
            ):
                raise ContractError("column_comparison", {"columns": [rule.left, rule.right]})
        source, ingestion = row[contract.source_timestamp], row[contract.ingestion_timestamp]
        if (
            source > ingestion
            or (ingestion - self.now).total_seconds() > contract.max_future_seconds
        ):
            raise ContractError("source_ingestion_timestamp_order")
        for name, value in (("source", source), ("ingestion", ingestion)):
            minimum, maximum = getattr(self, name + "_min"), getattr(self, name + "_max")
            setattr(self, name + "_min", min(minimum, value) if minimum else value)
            setattr(self, name + "_max", max(maximum, value) if maximum else value)
        if self.publication:
            partition_value = row[contract.partition_column]
            partition = (
                partition_value.date() if isinstance(partition_value, datetime) else partition_value
            )
            if (
                partition != self.query.partition
                or row[contract.snapshot_column] != self.publication.snapshot_id
            ):
                raise ContractError("partition_or_snapshot_mismatch")
        self.digest.update(row)

    def finish(self) -> dict[str, Any]:
        publication = self.publication
        result = {
            "contract_id": self.contract.contract_id,
            "contract_version": self.contract.version,
            "contract_hash": contract_hash(self.contract),
            "checksum_algorithm": "jarvis-content-v1",
            "checksum": self.digest.hexdigest(),
            "rows": self.rows,
            "verified": False,
            "scope": "query",
        }
        if publication is None:
            return result
        if not self.contract.min_rows <= self.rows <= self.contract.max_rows:
            raise ContractError("partition_row_bounds")
        if self.rows != publication.row_count:
            raise ContractError("partition_incomplete")
        if self.digest.hexdigest() != publication.checksum:
            raise ContractError("checksum_mismatch")
        for name in ("source_min", "source_max", "ingestion_min", "ingestion_max"):
            if getattr(self, name) != getattr(publication, name):
                raise ContractError("timestamp_bounds_mismatch")
        result.update(
            {
                "verified": True,
                "scope": "partition",
                "publication": publication.model_dump(mode="json"),
            }
        )
        return result
