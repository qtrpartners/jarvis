"""Native nonblocking libpq waits under the current read/finalization deadline."""

from __future__ import annotations

import ipaddress
import math
import selectors
import time
from contextlib import suppress
from typing import Any

import psycopg
from psycopg import pq
from psycopg.conninfo import make_conninfo
from psycopg.rows import tuple_row

from jobs.common.data_access import deadline
from jobs.common.data_access.models import CapabilityError
from jobs.common.data_access.opaque import call


def drive(generator, budget: deadline.Deadline, fileno: int | None = None):
    ready = None
    started = False
    with selectors.DefaultSelector() as selector:
        registered = None
        try:
            while True:
                budget.check()
                try:
                    request = generator.send(ready) if started else next(generator)
                    started = True
                except StopIteration as done:
                    budget.check()
                    return done.value
                fd, events = request if fileno is None else (fileno, request)
                target = (fd, int(events))
                if registered != target:
                    if registered is not None:
                        selector.unregister(registered[0])
                    selector.register(fd, int(events))
                    registered = target
                found = selector.select(min(0.01, budget.remaining()))
                ready = found[0][1] if found else 0
        finally:
            generator.close()


def configure(connection) -> None:
    if (budget := deadline.current()) is not None:
        milliseconds = str(max(1, math.ceil(budget.remaining() * 1000)))
        # A base cursor prevents recursive configuration. Session scope also
        # covers autocommit calls; each next statement gets a fresh remainder.
        with psycopg.Cursor(connection) as guard:
            guard.execute("SELECT set_config('statement_timeout', %s, false)", (milliseconds,))


class Cursor(psycopg.Cursor):
    def execute(self, *args, **kwargs):
        configure(self.connection)
        return super().execute(*args, **kwargs)


class ServerCursor(psycopg.ServerCursor):
    def execute(self, *args, **kwargs):
        configure(self.connection)
        return super().execute(*args, **kwargs)

    def fetchmany(self, *args, **kwargs):
        configure(self.connection)
        return super().fetchmany(*args, **kwargs)

    def fetchone(self):
        configure(self.connection)
        return super().fetchone()

    def fetchall(self):
        configure(self.connection)
        return super().fetchall()


class Connection(psycopg.Connection):
    def __init__(self, pgconn, row_factory=tuple_row):
        super().__init__(pgconn, row_factory=row_factory)
        self.cursor_factory = Cursor
        self.server_cursor_factory = ServerCursor

    def wait(self, generator, interval=0.1):
        budget = deadline.current()
        if budget is None:
            return super().wait(generator, interval=interval)
        try:
            return drive(generator, budget, self.pgconn.socket)
        except BaseException as error:
            # A completed server error (for example a stale-revision conflict)
            # leaves a known protocol state. Preserve it for bounded rollback
            # and SQLSTATE handling. Interrupted/incomplete work still follows
            # the native cancel-and-close path below.
            if (
                isinstance(error, psycopg.Error)
                and error.sqlstate is not None
                and budget.failure is None
                and not budget.cancelled.is_set()
                and not budget.interrupted()
                and not self.closed
                and self.pgconn.status == pq.ConnStatus.OK
                and self.pgconn.transaction_status
                in {
                    pq.TransactionStatus.IDLE,
                    pq.TransactionStatus.INTRANS,
                    pq.TransactionStatus.INERROR,
                }
            ):
                raise
            # Never use the legacy blocking cancel fallback, an executor, or
            # Psycopg's separate five-second KeyboardInterrupt recovery wait.
            with budget.cleanup(), suppress(Exception):
                if (
                    not self.closed
                    and self.pgconn.transaction_status == pq.TransactionStatus.ACTIVE
                ):
                    drive(self._cancel_gen(timeout=budget.remaining()), budget)
            self.close()
            raise


def open_connection(parameters: dict[str, Any]):
    budget = deadline.current()
    if budget is None:
        return Connection.connect(**parameters)
    if pq.version() < 170000:
        raise CapabilityError("bounded PostgreSQL reads require libpq 17+ cancellation support")
    host = parameters["host"]
    cap = min(budget.expires, time.monotonic() + parameters["connect_timeout"])
    with budget.operation("dns"):
        try:
            addresses = [str(ipaddress.ip_address(host))]
        except ValueError:
            addresses = call(
                "dns", {"host": host, "port": parameters["port"]}, budget, expires_at=cap
            )
        if not isinstance(addresses, list) or not 1 <= len(addresses) <= 32:
            raise psycopg.OperationalError("database endpoint resolution unavailable")
        addresses = [str(ipaddress.ip_address(address)) for address in addresses]
    with budget.operation("connect"):
        for address in addresses:
            budget.check()
            # hostaddr avoids libpq's otherwise synchronous DNS. Keep host for
            # verify-full certificate/hostname validation and SNI.
            values = dict(
                parameters,
                hostaddr=address,
                gssencmode="disable",
                require_auth="password,md5,scram-sha-256,none",
                # A nonempty value suppresses OpenSSL's synchronous stdin
                # prompt. Encrypted/engine-backed client keys need a separately
                # qualified noninteractive profile; unencrypted keys ignore it.
                sslpassword="jarvis-noninteractive-no-key-passphrase",
            )
            milliseconds = max(1, math.ceil(budget.remaining() * 1000))
            values["options"] += f" -c statement_timeout={milliseconds}"
            connection = pq.PGconn.connect_start(make_conninfo(**values).encode())
            accepted = False
            try:
                with selectors.DefaultSelector() as selector:
                    while True:
                        budget.check()
                        if time.monotonic() >= cap:
                            raise psycopg.errors.ConnectionTimeout("database connection timed out")
                        status = connection.connect_poll()
                        if status == pq.PollingStatus.OK:
                            connection.nonblocking = 1
                            result = Connection(connection)
                            budget.check()
                            accepted = True
                            return result
                        if status == pq.PollingStatus.FAILED:
                            break
                        events = (
                            selectors.EVENT_READ
                            if status == pq.PollingStatus.READING
                            else selectors.EVENT_WRITE
                        )
                        selector.register(connection.socket, events)
                        selector.select(
                            min(0.01, budget.remaining(), max(0, cap - time.monotonic()))
                        )
                        selector.unregister(connection.socket)
            finally:
                if not accepted:
                    connection.finish()
    raise psycopg.OperationalError("database connection failed")
