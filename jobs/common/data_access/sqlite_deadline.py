"""Interruptible local SQLite reads, with short lock-wait quanta.

Only a query-only source statement can be retried before it returns a cursor.
Fetches and operational-state writes are never replayed after partial work.
"""

from __future__ import annotations

import sqlite3

from jobs.common.data_access import deadline


class Cursor(sqlite3.Cursor):
    def execute(self, *args, **kwargs):
        budget = deadline.current()
        if budget is None:
            return super().execute(*args, **kwargs)
        while True:
            budget.check()
            try:
                result = super().execute(*args, **kwargs)
            except sqlite3.OperationalError as error:
                budget.check()
                code = getattr(error, "sqlite_errorcode", 0) & 255
                if code not in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
                    raise
                budget.sleep(0.005)
            else:
                budget.check()
                return result


class Connection(sqlite3.Connection):
    def cursor(self, factory=Cursor):
        return super().cursor(factory)

    def execute(self, *args, **kwargs):
        return self.cursor().execute(*args, **kwargs)

    @property
    def closed(self):
        return getattr(self, "_closed", False)

    def close(self):
        super().close()
        self._closed = True
