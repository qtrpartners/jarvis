"""Portable queries with bounded, explicitly closed database streams."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import ExitStack, contextmanager, suppress
from datetime import UTC, date, datetime, timedelta
from datetime import time as daytime
from typing import Any

import pyarrow as pa
from pydantic import ValidationError

from jobs.common.data_access import deadline
from jobs.common.data_access.adapters import Adapter, PostgreSQLAdapter, SQLiteAdapter
from jobs.common.data_access.contracts import (
    ContractError,
    ContractValidator,
    QuarantineConfig,
    quarantine,
    track_read,
)
from jobs.common.data_access.models import (
    AccessConfig,
    CapabilityError,
    ConfigurationError,
    ConnectionError,
    DataAccessError,
    Dataset,
    Filter,
    Query,
    QueryCancelled,
    QueryError,
    QueryTimeout,
    ReadCleanupError,
    ResultError,
    Source,
)
from jobs.common.data_access.values import normalize, wire_value


def _quote(name: str) -> str:
    # All identifiers are validated by the configuration/query models.
    return '"' + name + '"'


def compile_query(
    query: Query,
    dataset: Dataset,
    adapter: Adapter,
    snapshot_id: str | None = None,
) -> tuple[str, list[Any], tuple[str, ...], tuple[str, ...]]:
    """Compile only the portable subset; values always use driver parameters."""
    selected = query.columns or tuple(dataset.columns)
    order = tuple(dict.fromkeys((*query.order_by, *dataset.order_by)))
    contract_columns = tuple(dataset.contract.columns) if dataset.contract else ()
    fetched = tuple(dict.fromkeys((*selected, *order, *contract_columns)))
    if query.partition is not None:
        if dataset.contract is None:
            raise CapabilityError("partition validation requires a registered contract")
        if (
            query.descending
            or query.filters
            or query.symbols
            or query.start is not None
            or query.end is not None
            or (query.order_by and query.order_by != dataset.contract.order_by)
        ):
            raise QueryError("a partition validation cannot filter or reorder its contents")
    if len(set(selected)) != len(selected) or any(c not in dataset.columns for c in fetched):
        raise QueryError("unknown or duplicate query columns")

    def expression(name: str) -> str:
        return adapter.expression(_quote(dataset.columns[name].physical), dataset.columns[name])

    conditions: list[str] = []
    parameters: list[Any] = []

    def predicate(name: str, op: str, value: Any) -> None:
        if name not in dataset.columns:
            raise QueryError("filter refers to an unknown column")
        expr = expression(name)
        if op in {"is_null", "not_null"}:
            if value is not None:
                raise QueryError("null filters cannot include a value")
            conditions.append(expr + (" IS NULL" if op == "is_null" else " IS NOT NULL"))
            return
        values = value if op == "in" else (value,)
        if not isinstance(values, tuple) or not 1 <= len(values) <= 1000:
            raise QueryError("in filters require 1–1000 values")
        for item in values:
            if item is None or isinstance(item, tuple):
                raise QueryError("use an explicit null filter")
            try:
                parameters.append(wire_value(normalize(item, dataset.columns[name])))
            except ResultError:
                raise QueryError("filter value does not match the declared column type") from None
        if op == "in":
            conditions.append(expr + " IN (" + ",".join([adapter.placeholder] * len(values)) + ")")
        else:
            operator = {"eq": "=", "ne": "<>", "lt": "<", "le": "<=", "gt": ">", "ge": ">="}[op]
            conditions.append(f"{expr} {operator} {adapter.placeholder}")

    if query.partition is not None and dataset.contract:
        column = dataset.contract.partition_column
        if dataset.columns[column].dtype == "date":
            predicate(column, "eq", query.partition)
        else:
            start = datetime.combine(query.partition, daytime.min, tzinfo=UTC)
            predicate(column, "ge", start)
            predicate(column, "lt", start + timedelta(days=1))
        if snapshot_id is not None:
            predicate(dataset.contract.snapshot_column, "eq", snapshot_id)

    for condition in query.filters:
        predicate(condition.column, condition.op, condition.value)
    if query.symbols:
        if dataset.symbol_column is None:
            raise CapabilityError("dataset has no symbol mapping")
        predicate(dataset.symbol_column, "in", query.symbols)
    for op, value in (("ge", query.start), ("lt", query.end)):
        if value is not None:
            if dataset.time_column is None:
                raise CapabilityError("dataset has no time mapping")
            expected = "timestamp" if isinstance(value, datetime) else "date"
            if dataset.columns[dataset.time_column].dtype != expected:
                raise QueryError("range type must match the mapped time column")
            predicate(dataset.time_column, op, value)
    table = adapter.table(dataset)
    projection = ",".join(f"{expression(c)} AS {_quote(c)}" for c in fetched)
    sql = f"SELECT {projection} FROM {table}"
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    # Preserve NULLS LAST even when the physical schema disagrees with the
    # mapping. Native syntax lets matching indexes satisfy the order without
    # assuming non-nullability or suppressing validation. Older/custom adapters
    # keep the original portable expression unless they advertise support.
    # The declared key must uniquely order a result; duplicates still fail.
    direction = "DESC" if query.descending else "ASC"
    if "native_nulls_last" in adapter.capabilities:
        terms = (f"{expression(c)} {direction} NULLS LAST" for c in order)
    else:
        terms = (f"({expression(c)} IS NULL) ASC,{expression(c)} {direction}" for c in order)
    sql += " ORDER BY " + ",".join(terms)
    sql += f" LIMIT {adapter.placeholder}"
    parameters.append(query.max_rows + 1)
    return sql, parameters, selected, fetched


class BatchStream:
    """An attended scan; use only inside ``with client.scan(query)``."""

    def __init__(
        self,
        connection: Any,
        cursor: Any,
        adapter: Adapter,
        query: Query,
        dataset: Dataset,
        selected: tuple[str, ...],
        fetched: tuple[str, ...],
        metadata: dict[str, Any],
        on_failure: Callable[[ContractError], None],
    ) -> None:
        self.schema = dataset.arrow_schema(selected)
        self.metadata = metadata
        self._connection = connection
        self._cursor = cursor
        self._adapter = adapter
        self._query = query
        self._dataset = dataset
        self._selected = selected
        self._fetched = fetched
        self._closed = False
        self._cancelled = False
        self._rows = 0
        self.validator = (
            ContractValidator(dataset.contract, query, datetime.now(UTC))
            if dataset.contract
            else None
        )
        self._on_failure = on_failure
        self._failed = False
        self._last_key: tuple[Any, ...] | None = None
        self._started = time.monotonic()
        self._deadline = deadline.current() or deadline.Deadline(query.timeout_seconds)
        self._observed_deadline = False

    def cancel(self) -> None:
        self._cancelled = True
        self._observed_deadline = True
        self._deadline.cancelled.set()

    def check(self) -> None:
        if self._closed or self._failed:
            raise QueryError("database scan is closed or rejected")
        try:
            self._deadline.check()
        except (QueryTimeout, QueryCancelled):
            self._observed_deadline = True
            self.metadata["completed"] = False
            raise
        if self._cancelled:
            raise QueryCancelled("database scan was cancelled")

    def close(self) -> None:
        self._closed = True
        # Even a consumer that exits early or raises releases its read transaction.
        with self._deadline.cleanup():
            with suppress(Exception):
                self._cursor.close()
            with suppress(Exception):
                self._connection.rollback()
            deadline.close(self._connection)
        self.metadata["rows"] = self._rows
        self.metadata["elapsed_seconds"] = round(time.monotonic() - self._started, 6)

    def __iter__(self) -> Iterator[pa.RecordBatch]:
        try:
            yield from self._batches()
        except ResultError as error:
            if self.validator and not self._failed:
                violation = (
                    error if isinstance(error, ContractError) else ContractError("schema_mismatch")
                )
                self._failed = True
                self.metadata["contract_validation"] = {
                    "verified": False,
                    "error_code": violation.code,
                }
                self._on_failure(violation)
                raise violation from None
            raise

    def _batches(self) -> Iterator[pa.RecordBatch]:
        while True:
            self.check()
            try:
                with self._deadline.operation("fetch"):
                    rows = self._cursor.fetchmany(self._query.batch_size)
            except Exception as error:
                self.check()
                if self.validator and self._adapter.data_error(error):
                    raise ContractError("schema_mismatch") from None
                raise ConnectionError("database result retrieval failed") from None
            self.check()
            if not rows:
                if self.validator:
                    self.metadata["contract_validation"] = self.validator.finish()
                    if self.validator.publication:
                        self.metadata["replayable_snapshot"] = True
                        self.metadata["snapshot_id"] = self.validator.publication.snapshot_id
                self.metadata["completed"] = True
                return
            self._rows += len(rows)
            if self._rows > self._query.max_rows:
                if self.validator and self.validator.publication:
                    raise ContractError("partition_incomplete")
                raise QueryError("result exceeds max_rows; narrow the query")
            normalized = []
            order = tuple(dict.fromkeys((*self._query.order_by, *self._dataset.order_by)))
            for row in rows:
                self.check()
                if len(row) != len(self._fetched):
                    raise ResultError("result width does not match the requested schema")
                record = {
                    name: normalize(value, self._dataset.columns[name])
                    for name, value in zip(self._fetched, row, strict=True)
                }
                key = tuple(record[c] for c in order)
                if key == self._last_key:
                    if self.validator:
                        raise ContractError("duplicate_key", {"columns": list(order)})
                    raise ResultError("dataset order key is not unique")
                self._last_key = key
                if self.validator:
                    self.validator.observe(record)
                normalized.append(record)
            try:
                batch = pa.RecordBatch.from_pylist(normalized, schema=self.schema)
            except (pa.ArrowException, OverflowError):
                raise ResultError("result cannot be represented by the declared schema") from None
            self.check()
            yield batch


class DataClient:
    """Explicit plugin registry and immutable per-client configuration.

    Each scan owns a fresh read-only connection (no idle credential-bearing pool).
    At most ``max_connections`` scans may be open on this client at once. Drivers
    must not be registered from an untrusted config/import path.
    """

    def __init__(
        self,
        config: AccessConfig,
        *,
        env: Mapping[str, str] | None = None,
        plugins: Mapping[str, Callable[[], Adapter]] | None = None,
        max_connections: int = 4,
    ) -> None:
        if not 1 <= max_connections <= 32:
            raise ConfigurationError("max_connections must be 1–32")
        self.config = AccessConfig.model_validate_json(config.model_dump_json())
        self._env = dict(os.environ if env is None else env)
        from jobs.common.analysis import AnalysisDenied, AnalysisPolicy, Governance, active

        self._governance = None
        if active(self._env):
            policy = AnalysisPolicy.from_env(self._env)
            if plugins or policy.data != self.config:
                raise AnalysisDenied("analysis requires the exact approved database profiles")
            self._governance = Governance(policy, self._env)
        if self._env.get("RP_ENV") == "prod" and any(d.contract for d in config.datasets.values()):
            try:
                QuarantineConfig.model_validate_json(self._env.get("RP_DATA_QUARANTINE_CONFIG", ""))
            except ValidationError:
                raise ConfigurationError(
                    "production contracts require a valid quarantine profile"
                ) from None
        self._plugins: dict[str, Callable[[], Adapter]] = {
            "sqlite": SQLiteAdapter,
            "postgresql": PostgreSQLAdapter,
        }
        if plugins:
            self._plugins.update(plugins)
        self._slots = threading.BoundedSemaphore(max_connections)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> DataClient:
        environment = os.environ if env is None else env
        from jobs.common.analysis import AnalysisPolicy, active

        if active(environment):
            return cls(AnalysisPolicy.from_env(environment).data, env=environment)
        raw = environment.get("RP_DATA_ACCESS_CONFIG", "")
        if not raw or len(raw) > 262144:
            raise ConfigurationError("RP_DATA_ACCESS_CONFIG must contain a bounded JSON mapping")
        try:
            config = AccessConfig.model_validate_json(raw)
        except ValidationError:
            raise ConfigurationError("invalid data-access configuration") from None
        return cls(config, env=environment)

    def datasets(self) -> tuple[str, ...]:
        if self._governance and self._governance.policy.governance is not None:
            from jobs.common.research.governance import Controls

            with Controls(self._governance.policy, self._env) as controls:
                return controls.visible_datasets()
        return tuple(
            sorted(self._governance.policy.grants if self._governance else self.config.datasets)
        )

    def describe(self, name: str) -> Dataset:
        if self._governance and name not in self._governance.policy.grants:
            from jobs.common.analysis import AnalysisDenied

            raise AnalysisDenied("dataset is not granted by analysis policy")
        if self._governance and self._governance.policy.governance is not None:
            from jobs.common.research.governance import Controls

            with Controls(self._governance.policy, self._env) as controls:
                controls.rule(name)
        try:
            return self.config.datasets[name].model_copy(deep=True)
        except KeyError:
            raise QueryError("unknown logical dataset") from None

    def _adapter(self, source: Source) -> Adapter:
        try:
            adapter = self._plugins[source.plugin]()
        except KeyError:
            raise ConfigurationError("data-access plugin is not registered") from None
        if adapter.api_version != 1:
            raise CapabilityError("data-access plugin API version is unsupported")
        if deadline.current() is not None and "end_to_end_deadline" not in adapter.capabilities:
            raise CapabilityError("data-access plugin has not qualified end-to-end read deadlines")
        return adapter

    def capabilities(self, name: str) -> frozenset[str]:
        dataset = self.describe(name)
        capabilities = self._adapter(self.config.sources[dataset.source]).capabilities
        return (
            capabilities | {"partition_validation", "snapshot", "as_of"}
            if dataset.contract
            else capabilities
        )

    def _connect(self, adapter: Adapter, source: Source) -> Any:
        deadline.check()
        if self._governance is not None:
            self._governance.approve_source(source)
        for attempt in range(source.connect_attempts):
            try:
                deadline.check()
                connection = adapter.connect(source, self._env)
                try:
                    deadline.check()
                    if self._governance is not None:
                        self._governance.verify_source(source, connection)
                except Exception:
                    deadline.close(connection)
                    raise
                return connection
            except (ConfigurationError, QueryTimeout, QueryCancelled, ReadCleanupError):
                raise
            except Exception as exc:
                if attempt + 1 == source.connect_attempts or not adapter.retryable(exc):
                    break
                if (budget := deadline.current()) is not None:
                    with budget.operation("retry"):
                        budget.sleep(0.1 * (attempt + 1))
                else:
                    time.sleep(0.1 * (attempt + 1))
        raise ConnectionError("database connection failed; check the approved profile") from None

    @contextmanager
    def scan(
        self,
        query: Query,
        *,
        export_scope: dict[str, str] | None = None,
        cancel_event: threading.Event | None = None,
    ) -> Iterator[BatchStream]:
        with deadline.scope(query.timeout_seconds, cancel_event) as budget:
            stack = ExitStack()
            stream = None
            try:
                try:
                    stream = stack.enter_context(
                        self._authorized_scan(query, export_scope=export_scope)
                    )
                    yield stream
                    if stream._observed_deadline:
                        # An explicit scan caller may catch the error or cancel
                        # and leave its context. Preserve abandoned semantics;
                        # read() still propagates iterator failures to callers.
                        budget.acknowledged = True
                        stream.metadata["completed"] = False
                    else:
                        budget.check()
                except BaseException:
                    if stream is not None:
                        stream.metadata["completed"] = False
                    with budget.cleanup():
                        stack.__exit__(*sys.exc_info())
                    raise
                else:
                    with budget.cleanup():
                        stack.close()
                if not budget.acknowledged:
                    budget.check(final=True)
            except BaseException:
                if stream is not None:
                    stream.metadata["completed"] = False
                raise
            finally:
                if stream is not None:
                    stream.metadata.update(budget.metrics())

    @contextmanager
    def _authorized_scan(
        self, query: Query, *, export_scope: dict[str, str] | None = None
    ) -> Iterator[BatchStream]:
        if self._governance is None:
            if export_scope is not None:
                from jobs.common.analysis import AnalysisDenied

                raise AnalysisDenied("research exports require individual governance")
            with self._scan(query) as plain_stream:
                yield plain_stream
            return
        with self._governance.query(query, export_scope=export_scope) as evidence:
            if self.config != self._governance.policy.data:
                from jobs.common.analysis import AnalysisDenied

                raise AnalysisDenied("analysis profile changed after approval")
            stream = None
            try:
                with self._scan(query) as stream:
                    stream.metadata["analysis"] = {
                        "attempt_id": evidence["analysis_attempt_id"],
                        "policy_hash": self._governance.policy.digest,
                        "principal": self._governance.policy.principal,
                        "project": self._governance.policy.project,
                        "environment": self._governance.policy.environment,
                    }
                    yield stream
            finally:
                if stream is not None:
                    evidence.update(stream.metadata)

    @contextmanager
    def _scan(self, query: Query) -> Iterator[BatchStream]:
        attempt = {
            "schema_version": 1,
            "dataset": query.dataset,
            "completed": False,
            "contract_validation": {"verified": False, "scope": "attempt"},
        }
        track_read(attempt)
        dataset = self.describe(query.dataset)
        source = self.config.sources[dataset.source]
        adapter = self._adapter(source)
        required = query.required_capabilities
        if (query.as_of is not None or query.snapshot is not None) and (
            query.partition is None or dataset.contract is None
        ):
            raise CapabilityError("historical selection requires a contracted snapshot partition")
        if (
            self._env.get("RP_ENV") == "prod"
            and dataset.kind != "operational"
            and dataset.contract is None
        ):
            raise ConfigurationError("production data requires a registered contract")
        if not required <= self.capabilities(query.dataset):
            raise CapabilityError("source cannot satisfy required query capabilities")
        sql, parameters, selected, fetched = compile_query(query, dataset, adapter)
        if not self._slots.acquire(blocking=False):
            raise ConnectionError("data-access connection limit reached")
        connection = None
        stream = None
        cursor = None
        try:
            connection = self._connect(adapter, source)
            cursor = adapter.cursor(connection)
            metadata = {
                "schema_version": 1,
                "source": dataset.source,
                "database_identity": hashlib.sha256(
                    json.dumps(
                        source.model_dump(include={"plugin", "path", "host", "port", "database"}),
                        sort_keys=True,
                    ).encode()
                ).hexdigest(),
                "configuration_fingerprint": self._env.get("RP_CONFIG_FINGERPRINT"),
                "table_view": ".".join(filter(None, (dataset.namespace, dataset.table))),
                "query_schema_version": 1,
                "contract_validation": {"verified": False, "scope": "pending"},
                "plugin": source.plugin,
                "dataset": query.dataset,
                "mapping_revision": dataset.revision,
                "query_hash": hashlib.sha256(query.model_dump_json().encode()).hexdigest(),
                "mapping_hash": hashlib.sha256(dataset.model_dump_json().encode()).hexdigest(),
                "consistency": "transaction_snapshot",
                "completed": False,
                "replayable_snapshot": False,
                "timezone": "UTC",
                "calendar": dataset.calendar,
                "schema": json.loads(dataset.model_dump_json())["columns"],
                "started_at": datetime.now(UTC).isoformat(),
            }

            attempt.update(metadata)
            metadata = attempt

            def reject(error: ContractError) -> None:
                quarantine(
                    error,
                    self._env,
                    {
                        "dataset": query.dataset,
                        "contract_id": dataset.contract.contract_id if dataset.contract else None,
                        "contract_version": dataset.contract.version if dataset.contract else None,
                        "source": dataset.source,
                        "database_identity": metadata["database_identity"],
                        "configuration_fingerprint": metadata["configuration_fingerprint"],
                        "table_view": metadata["table_view"],
                        "mapping_revision": dataset.revision,
                        "mapping_hash": metadata["mapping_hash"],
                        "query_hash": metadata["query_hash"],
                        "partition": query.partition,
                        "publication": stream.validator.publication.model_dump(mode="json")
                        if stream and stream.validator and stream.validator.publication
                        else None,
                    },
                )

            stream = BatchStream(
                connection, cursor, adapter, query, dataset, selected, fetched, metadata, reject
            )
            try:
                budget = deadline.current()
                assert budget is not None
                with budget.operation("query"):
                    adapter.begin(connection, budget.remaining())
                    if query.partition is not None and stream.validator:
                        assert dataset.contract is not None
                        try:
                            publication = self._publication(connection, adapter, query, dataset)
                            bound = stream.validator.bind(publication)
                            sql, parameters, _, _ = compile_query(
                                query, dataset, adapter, bound.snapshot_id
                            )
                            metadata["manifest_mapping_revision"] = self.config.datasets[
                                dataset.contract.manifest_dataset
                            ].revision
                        except ContractError as error:
                            stream._failed = True
                            reject(error)
                            raise
                    cursor.execute(sql, parameters)
            except Exception as exc:
                if isinstance(exc, ContractError):
                    raise
                stream.check()
                if isinstance(exc, DataAccessError):
                    raise
                if stream.validator and adapter.data_error(exc):
                    violation = ContractError("schema_mismatch")
                    stream._failed = True
                    reject(violation)
                    raise violation from None
                raise QueryError("database query execution failed") from None
            stream.check()
            yield stream
        finally:
            try:
                if stream:
                    stream.close()
                else:
                    with deadline.cleanup():
                        if cursor:
                            with suppress(Exception):
                                cursor.close()
                        if connection:
                            deadline.close(connection)
            finally:
                budget = deadline.current()
                if budget is not None:
                    attempt.update(budget.metrics())
                if budget is None or not budget.cleanup_unresolved:
                    self._slots.release()

    def read(
        self, query: Query, *, cancel_event: threading.Event | None = None
    ) -> tuple[pa.Table, dict[str, Any]]:
        """Bounded convenience read; large consumers should iterate ``scan``."""
        with self.scan(query, cancel_event=cancel_event) as stream:
            batches = list(stream)
            table = pa.Table.from_batches(batches, schema=stream.schema)
            metadata = stream.metadata
        return table, metadata

    def _publication(
        self, connection: Any, adapter: Adapter, query: Query, dataset: Dataset
    ) -> dict[str, Any]:
        assert dataset.contract is not None
        manifest = self.config.datasets[dataset.contract.manifest_dataset]
        filters = [
            Filter(column="dataset", value=query.dataset),
            Filter(column="contract_id", value=dataset.contract.contract_id),
            Filter(column="contract_version", value=dataset.contract.version),
            Filter(column="partition", value=query.partition),
        ]
        if query.snapshot:
            filters.append(Filter(column="snapshot_id", value=query.snapshot))
        elif query.as_of is None:
            filters.append(Filter(column="is_current", value=True))
        if query.as_of is not None:
            filters.append(Filter(column="published_at", op="le", value=query.as_of))
        request = Query(
            dataset=dataset.contract.manifest_dataset,
            filters=tuple(filters),
            order_by=("published_at",) if query.as_of else (),
            descending=query.as_of is not None,
            max_rows=1,
        )
        sql, parameters, _, fetched = compile_query(request, manifest, adapter)
        cursor = adapter.cursor(connection)
        try:
            cursor.execute(sql, parameters)
            rows = cursor.fetchmany(2)
            if not rows or (len(rows) != 1 and (query.as_of is None or query.snapshot is not None)):
                raise ContractError("missing_or_ambiguous_publication")
            decoded = [
                {
                    name: normalize(value, manifest.columns[name])
                    for name, value in zip(fetched, row, strict=True)
                }
                for row in rows
            ]
            if len(decoded) > 1 and decoded[0]["published_at"] == decoded[1]["published_at"]:
                raise ContractError("ambiguous_publication_time")
            return decoded[0]
        except ResultError as error:
            if isinstance(error, ContractError):
                raise
            raise ContractError("invalid_publication_manifest") from None
        finally:
            with suppress(Exception):
                cursor.close()

    def read_partition(
        self,
        dataset: str,
        partition: date,
        *,
        snapshot: str | None = None,
        columns: tuple[str, ...] = (),
        as_of: datetime | None = None,
        max_rows: int | None = None,
        timeout_seconds: float | None = None,
        cancel_event: threading.Event | None = None,
    ) -> tuple[pa.Table, dict[str, Any]]:
        timeout = self._read_timeout(
            dataset, timeout_seconds if timeout_seconds is not None else 30
        )
        with deadline.scope(timeout, cancel_event) as budget:
            table, metadata = self._read_partition(
                dataset,
                partition,
                snapshot=snapshot,
                columns=columns,
                as_of=as_of,
                max_rows=max_rows,
                timeout_seconds=timeout_seconds,
            )
            budget.check(final=True)
            metrics = budget.metrics()
            metrics["cleanup_elapsed_seconds"] += metadata.get("cleanup_elapsed_seconds", 0)
            metrics["query_elapsed_seconds"] = metadata.get("query_elapsed_seconds", 0)
            metrics["phase_elapsed_seconds"] = metadata.get("phase_elapsed_seconds", {})
            metadata.update(metrics)
            return table, metadata

    def _read_timeout(self, dataset: str, timeout: float) -> float:
        if self._governance and dataset in self._governance.policy.grants:
            return min(timeout, self._governance.policy.grants[dataset].timeout_seconds)
        return timeout

    def _read_partition(
        self,
        dataset: str,
        partition: date,
        *,
        snapshot: str | None = None,
        columns: tuple[str, ...] = (),
        as_of: datetime | None = None,
        max_rows: int | None = None,
        timeout_seconds: float | None = None,
    ) -> tuple[pa.Table, dict[str, Any]]:
        if self._governance and dataset not in self._governance.policy.grants:
            # Route denied read requests through the same audit boundary.
            return self.read(Query(dataset=dataset, partition=partition, max_rows=1))
        contract = self.describe(dataset).contract
        if contract is None:
            raise ConfigurationError("publication reads require a data contract")
        row_limit = contract.max_rows if max_rows is None else max_rows
        timeout = 30 if timeout_seconds is None else timeout_seconds
        if self._governance:
            grant = self._governance.policy.grants[dataset]
            if max_rows is None:
                row_limit = min(row_limit, grant.max_rows)
            if timeout_seconds is None:
                timeout = min(timeout, grant.timeout_seconds)
        return self.read(
            Query(
                dataset=dataset,
                partition=partition,
                snapshot=snapshot,
                columns=columns,
                as_of=as_of,
                max_rows=row_limit,
                timeout_seconds=timeout,
            )
        )

    def publications(
        self,
        dataset: str,
        start: date,
        end: date,
        *,
        timeout_seconds: float = 30,
        cancel_event: threading.Event | None = None,
    ) -> list[dict[str, Any]]:
        timeout = self._read_timeout(dataset, timeout_seconds)
        with deadline.scope(timeout, cancel_event):
            return self._publications(dataset, start, end, timeout)

    def _publications(
        self, dataset: str, start: date, end: date, timeout: float
    ) -> list[dict[str, Any]]:
        """Bounded metadata discovery for a granted dataset; never returns market rows."""
        mapping = self.describe(dataset)
        if not mapping.contract or not 1 <= (end - start).days <= 3660:
            raise QueryError("snapshot discovery needs a contracted calendar window")
        manifest = self.config.datasets[mapping.contract.manifest_dataset]
        source = self.config.sources[mapping.source]
        adapter = self._adapter(source)
        limit = 1000
        if self._governance:
            grant = self._governance.policy.grants[dataset]
            limit, timeout = min(limit, grant.max_rows), min(timeout, grant.timeout_seconds)
        request = Query(
            dataset=mapping.contract.manifest_dataset,
            filters=(
                Filter(column="dataset", value=dataset),
                Filter(column="partition", op="ge", value=start),
                Filter(column="partition", op="lt", value=end),
                Filter(column="status", value="complete"),
            ),
            order_by=("published_at",),
            descending=True,
            max_rows=limit,
            timeout_seconds=timeout,
        )
        sql, parameters, _, fetched = compile_query(request, manifest, adapter)

        def collect() -> list[dict[str, Any]]:
            connection = self._connect(adapter, source)
            cursor = None
            try:
                adapter.begin(connection, timeout)
                cursor = adapter.cursor(connection)
                cursor.execute(sql, parameters)
                rows = cursor.fetchmany(limit + 1)
                if len(rows) > limit:
                    raise QueryError("snapshot catalog exceeds the discovery ceiling")
                result = []
                for row in rows:
                    deadline.check()
                    result.append(
                        {
                            name: normalize(value, manifest.columns[name])
                            for name, value in zip(fetched, row, strict=True)
                        }
                    )
                deadline.check()
                return result
            finally:
                with deadline.cleanup():
                    if cursor:
                        with suppress(Exception):
                            cursor.close()
                    with suppress(Exception):
                        connection.rollback()
                    deadline.close(connection)

        if not self._governance:
            return collect()
        with deadline.finalizing(
            self._governance.query(
                Query(dataset=dataset, max_rows=limit, timeout_seconds=timeout), metadata=True
            )
        ) as evidence:
            rows = collect()
            evidence.update(completed=True, rows=len(rows))
            return rows

    def read_window(
        self,
        dataset: str,
        start: date,
        end: date,
        *,
        max_rows: int = 1_000_000,
        timeout_seconds: float = 30,
        cancel_event: threading.Event | None = None,
    ) -> tuple[pa.Table, dict[str, Any]]:
        with deadline.scope(self._read_timeout(dataset, timeout_seconds), cancel_event) as budget:
            table, metadata = self._read_window(dataset, start, end, max_rows=max_rows)
            budget.check(final=True)
            metrics = budget.metrics()
            phases = metrics["phase_elapsed_seconds"]
            for partition in metadata["partitions"]:
                for key in ("query_elapsed_seconds", "cleanup_elapsed_seconds"):
                    metrics[key] += partition[key]
                for phase, elapsed in partition["phase_elapsed_seconds"].items():
                    phases[phase] = phases.get(phase, 0) + elapsed
            metadata.update(metrics)
            return table, metadata

    def _read_window(
        self, dataset: str, start: date, end: date, *, max_rows: int = 1_000_000
    ) -> tuple[pa.Table, dict[str, Any]]:
        attempt = {
            "schema_version": 1,
            "dataset": dataset,
            "completed": False,
            "contract_validation": {"verified": False, "scope": "window"},
        }
        track_read(attempt)
        days = (end - start).days
        if not 1 <= days <= 3660 or not 1 <= max_rows <= 10_000_000:
            raise QueryError("window requires 1–3660 calendar partitions and a bounded row limit")
        if self._governance and dataset in self._governance.policy.grants:
            max_rows = min(max_rows, self._governance.policy.grants[dataset].max_rows)
        tables, evidence = [], []
        count = 0
        for offset in range(days):
            deadline.check()
            table, metadata = self.read_partition(dataset, start + timedelta(days=offset))
            count += table.num_rows
            if count > max_rows:
                raise QueryError("window exceeds its aggregate row limit")
            tables.append(table)
            evidence.append(metadata)
        table = pa.concat_tables(tables)
        deadline.check()
        attempt.update(
            {
                "rows": count,
                "partition_count": days,
                "completed": True,
                "contract_validation": {"verified": True, "scope": "window"},
            }
        )
        return table, {**attempt, "partitions": evidence}
