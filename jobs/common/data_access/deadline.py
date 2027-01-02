"""One monotonic read budget, including a fixed reserve for finalization.

Context propagation keeps source, audit and authority connections on the same
budget and owning thread. No timeout creates an abandoned executor thread.
"""

from __future__ import annotations

import math
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from threading import Event

from jobs.common.data_access.models import QueryCancelled, QueryTimeout, ReadCleanupError


class Deadline:
    def __init__(self, seconds: float, cancel: Event | None = None, parent: Deadline | None = None):
        if not math.isfinite(seconds) or not 0 < seconds <= 3600:
            raise ValueError("read timeout must be finite and within 0–3600 seconds")
        self.started = time.monotonic()
        self.seconds = seconds
        self.reserve: float = min(1.0, seconds * 0.25, parent.reserve if parent else math.inf)
        self.finish: float = min(self.started + seconds, parent.finish if parent else math.inf)
        self.work_end: float = min(
            self.started + seconds - self.reserve, parent.work_end if parent else math.inf
        )
        self.cancelled: Event = (
            cancel if cancel is not None else parent.cancelled if parent else Event()
        )
        self.parent = parent
        self.failure: str | None = None
        self.failure_stage: str | None = None
        self.stage = "authority"
        self.closing = 0
        self.cleanup_elapsed = 0.0
        self.acknowledged = False
        self.cleanup_unresolved = False
        self.cleanup_end: float | None = None
        self.timings: dict[str, float] = {}

    def fail(self, kind: str, stage: str | None = None) -> None:
        if self.failure is None:
            self.failure, self.failure_stage = kind, stage or self.stage
        if self.parent:
            self.parent.fail(kind, self.failure_stage)

    def check(self, *, final: bool = False) -> None:
        now = time.monotonic()
        if self.closing:
            if now >= (self.cleanup_end if self.cleanup_end is not None else self.finish):
                self.fail("timeout")
                raise QueryTimeout("database read finalization exceeded its reserved budget")
            return
        if self.cleanup_unresolved:
            raise ReadCleanupError("database read cleanup unresolved; capacity remains held")
        if self.cancelled.is_set():
            self.fail("cancelled")
        if now >= (self.finish if final else self.work_end):
            self.fail("timeout")
        if self.failure == "cancelled":
            raise QueryCancelled("database read was cancelled")
        if self.failure:
            raise QueryTimeout("database read exceeded its end-to-end deadline")

    def remaining(self, limit: float | None = None) -> float:
        self.check()
        value = self.expires - time.monotonic()
        if value <= 0:
            self.check()
            raise QueryTimeout("database read exceeded its deadline")
        return min(value, limit) if limit is not None else value

    @property
    def expires(self) -> float:
        """The current absolute work/finalization boundary, never a new budget."""
        return (
            self.cleanup_end
            if self.closing and self.cleanup_end is not None
            else (self.finish if self.closing else self.work_end)
        )

    def sleep(self, seconds: float) -> None:
        self.cancelled.wait(min(seconds, self.remaining()))
        self.check()

    def interrupted(self) -> bool:
        if self.closing:
            return time.monotonic() >= (
                self.cleanup_end if self.cleanup_end is not None else self.finish
            )
        return bool(self.failure) or self.cancelled.is_set() or time.monotonic() >= self.work_end

    @contextmanager
    def operation(self, stage: str) -> Iterator[None]:
        if stage not in {
            "authority",
            "dns",
            "credentials",
            "connect",
            "retry",
            "query",
            "fetch",
            "validation",
        }:
            raise ValueError("unregistered read timing stage")
        started = time.monotonic()
        previous, self.stage = self.stage, stage
        try:
            self.check()
            yield
            self.check()
        finally:
            self.stage = previous
            if previous != stage:
                self.timings[stage] = self.timings.get(stage, 0) + time.monotonic() - started

    @contextmanager
    def cleanup(self) -> Iterator[None]:
        started = time.monotonic()
        outermost = self.closing == 0
        if self.cleanup_end is None:
            self.cleanup_end = min(self.finish, started + self.reserve)
        self.closing += 1
        previous, self.stage = self.stage, "cleanup"
        try:
            yield
        finally:
            self.stage = previous
            self.closing -= 1
            if outermost:
                self.cleanup_elapsed += time.monotonic() - started

    def metrics(self) -> dict:
        result = {
            "timeout_scope": "end_to_end",
            "timeout_seconds": self.seconds,
            "effective_timeout_seconds": max(0, round(self.finish - self.started, 6)),
            "cleanup_reserve_seconds": self.reserve,
            "total_elapsed_seconds": round(time.monotonic() - self.started, 6),
            "cleanup_elapsed_seconds": round(self.cleanup_elapsed, 6),
            "cleanup_verified": not self.cleanup_unresolved,
            "query_elapsed_seconds": round(
                self.timings.get("query", 0) + self.timings.get("fetch", 0), 6
            ),
            "phase_elapsed_seconds": {key: round(value, 6) for key, value in self.timings.items()},
        }
        if self.failure_stage:
            result["timeout_stage"] = self.failure_stage
        return result

    def unresolved(self) -> None:
        self.cleanup_unresolved = True
        if self.parent:
            self.parent.unresolved()


ACTIVE: ContextVar[Deadline | None] = ContextVar("database_read_deadline", default=None)


def current() -> Deadline | None:
    return ACTIVE.get()


def check() -> None:
    if (deadline := current()) is not None:
        deadline.check()


def configure_sqlite(connection, maximum: float = 5) -> None:
    if (budget := current()) is not None:
        previous = connection.execute("PRAGMA busy_timeout").fetchone()[0]
        milliseconds = max(1, int(budget.remaining(min(0.01, maximum)) * 1000))
        connection.execute(f"PRAGMA busy_timeout = {min(previous, milliseconds)}")
        connection.set_progress_handler(lambda: int(budget.interrupted()), 1000)


def close(resource) -> None:
    try:
        resource.close()
        if getattr(resource, "closed", True) is False:
            raise RuntimeError("read resource still open")
    except Exception:
        if (budget := current()) is not None:
            budget.unresolved()
            raise ReadCleanupError("database read resource cleanup unresolved") from None
        raise


@contextmanager
def cleanup() -> Iterator[None]:
    budget = current()
    if budget is None:
        yield
    else:
        with budget.cleanup():
            yield


@contextmanager
def finalizing(manager):
    value = manager.__enter__()
    try:
        yield value
        check()
    except BaseException:
        with cleanup():
            manager.__exit__(*sys.exc_info())
        raise
    else:
        with cleanup():
            manager.__exit__(None, None, None)


@contextmanager
def scope(seconds: float, cancel: Event | None = None) -> Iterator[Deadline]:
    deadline = Deadline(seconds, cancel, current())
    token = ACTIVE.set(deadline)
    try:
        deadline.check()
        yield deadline
        if not deadline.acknowledged or deadline.cleanup_unresolved:
            deadline.check(final=True)
    except BaseException:
        # Broad authority/error sanitizers must not disguise a timed-out call
        # as an ordinary denial or turn a late result into successful evidence.
        if not deadline.acknowledged or deadline.cleanup_unresolved:
            deadline.check(final=True)
        raise
    finally:
        ACTIVE.reset(token)
