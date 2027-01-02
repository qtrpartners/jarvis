"""Sealed change-log polling with transactional state and correction reconciliation."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from collections.abc import Mapping
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from pydantic import Field, ValidationError, model_validator

from jobs.common.data_access import deadline
from jobs.common.data_access.adapters import PostgreSQLAdapter
from jobs.common.data_access.client import DataClient
from jobs.common.data_access.models import (
    ConfigurationError,
    DataAccessError,
    Filter,
    Model,
    Name,
    Query,
    QueryError,
    ResultError,
    Source,
)
from jobs.common.data_access.values import wire_value


class IncrementalError(DataAccessError):
    """A source/state contract failed; do not advance the checkpoint."""


class GapError(IncrementalError):
    pass


class StateError(IncrementalError):
    pass


class ConcurrentConsumerError(StateError):
    pass


class IncrementalConfig(Model):
    consumer: Name
    dataset: Name
    frontier_dataset: Name
    state: Source
    key_columns: tuple[Name, ...] = Field(min_length=1)
    sequence_column: Name = "sequence"
    revision_column: Name = "revision"
    operation_column: Name = "operation"
    event_time_column: Name = "updated_at"
    availability_time_column: Name | None = None
    batch_rows: int = Field(default=1000, ge=1, le=10000)
    reconcile_rows: int = Field(default=100, ge=0, le=10000)
    poll_seconds: float = Field(default=5, ge=0.1, le=3600, allow_inf_nan=False)
    timeout_seconds: float = Field(default=30, gt=0, le=300, allow_inf_nan=False)
    max_frontier_age_seconds: float = Field(default=120, gt=0, allow_inf_nan=False)
    max_future_seconds: float = Field(default=30, ge=0, allow_inf_nan=False)
    max_failures: int = Field(default=10, ge=1, le=100)
    max_backoff_seconds: float = Field(default=60, ge=1, le=300, allow_inf_nan=False)
    initialize: bool = False

    @model_validator(mode="after")
    def distinct_fields(self) -> IncrementalConfig:
        fields = (
            self.sequence_column,
            self.revision_column,
            self.operation_column,
            self.event_time_column,
            *self.key_columns,
        )
        if len(set(fields)) != len(fields):
            raise ValueError("event control columns and entity keys must be distinct")
        if self.state.plugin not in {"sqlite", "postgresql"}:
            raise ValueError("state must use sqlite or postgresql")
        return self

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> IncrementalConfig:
        raw = (os.environ if env is None else env).get("RP_INCREMENTAL_CONFIG", "")
        try:
            if not raw or len(raw) > 65536:
                raise ValueError
            return cls.model_validate_json(raw)
        except (ValidationError, ValueError):
            raise ConfigurationError("invalid RP_INCREMENTAL_CONFIG") from None


def _json(value: Any) -> str:
    return json.dumps(
        value, default=wire_value, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def _hash(value: Any) -> str:
    return hashlib.sha256(_json(value).encode()).hexdigest()


class StateStore:
    """Consumer-owned writable operational tables, separate from source/metadata DBs.

    A checkpoint, event receipts and materialized entity versions commit together.
    Source plugins remain read-only; writable state is explicitly configured here.
    """

    def __init__(self, source: Source, env: Mapping[str, str] | None = None) -> None:
        deadline.check()
        self.source = source
        self.postgres = source.plugin == "postgresql"
        try:
            if self.postgres:
                self.connection = PostgreSQLAdapter().connect(
                    source, os.environ if env is None else env
                )
                import psycopg

                self.connection.read_only = False
                self.connection.isolation_level = psycopg.IsolationLevel.READ_COMMITTED
                # Explicit state writes, bounded independently of the source scan.
                self.connection.execute("SET statement_timeout = '30s'")
                self.connection.execute("SET lock_timeout = '5s'")
                self.connection.commit()
            elif source.plugin == "sqlite" and source.path:
                path = Path(source.path)
                if path.is_symlink() or path.parent.is_symlink():
                    raise StateError("state database cannot use a symlink")
                if os.name == "nt":
                    from jobs.common.private_files import assert_private, secure_file

                    if path.parent == Path.home() or path.parent == Path(path.anchor):
                        raise StateError("state requires a dedicated private directory")
                    parent_exists = path.parent.exists()
                    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                    if not parent_exists:
                        secure_file(path.parent)
                    else:
                        assert_private(path.parent)
                    try:
                        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
                    except FileExistsError:
                        assert_private(path)
                    else:
                        os.close(descriptor)
                        secure_file(path)
                else:
                    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                    # Reserve permissions before SQLite creates its database/WAL.
                    descriptor = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                    os.close(descriptor)
                    if path.stat().st_mode & 0o077:
                        raise StateError("state database requires private file permissions")
                budget = deadline.current()
                self.connection = sqlite3.connect(
                    path, timeout=budget.remaining(5) if budget else 5, isolation_level=None
                )
                deadline.configure_sqlite(self.connection)
                self.connection.execute("PRAGMA journal_mode=WAL")
                self.connection.execute("PRAGMA synchronous=FULL")
                self.connection.execute("PRAGMA busy_timeout=5000")
                deadline.configure_sqlite(self.connection)
            else:
                raise StateError("state requires an approved SQLite/PostgreSQL profile")
            deadline.check()
        except DataAccessError:
            with deadline.cleanup(), suppress(Exception):
                if hasattr(self, "connection"):
                    deadline.close(self.connection)
            raise
        except Exception:
            with deadline.cleanup(), suppress(Exception):
                if hasattr(self, "connection"):
                    deadline.close(self.connection)
            raise StateError("could not open consumer state database") from None

    def close(self) -> None:
        deadline.close(self.connection)

    def execute(self, sql: str, parameters: tuple[Any, ...] = ()) -> Any:
        deadline.check()
        if not self.postgres:
            deadline.configure_sqlite(self.connection)
        return self.connection.execute(sql.replace("?", "%s") if self.postgres else sql, parameters)

    def _begin(self) -> None:
        if not self.postgres:
            self.connection.execute("BEGIN IMMEDIATE")

    def initialize(self) -> None:
        try:
            self._begin()
            for sql in (
                "CREATE TABLE IF NOT EXISTS feed_schema (version INTEGER PRIMARY KEY)",
                "CREATE TABLE IF NOT EXISTS feed_checkpoint (consumer TEXT PRIMARY KEY, "
                "fingerprint TEXT NOT NULL, epoch TEXT NOT NULL, sequence BIGINT NOT NULL, "
                "event_time TEXT, poll_time TEXT NOT NULL)",
                "CREATE TABLE IF NOT EXISTS feed_records (consumer TEXT NOT NULL, entity_key TEXT "
                "NOT NULL, revision BIGINT NOT NULL, event_hash TEXT NOT NULL, deleted INTEGER NOT "
                "NULL, payload TEXT NOT NULL, PRIMARY KEY(consumer, entity_key))",
                "CREATE TABLE IF NOT EXISTS feed_receipts (consumer TEXT NOT NULL, sequence BIGINT "
                "NOT NULL, event_hash TEXT NOT NULL, PRIMARY KEY(consumer, sequence))",
                "CREATE TABLE IF NOT EXISTS feed_quarantine (consumer TEXT NOT NULL, "
                "sequence BIGINT "
                "NOT NULL, reason TEXT NOT NULL, payload TEXT NOT NULL, recorded_at TEXT NOT NULL, "
                "PRIMARY KEY(consumer, sequence, reason))",
            ):
                self.execute(sql)
            self.execute("INSERT INTO feed_schema VALUES (1) ON CONFLICT DO NOTHING")
            if self.execute("SELECT version FROM feed_schema").fetchall() != [(1,)]:
                raise StateError("unsupported consumer state schema")
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise StateError("consumer state initialization failed") from None

    def checkpoint(self, consumer: str) -> tuple[Any, ...] | None:
        try:
            if self.execute("SELECT version FROM feed_schema").fetchall() != [(1,)]:
                raise StateError("unsupported consumer state schema")
            row = self.execute(
                "SELECT fingerprint, epoch, sequence, event_time FROM "
                "feed_checkpoint WHERE consumer = ?",
                (consumer,),
            ).fetchone()
            self.connection.commit()
            return row
        except Exception:
            self.connection.rollback()
            raise StateError("consumer state is unavailable; initialize it explicitly") from None

    def healthy(self, consumer: str, max_age: float) -> bool:
        try:
            row = self.execute(
                "SELECT poll_time FROM feed_checkpoint WHERE consumer=?", (consumer,)
            ).fetchone()
            self.connection.commit()
            return bool(
                row
                and 0
                <= (datetime.now(UTC) - datetime.fromisoformat(row[0])).total_seconds()
                <= max_age
            )
        except Exception:
            self.connection.rollback()
            return False

    def receipts(self, consumer: str, start: int, end: int) -> dict[int, str]:
        try:
            rows = self.execute(
                "SELECT sequence,event_hash FROM feed_receipts WHERE consumer=? "
                "AND sequence>=? AND sequence<=?",
                (consumer, start, end),
            ).fetchall()
            self.connection.commit()
            return dict(rows)
        except Exception:
            self.connection.rollback()
            raise StateError("consumer receipts are unavailable") from None

    def quarantine(self, consumer: str, sequence: int, reason: str, payload: Any = None) -> None:
        try:
            self._begin()
            self.execute(
                "INSERT INTO feed_quarantine VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING",
                (consumer, sequence, reason, _json(payload), datetime.now(UTC).isoformat()),
            )
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise StateError("quarantine could not be recorded; consumer remains blocked") from None

    def apply(
        self,
        config: IncrementalConfig,
        fingerprint: str,
        epoch: str,
        expected: int,
        rows: list[dict[str, Any]],
        now: datetime,
    ) -> dict[str, int]:
        counts = {"applied": 0, "duplicates": 0, "stale": 0}
        event: dict[str, Any] | None = None
        try:
            self._begin()
            if self.execute("SELECT version FROM feed_schema").fetchall() != [(1,)]:
                raise StateError("unsupported consumer state schema")
            self.execute(
                "INSERT INTO feed_checkpoint VALUES (?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                (config.consumer, fingerprint, epoch, 0, None, now.isoformat()),
            )
            lock = " FOR UPDATE" if self.postgres else ""
            current = self.execute(
                "SELECT fingerprint,epoch,sequence,event_time FROM "
                "feed_checkpoint WHERE consumer=?" + lock,
                (config.consumer,),
            ).fetchone()
            if current[:3] != (fingerprint, epoch, expected):
                raise ConcurrentConsumerError("checkpoint changed or source contract differs")
            for index, event in enumerate(rows, start=expected + 1):
                if event[config.sequence_column] != index:
                    raise GapError("source change sequence is missing or duplicated")
                key = _json([event[name] for name in config.key_columns])
                revision = event[config.revision_column]
                operation = event[config.operation_column]
                timestamp = event[config.event_time_column]
                if (
                    revision < 1
                    or operation not in {"upsert", "delete"}
                    or any(event[name] is None or event[name] == "" for name in config.key_columns)
                    or (timestamp - now).total_seconds() > config.max_future_seconds
                ):
                    raise IncrementalError("invalid event version, operation, key or timestamp")
                content_hash = _hash(
                    {k: v for k, v in event.items() if k != config.sequence_column}
                )
                previous = self.execute(
                    "SELECT revision,event_hash FROM feed_records WHERE "
                    "consumer=? AND entity_key=?",
                    (config.consumer, key),
                ).fetchone()
                if previous and revision < previous[0]:
                    counts["stale"] += 1
                elif previous and revision == previous[0]:
                    if previous[1] != content_hash:
                        raise IncrementalError("conflicting content for the same entity revision")
                    counts["duplicates"] += 1
                else:
                    self.execute(
                        "INSERT INTO feed_records VALUES (?,?,?,?,?,?) ON CONFLICT "
                        "(consumer,entity_key) DO UPDATE SET revision=excluded.revision, "
                        "event_hash=excluded.event_hash, deleted=excluded.deleted, "
                        "payload=excluded.payload",
                        (
                            config.consumer,
                            key,
                            revision,
                            content_hash,
                            int(operation == "delete"),
                            _json(event),
                        ),
                    )
                    counts["applied"] += 1
                self.execute(
                    "INSERT INTO feed_receipts VALUES (?,?,?)",
                    (config.consumer, index, _hash(event)),
                )
            sequence = expected + len(rows)
            last_time = rows[-1][config.event_time_column].isoformat() if rows else current[3]
            self.execute(
                "UPDATE feed_checkpoint SET sequence=?,event_time=?,poll_time=? WHERE consumer=?",
                (sequence, last_time, now.isoformat(), config.consumer),
            )
            self.connection.commit()
            return counts
        except IncrementalError as error:
            self.connection.rollback()
            if not isinstance(error, StateError):
                sequence = event[config.sequence_column] if event else expected + 1
                self.quarantine(config.consumer, sequence, type(error).__name__, event)
            raise
        except Exception:
            self.connection.rollback()
            raise StateError("consumer state transaction failed") from None
        except BaseException:
            # Includes termination/fault injection before COMMIT; no partial acknowledgement.
            self.connection.rollback()
            raise


class IncrementalConsumer:
    def __init__(self, client: DataClient, store: StateStore, config: IncrementalConfig) -> None:
        self.client, self.store, self.config = client, store, config
        changes, frontier = (
            client.describe(config.dataset),
            client.describe(config.frontier_dataset),
        )
        controls = {
            config.sequence_column: "int64",
            config.revision_column: "int64",
            config.operation_column: "string",
            config.event_time_column: "timestamp",
        }
        boundaries = {
            "complete_through": "int64",
            "first_sequence": "int64",
            "epoch": "string",
            "published_at": "timestamp",
        }
        for dataset, required in ((changes, controls), (frontier, boundaries)):
            if any(
                name not in dataset.columns
                or dataset.columns[name].dtype != kind
                or dataset.columns[name].nullable
                for name, kind in required.items()
            ):
                raise ConfigurationError("incremental source control schema is invalid")
        if config.availability_time_column:
            column = changes.columns.get(config.availability_time_column)
            if column is None or column.dtype != "timestamp" or column.nullable:
                raise ConfigurationError(
                    "publication availability needs a non-null timestamp column"
                )
        if changes.source != frontier.source or any(
            key not in changes.columns or changes.columns[key].nullable
            for key in config.key_columns
        ):
            raise ConfigurationError("change log/frontier must share a source and non-null keys")
        source = client.config.sources[changes.source]
        identity = source.model_dump(include={"plugin", "path", "host", "port", "database"})
        self.fingerprint = _hash(
            {
                "changes": changes.model_dump(),
                "frontier": frontier.model_dump(),
                "identity": identity,
                "controls": controls,
                "roles": config.model_dump(
                    include={
                        "sequence_column",
                        "revision_column",
                        "operation_column",
                        "event_time_column",
                        "availability_time_column",
                        "key_columns",
                        "dataset",
                        "frontier_dataset",
                    },
                    exclude_none=True,
                ),
            }
        )
        if config.initialize:
            store.initialize()

    def _range(self, start: int, end: int) -> list[dict[str, Any]]:
        config = self.config
        table, _ = self.client.read(
            Query(
                dataset=config.dataset,
                order_by=(config.sequence_column,),
                filters=(
                    Filter(column=config.sequence_column, op="ge", value=start),
                    Filter(column=config.sequence_column, op="le", value=end),
                ),
                max_rows=max(1, end - start + 1),
                batch_size=config.batch_rows,
                timeout_seconds=config.timeout_seconds,
                required_capabilities=frozenset({"transaction_snapshot", "ordering", "filters"}),
            )
        )
        rows = table.to_pylist()
        if [row[config.sequence_column] for row in rows] != list(range(start, end + 1)):
            self.store.quarantine(config.consumer, start, "sequence_gap")
            raise GapError("sealed change-log range is incomplete")
        return rows

    def poll_once(self, now: datetime | None = None) -> dict[str, Any]:
        config = self.config
        started = time.monotonic()
        now = now or datetime.now(UTC)
        if now.tzinfo is None or now.utcoffset() is None:
            raise ConfigurationError("poll clock requires an aware timestamp")
        frontier, _ = self.client.read(
            Query(
                dataset=config.frontier_dataset, max_rows=1, timeout_seconds=config.timeout_seconds
            )
        )
        if frontier.num_rows != 1:
            raise IncrementalError("source requires exactly one published frontier")
        boundary = frontier.to_pylist()[0]
        high, first, epoch = (
            boundary["complete_through"],
            boundary["first_sequence"],
            boundary["epoch"],
        )
        age = (now - boundary["published_at"]).total_seconds()
        if (
            first < 1
            or high < first - 1
            or not epoch
            or not (-config.max_future_seconds <= age <= config.max_frontier_age_seconds)
        ):
            raise IncrementalError("source frontier is invalid or stale")
        previous = self.store.checkpoint(config.consumer)
        checkpoint = previous[2] if previous else 0
        if previous and previous[:2] != (self.fingerprint, epoch):
            raise StateError("source epoch/mapping changed; reviewed recovery is required")
        if checkpoint > high or checkpoint + 1 < first:
            self.store.quarantine(config.consumer, checkpoint + 1, "retention_or_frontier_gap")
            raise GapError("source frontier regressed or required history has expired")
        try:
            low = max(first, checkpoint - config.reconcile_rows + 1)
            if low <= checkpoint:
                recent = self._range(low, checkpoint)
                receipts = self.store.receipts(config.consumer, low, checkpoint)
                for row in recent:
                    sequence = row[config.sequence_column]
                    if receipts.get(sequence) != _hash(row):
                        self.store.quarantine(config.consumer, sequence, "mutated_history", row)
                        raise IncrementalError("sealed history changed; corrections must append")
            end = min(high, checkpoint + config.batch_rows)
            rows = self._range(checkpoint + 1, end) if end > checkpoint else []
            pending = (
                self._range(end + 1, end + 1)
                if config.availability_time_column and end < high
                else []
            )
            counts = self.store.apply(config, self.fingerprint, epoch, checkpoint, rows, now)
        except (ResultError, QueryError):
            self.store.quarantine(config.consumer, checkpoint + 1, "invalid_source_schema")
            raise
        last_event = (
            rows[-1][config.event_time_column]
            if rows
            else (datetime.fromisoformat(previous[3]) if previous and previous[3] else None)
        )
        # Availability is a source-owned commit timestamp, never inferred from event time.
        lag, pending_age = None, None
        if config.availability_time_column:
            committed_at = now + timedelta(seconds=time.monotonic() - started)
            stamps = [row[config.availability_time_column] for row in rows]
            pending_stamps = [row[config.availability_time_column] for row in pending]
            if (
                all(stamp <= committed_at for stamp in [*stamps, *pending_stamps])
                and boundary["published_at"] <= committed_at
            ):
                lag = max([(committed_at - stamp).total_seconds() for stamp in stamps], default=0)
                pending_age = (
                    (committed_at - pending_stamps[0]).total_seconds() if pending_stamps else 0
                )
        return {
            "publication_lag_seconds": lag,
            "pending_age_seconds": pending_age,
            "consumer": config.consumer,
            "checkpoint": end,
            "frontier": high,
            "backlog_rows": high - end,
            "rows": len(rows),
            **counts,
            "frontier_age_seconds": max(0, age),
            "duration_seconds": round(time.monotonic() - started, 6),
            "event_lag_seconds": max(0, (now - last_event).total_seconds())
            if last_event is not None
            else None,
        }
