"""Version-one portable requests, mappings, and connection profiles."""

from __future__ import annotations

import math
from datetime import UTC, date, datetime
from typing import Annotated, Literal

import pyarrow as pa
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Name = Annotated[str, Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")]
DataType = Literal["string", "int64", "float64", "bool", "date", "timestamp"]
Scalar = str | int | float | bool | date | datetime


class DataAccessError(RuntimeError):
    """Safe public error; never includes a driver message, query value, or credential."""


class ConfigurationError(DataAccessError):
    pass


class QueryError(DataAccessError):
    pass


class CapabilityError(QueryError):
    pass


class ConnectionError(DataAccessError):
    pass


class ResultError(DataAccessError):
    pass


class QueryTimeout(DataAccessError):
    pass


class QueryCancelled(DataAccessError):
    pass


class ReadCleanupError(QueryError):
    """Read cleanup could not be verified; never disguise it as a clean timeout."""


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class Column(Model):
    physical: Name
    dtype: DataType
    nullable: bool = False
    unit: str = Field(default="unspecified", max_length=80)

    def arrow_type(self) -> pa.DataType:
        return {
            "string": pa.string(),
            "int64": pa.int64(),
            "float64": pa.float64(),
            "bool": pa.bool_(),
            "date": pa.date32(),
            "timestamp": pa.timestamp("us", tz="UTC"),
        }[self.dtype]


class ContractField(Model):
    dtype: DataType
    nullable: bool = False
    unit: str = Field(default="unspecified", max_length=80)
    minimum: int | float | None = None
    maximum: int | float | None = None

    @field_validator("minimum", "maximum")
    @classmethod
    def finite_bounds(cls, value: int | float | None) -> int | float | None:
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("range bounds must be finite")
        return value

    @model_validator(mode="after")
    def valid_bounds(self) -> ContractField:
        if (self.minimum is not None or self.maximum is not None) and self.dtype not in {
            "int64",
            "float64",
        }:
            raise ValueError("numeric bounds require a numeric column")
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("minimum must not exceed maximum")
        return self


class Comparison(Model):
    left: Name
    op: Literal["lt", "le", "eq", "ge", "gt"]
    right: Name


class DataContract(Model):
    schema_version: Literal[1] = 1
    contract_id: Name
    version: int = Field(ge=1)
    kind: Literal["raw", "derived"]
    owner: Name
    columns: dict[Name, ContractField]
    order_by: tuple[Name, ...] = Field(min_length=1)
    unique_keys: tuple[tuple[Name, ...], ...] = Field(min_length=1)
    partition_column: Name
    snapshot_column: Name
    source_timestamp: Name
    ingestion_timestamp: Name
    manifest_dataset: Name
    min_rows: int = Field(default=0, ge=0)
    max_rows: int = Field(default=1_000_000, ge=1, le=10_000_000)
    max_future_seconds: float = Field(default=30, ge=0, le=3600, allow_inf_nan=False)
    comparisons: tuple[Comparison, ...] = ()

    @model_validator(mode="after")
    def valid_contract(self) -> DataContract:
        if not self.columns or len(self.columns) > 256 or self.min_rows > self.max_rows:
            raise ValueError("invalid contract size limits")
        names = (
            *self.order_by,
            self.partition_column,
            self.snapshot_column,
            self.source_timestamp,
            self.ingestion_timestamp,
            *(name for key in self.unique_keys for name in key),
            *(name for rule in self.comparisons for name in (rule.left, rule.right)),
        )
        if any(name not in self.columns for name in names) or any(
            not key for key in self.unique_keys
        ):
            raise ValueError("contract refers to unknown columns or empty keys")
        required = (
            self.snapshot_column,
            self.source_timestamp,
            self.ingestion_timestamp,
            self.partition_column,
            *(name for key in self.unique_keys for name in key),
        )
        if any(self.columns[name].nullable for name in required):
            raise ValueError("identity, time and unique-key columns must be non-null")
        if (
            self.columns[self.snapshot_column].dtype != "string"
            or any(
                self.columns[name].dtype != "timestamp"
                for name in (self.source_timestamp, self.ingestion_timestamp)
            )
            or self.columns[self.partition_column].dtype not in {"timestamp", "date"}
        ):
            raise ValueError("contract identity/time column types are invalid")
        if self.source_timestamp == self.ingestion_timestamp:
            raise ValueError("source and ingestion timestamps require distinct columns")
        if len(set(self.order_by)) != len(self.order_by):
            raise ValueError("duplicate contract ordering columns")
        if any(
            self.columns[rule.left].dtype != self.columns[rule.right].dtype
            for rule in self.comparisons
        ):
            raise ValueError("comparison columns must have matching types")
        return self


MANIFEST_TYPES = {
    "dataset": "string",
    "contract_id": "string",
    "contract_version": "int64",
    "contract_hash": "string",
    "partition": "date",
    "snapshot_id": "string",
    "is_current": "bool",
    "status": "string",
    "row_count": "int64",
    "checksum": "string",
    "source_revision": "string",
    "published_at": "timestamp",
    "source_min": "timestamp",
    "source_max": "timestamp",
    "ingestion_min": "timestamp",
    "ingestion_max": "timestamp",
}
MANIFEST_NULLABLE = frozenset({"source_min", "source_max", "ingestion_min", "ingestion_max"})


class Dataset(Model):
    source: Name
    table: Name
    namespace: Name | None = None
    revision: Name
    kind: Literal["unclassified", "raw", "derived", "operational"] = "unclassified"
    contract: DataContract | None = None
    columns: dict[Name, Column]
    order_by: tuple[Name, ...] = Field(min_length=1)
    time_column: Name | None = None
    symbol_column: Name | None = None
    calendar: str = Field(default="unspecified", max_length=80)

    @model_validator(mode="after")
    def valid_mapping(self) -> Dataset:
        if not self.columns or len(self.columns) > 256:
            raise ValueError("dataset requires 1–256 columns")
        names = (*self.order_by, self.time_column, self.symbol_column)
        if any(name is not None and name not in self.columns for name in names):
            raise ValueError("mapping refers to an unknown column")
        if len(set(self.order_by)) != len(self.order_by):
            raise ValueError("order_by must not contain duplicates")
        if self.time_column and self.columns[self.time_column].dtype not in {"date", "timestamp"}:
            raise ValueError("time_column must have date or timestamp type")
        if self.symbol_column and self.columns[self.symbol_column].dtype != "string":
            raise ValueError("symbol_column must have string type")
        if self.contract:
            contract = self.contract
            if self.kind != contract.kind or self.order_by != contract.order_by:
                raise ValueError("mapping kind/order must match its contract")
            if set(self.columns) != set(contract.columns):
                raise ValueError("mapping columns must match its contract")
            for name, column in self.columns.items():
                expected = contract.columns[name]
                if (column.dtype, column.nullable, column.unit) != (
                    expected.dtype,
                    expected.nullable,
                    expected.unit,
                ):
                    raise ValueError("mapping column type/nullability/unit differs from contract")
        return self

    def arrow_schema(self, columns: tuple[str, ...]) -> pa.Schema:
        return pa.schema(
            [
                pa.field(
                    name,
                    self.columns[name].arrow_type(),
                    nullable=self.columns[name].nullable,
                    metadata={"unit": self.columns[name].unit},
                )
                for name in columns
            ]
        )


class Source(Model):
    plugin: Name
    # Paths/hostnames are not emitted in provenance. No URLs or inline passwords.
    path: str | None = Field(default=None, repr=False)
    host: str | None = Field(default=None, repr=False)
    port: int = Field(default=5432, ge=1, le=65535)
    database: str | None = Field(default=None, repr=False)
    user: str | None = Field(default=None, repr=False)
    sslmode: Literal["verify-full", "disable"] = "verify-full"
    sslrootcert: str | None = Field(default=None, repr=False)
    credential_env: Name | None = None
    secret_provider: Literal["gcp", "aws", "azure"] | None = None
    secret_id: str | None = Field(default=None, repr=False)
    secret_region: str | None = Field(default=None, repr=False)
    secret_project_id: str | None = Field(default=None, repr=False)
    secret_vault_uri: str | None = Field(default=None, repr=False)
    azure_identity: bool = False
    azure_managed_identity_client_id: str | None = Field(
        default=None,
        pattern=r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$",
        repr=False,
    )
    connect_timeout_seconds: int = Field(default=5, ge=1, le=60)
    connect_attempts: int = Field(default=2, ge=1, le=3)

    @model_validator(mode="after")
    def valid_auth(self) -> Source:
        if self.azure_identity:
            if (
                self.plugin != "postgresql"
                or not self.azure_managed_identity_client_id
                or any((self.credential_env, self.secret_provider, self.secret_id))
            ):
                raise ValueError(
                    "Azure database identity requires PostgreSQL, one client ID "
                    "and no password reference"
                )
        elif self.azure_managed_identity_client_id:
            raise ValueError("Azure client ID requires explicit identity authentication")
        if bool(self.secret_provider) != bool(self.secret_id):
            raise ValueError("secret_provider and secret_id must be supplied together")
        if self.credential_env and self.secret_id:
            raise ValueError("choose one credential mechanism")
        if self.secret_provider == "aws" and not self.secret_region:
            raise ValueError("AWS secret source requires its own secret_region")
        if self.secret_provider == "gcp" and not (
            self.secret_project_id or (self.secret_id or "").startswith("projects/")
        ):
            raise ValueError("GCP secret source requires an explicit project")
        if self.secret_provider == "azure" and not self.secret_vault_uri:
            raise ValueError("Azure secret source requires its own vault URI")
        return self


class AccessConfig(Model):
    schema_version: Literal[1] = 1
    sources: dict[Name, Source]
    datasets: dict[Name, Dataset]

    @model_validator(mode="after")
    def valid_sources(self) -> AccessConfig:
        if any(dataset.source not in self.sources for dataset in self.datasets.values()):
            raise ValueError("dataset source is not configured")
        for dataset in self.datasets.values():
            if not dataset.contract:
                continue
            manifest = self.datasets.get(dataset.contract.manifest_dataset)
            if (
                manifest is None
                or manifest.source != dataset.source
                or manifest.contract is not None
                or manifest.kind != "operational"
            ):
                raise ValueError("contract requires an operational manifest on the same source")
            if any(
                name not in manifest.columns
                or manifest.columns[name].dtype != kind
                or manifest.columns[name].nullable != (name in MANIFEST_NULLABLE)
                for name, kind in MANIFEST_TYPES.items()
            ):
                raise ValueError("publication manifest schema is invalid")
        return self


class Filter(Model):
    column: Name
    op: Literal["eq", "ne", "lt", "le", "gt", "ge", "in", "is_null", "not_null"] = "eq"
    value: Scalar | tuple[Scalar, ...] | None = Field(default=None, repr=False)


class Query(Model):
    dataset: Name
    approval_id: Name | None = None
    partition: date | None = None
    columns: tuple[Name, ...] = ()
    filters: tuple[Filter, ...] = ()
    symbols: tuple[str, ...] = Field(default=(), max_length=1000, repr=False)
    start: date | datetime | None = None
    end: date | datetime | None = None
    order_by: tuple[Name, ...] = ()
    descending: bool = False
    batch_size: int = Field(default=4096, ge=1, le=65536)
    max_rows: int = Field(default=1_000_000, ge=1, le=10_000_000)
    timeout_seconds: float = Field(default=30, gt=0, le=3600, allow_inf_nan=False)
    as_of: datetime | None = None
    snapshot: str | None = Field(
        default=None, min_length=1, max_length=200, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$"
    )
    required_capabilities: frozenset[str] = frozenset()

    @field_validator("start", "end", "as_of")
    @classmethod
    def aware_times(cls, value: date | datetime | None) -> date | datetime | None:
        if isinstance(value, datetime):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("timestamps must include a timezone")
            return value.astimezone(UTC)
        return value

    @model_validator(mode="after")
    def valid_range(self) -> Query:
        if (
            self.start is not None
            and self.end is not None
            and (type(self.start) is not type(self.end) or self.start >= self.end)
        ):
            raise ValueError("range must be same-type start < end; end is exclusive")
        if len(self.filters) > 64:
            raise ValueError("at most 64 filters are permitted")
        return self
