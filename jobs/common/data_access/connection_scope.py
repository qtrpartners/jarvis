"""Bounded PostgreSQL leases within one operation; never cache authorization."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from threading import get_ident
from typing import Any

from jobs.common.data_access.models import ConfigurationError


@dataclass
class Entry:
    key: bytes
    connection: Any
    busy: bool = True


class Lease:
    def __init__(self, pool: Pool, entry: Entry):
        self._pool, self._entry, self._closed = pool, entry, False

    @property
    def closed(self):
        return self._closed or self._entry.connection.closed

    def __getattr__(self, name):
        self._pool.check_thread()
        if self.closed:
            import psycopg

            raise psycopg.OperationalError("scoped connection is closed")
        return getattr(self._entry.connection, name)

    def __setattr__(self, name, value):
        if name in {"autocommit", "isolation_level", "read_only"}:
            if self.closed:
                raise ConfigurationError("scoped connection is closed")
            setattr(self._entry.connection, name, value)
        else:
            object.__setattr__(self, name, value)

    def __enter__(self):
        if self.closed:
            raise ConfigurationError("scoped connection is closed")
        return self

    def __exit__(self, kind, *_):
        try:
            if kind is None:
                self._entry.connection.commit()
            else:
                self._entry.connection.rollback()
        finally:
            self.close()

    def close(self):
        self._pool.check_thread()
        if not self._closed:
            self._closed = True
            self._pool.release(self._entry)


class Pool:
    def __init__(self):
        self.entries: list[Entry] = []
        self.thread = get_ident()

    def check_thread(self):
        if self.thread != get_ident():
            raise ConfigurationError("scoped PostgreSQL connections cannot cross threads")

    def acquire(self, key: bytes, create: Callable[[], Any]):
        self.check_thread()
        for entry in self.entries:
            if entry.key == key and not entry.busy and not entry.connection.closed:
                entry.busy = True
                return Lease(self, entry)
        if len(self.entries) >= 8:
            idle = next((entry for entry in self.entries if not entry.busy), None)
            if idle is None:
                raise ConfigurationError("scoped PostgreSQL connection capacity exhausted")
            idle.connection.close()
            self.entries.remove(idle)
        connection = create()
        # DISCARD ALL clears server-side prepared statements between leases.
        # Disable the driver's automatic preparation in this short scope so it
        # cannot retain names the server has discarded.
        connection.prepare_threshold = None
        entry = Entry(key, connection)
        self.entries.append(entry)
        return Lease(self, entry)

    def release(self, entry: Entry):
        try:
            if entry.connection.closed:
                raise ConfigurationError("scoped connection is closed")
            entry.connection.rollback()
            entry.connection.autocommit = True
            entry.connection.execute("DISCARD ALL")
            entry.connection.autocommit = False
            entry.busy = False
        except Exception:
            entry.connection.close()
            if entry in self.entries:
                self.entries.remove(entry)

    def close(self):
        failed = False
        for entry in self.entries:
            try:
                entry.connection.close()
                failed |= not entry.connection.closed
            except Exception:
                failed = True
        self.entries.clear()
        if failed:
            raise ConfigurationError("scoped PostgreSQL connection cleanup unresolved")


ACTIVE: ContextVar[Pool | None] = ContextVar("postgresql_operation_scope", default=None)


def connect(key: bytes, create: Callable[[], Any]):
    pool = ACTIVE.get()
    return create() if pool is None else pool.acquire(key, create)


@contextmanager
def connections() -> Iterator[None]:
    if ACTIVE.get() is not None:
        yield
        return
    pool = Pool()
    token = ACTIVE.set(pool)
    try:
        yield
    finally:
        ACTIVE.reset(token)
        pool.close()
