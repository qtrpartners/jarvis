"""Read-only SQLite and PostgreSQL plugins; no cloud-compute coupling."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Protocol

from jobs.common.cloud import fetch_secret
from jobs.common.data_access import deadline
from jobs.common.data_access.models import (
    CapabilityError,
    Column,
    ConfigurationError,
    Dataset,
    Source,
)
from jobs.common.data_access.values import normalize, wire_value

CAPABILITIES = frozenset(
    {
        "read",
        "projection",
        "filters",
        "symbols",
        "time_range",
        "ordering",
        "batches",
        "transaction_snapshot",
        "cancel",
    }
)


class Adapter(Protocol):
    api_version: int
    capabilities: frozenset[str]
    placeholder: str

    def expression(self, physical: str, column: Column) -> str: ...
    def table(self, dataset: Dataset) -> str: ...
    def connect(self, source: Source, env: Mapping[str, str]) -> Any: ...
    def begin(self, connection: Any, timeout: float) -> None: ...
    def cursor(self, connection: Any) -> Any: ...
    def cancel(self, connection: Any) -> None: ...
    def retryable(self, error: Exception) -> bool: ...
    def data_error(self, error: Exception) -> bool: ...


def _credentials(source: Source, env: Mapping[str, str]) -> dict[str, str]:
    budget = deadline.current()
    if source.azure_identity:
        if budget is not None:
            from jobs.common.data_access.opaque import call

            token = call(
                "azure_identity", {"client_id": source.azure_managed_identity_client_id}, budget
            )
            if not isinstance(token, str) or not token:
                raise ConfigurationError("Azure database workload identity unavailable")
            return {"password": token}
        try:
            from azure.identity import ManagedIdentityCredential

            # No developer credential fallback inside a worker. Refresh on each
            # new database connection; never persist the token in configuration.
            with ManagedIdentityCredential(
                client_id=source.azure_managed_identity_client_id,
                connection_timeout=5,
                read_timeout=5,
                retry_total=0,
            ) as credential:
                token = credential.get_token("https://ossrdbms-aad.database.windows.net/.default")
                return {"password": token.token}
        except Exception:
            raise ConfigurationError("Azure database workload identity unavailable") from None
    if source.secret_id:
        secret_env = dict(env)
        for field, key in (
            (source.secret_region, "RP_REGION"),
            (source.secret_project_id, "RP_PROJECT_ID"),
            (source.secret_vault_uri, "RP_AZURE_KEY_VAULT_URI"),
        ):
            if field:
                secret_env[key] = field
        if budget is None:
            raw = fetch_secret(source.secret_provider or "", source.secret_id, secret_env)
        else:
            from jobs.common.data_access.opaque import call

            raw = call(
                "secret",
                {
                    "provider": source.secret_provider,
                    "reference": source.secret_id,
                    "env": {
                        key: value
                        for key, value in secret_env.items()
                        if key
                        in {
                            "RP_REGION",
                            "RP_PROJECT_ID",
                            "RP_AZURE_KEY_VAULT_URI",
                            "RP_AZURE_MANAGED_IDENTITY_CLIENT_ID",
                        }
                    },
                },
                budget,
            )
    elif source.credential_env:
        raw = env.get(source.credential_env, "")
        if env.get("RP_ENV") == "prod":
            from jobs.common.workspace_credentials import verified_projection

            if not verified_projection(source, env, raw):
                raise ConfigurationError("production credentials require a cloud secret reference")
    else:
        raise ConfigurationError("PostgreSQL requires an explicit credential reference")
    try:
        result = json.loads(raw)
        if not isinstance(result, dict) or set(result) != {"password"}:
            raise ValueError
        if not isinstance(result["password"], str) or not result["password"]:
            raise ValueError
    except (TypeError, ValueError):
        raise ConfigurationError(
            "credential must contain only a nonempty password string"
        ) from None
    return result


class SQLiteAdapter:
    api_version = 1
    # Native NULLS LAST needs SQLite 3.30+. Older embedded runtimes retain the
    # portable boolean ordering; never silently use SQLite's default null order.
    capabilities = (
        CAPABILITIES
        | {"end_to_end_deadline"}
        | (
            frozenset({"native_nulls_last"})
            if sqlite3.sqlite_version_info >= (3, 30, 0)
            else frozenset()
        )
    )
    placeholder = "?"

    def expression(self, physical: str, column: Column) -> str:
        if column.dtype in {"date", "timestamp"}:
            return f"jarvis_{column.dtype}({physical})"
        return f'{physical} COLLATE "BINARY"' if column.dtype == "string" else physical

    def table(self, dataset: Dataset) -> str:
        if dataset.namespace:
            raise CapabilityError("SQLite does not support cross-database namespaces")
        return f'"{dataset.table}"'

    def connect(self, source: Source, env: Mapping[str, str]) -> sqlite3.Connection:
        from jobs.common.data_access.sqlite_deadline import Connection as ReadConnection

        budget = deadline.current()
        deadline.check()
        if not source.path or any(
            (source.host, source.database, source.user, source.credential_env, source.secret_id)
        ):
            raise ConfigurationError(
                "SQLite requires a path and no network/authentication settings"
            )
        path = Path(source.path).resolve()
        if not path.is_file():
            raise ConfigurationError("SQLite database must already exist")
        connection = sqlite3.connect(
            path.as_uri() + "?mode=ro",
            uri=True,
            timeout=budget.remaining(min(0.01, source.connect_timeout_seconds))
            if budget
            else source.connect_timeout_seconds,
            check_same_thread=False,
            factory=ReadConnection,
        )
        try:
            connection.execute("PRAGMA query_only = ON")
            deadline.configure_sqlite(connection, source.connect_timeout_seconds)
            for kind in ("date", "timestamp"):
                column = Column(physical="value", dtype=kind, nullable=True)
                connection.create_function(
                    f"jarvis_{kind}",
                    1,
                    lambda value, c=column: wire_value(normalize(value, c)),
                    deterministic=True,
                )
            deadline.check()
            return connection
        except BaseException:
            deadline.close(connection)
            raise

    def begin(self, connection: Any, timeout: float) -> None:
        deadline.configure_sqlite(connection, timeout)
        connection.execute("BEGIN")

    def cursor(self, connection: Any) -> Any:
        return connection.cursor()

    def cancel(self, connection: Any) -> None:
        connection.interrupt()

    def data_error(self, error: Exception) -> bool:
        return isinstance(error, sqlite3.Error) and getattr(error, "sqlite_errorcode", None) in {
            sqlite3.SQLITE_ERROR,
            sqlite3.SQLITE_MISMATCH,
        }

    def retryable(self, error: Exception) -> bool:
        return False


class PostgreSQLAdapter:
    api_version = 1
    capabilities = CAPABILITIES | {"native_nulls_last", "end_to_end_deadline"}
    placeholder = "%s"

    def expression(self, physical: str, column: Column) -> str:
        return f'{physical} COLLATE "C"' if column.dtype == "string" else physical

    def table(self, dataset: Dataset) -> str:
        table = f'"{dataset.table}"'
        return f'"{dataset.namespace}".{table}' if dataset.namespace else table

    def connect(self, source: Source, env: Mapping[str, str]) -> Any:
        import psycopg

        if deadline.current() is not None and psycopg.pq.version() < 170000:
            raise CapabilityError("bounded PostgreSQL reads require libpq 17+ cancellation support")
        if source.path or not all((source.host, source.database, source.user)):
            raise ConfigurationError("PostgreSQL requires host, database and user, without a path")
        if source.sslmode != "verify-full" and (
            env.get("RP_ENV") == "prod" or source.host not in {"localhost", "127.0.0.1", "::1"}
        ):
            raise ConfigurationError("PostgreSQL requires verify-full TLS outside local tests")
        # Keyword parameters avoid DSN interpolation and accidental URI logging.
        parameters: dict[str, Any] = {
            "host": source.host,
            "port": source.port,
            "dbname": source.database,
            "user": source.user,
            "password": _credentials(source, env)["password"],
            "sslmode": source.sslmode,
            "sslrootcert": source.sslrootcert,
            "connect_timeout": source.connect_timeout_seconds,
            "options": "-c default_transaction_read_only=on",
        }
        from jobs.common.data_access.connection_scope import connect
        from jobs.common.data_access.postgres_deadline import open_connection

        key = hashlib.sha256(json.dumps(parameters, sort_keys=True).encode()).digest()
        connection = connect(key, lambda: open_connection(parameters))
        connection.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
        connection.read_only = True
        return connection

    def begin(self, connection: Any, timeout: float) -> None:
        connection.execute(
            "SELECT set_config('statement_timeout', %s, true)", (str(max(1, int(timeout * 1000))),)
        )
        connection.execute("SET LOCAL TIME ZONE 'UTC'")

    def cursor(self, connection: Any) -> Any:
        return connection.cursor(name="jarvis_data_access")

    def cancel(self, connection: Any) -> None:
        connection.cancel()

    def retryable(self, error: Exception) -> bool:
        import psycopg

        # Authentication/permission and unclassified handshake errors must not
        # be guessed to be transient. Retry only an explicit connection SQLSTATE.
        return isinstance(error, psycopg.OperationalError) and str(
            getattr(error, "sqlstate", "")
        ).startswith("08")

    def data_error(self, error: Exception) -> bool:
        state = str(getattr(error, "sqlstate", ""))
        return state.startswith("22") or state in {"42P01", "42703", "42804", "42883"}
