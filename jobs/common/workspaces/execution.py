"""Bounded native authority work, with separate admission for cleanup/revoke.

Only plain inputs/results cross the Hub boundary. An operation owns its native
connections for its entire lifetime; Hub ORM sessions/users never enter a worker.
Cancellation signals the ES-03 native deadline and retains admission until the
worker actually finishes. There is no unbounded executor submission queue.
"""

from __future__ import annotations

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from functools import partial
from threading import BoundedSemaphore, Event, Lock

from tornado import web

from jobs.common.data_access import QueryCancelled, QueryTimeout, ReadCleanupError, deadline
from jobs.common.data_access.connection_scope import ACTIVE as CONNECTIONS
from jobs.common.workspaces.models import WorkspaceError


class Busy(WorkspaceError):
    """The bounded lane cannot admit another operation."""


class _AdmissionRejected(Busy):
    """Raised only by the lane before submitting native work."""


class Unavailable(WorkspaceError):
    """The operation did not finish within its native deadline."""


class NotAdmitted(web.HTTPError):
    """HTTP capacity rejection proving no native operation was submitted."""

    def __init__(self):
        super().__init__(503, "Registry operation not admitted")


class Workers:
    def __init__(self, count: int, timeout: float, name: str, *, queue: int = 0):
        if not 1 <= count <= 16 or not 0 < timeout <= 3600 or not 0 <= queue <= 64:
            raise ValueError("invalid registry worker bounds")
        self.timeout = timeout
        self.executor = ThreadPoolExecutor(count, thread_name_prefix="jarvis-" + name)
        self.slots = BoundedSemaphore(count + queue)
        self.lock = Lock()
        self.events: set[Event] = set()
        self.running = 0
        self.rejected = 0
        self.unresolved = 0
        self.closed = False

    def snapshot(self):
        with self.lock:
            return {
                "admitted": len(self.events) + self.unresolved,
                "running": self.running,
                "queued": len(self.events) - self.running,
                "rejected": self.rejected,
                "unresolved": self.unresolved,
            }

    async def run(self, function, *args, timeout=None, **kwargs):
        limit = min(self.timeout, timeout if timeout is not None else self.timeout)
        if not 0 < limit <= 3600:
            raise ValueError("invalid registry operation timeout")
        cancel = Event()
        expires = time.monotonic() + limit
        with self.lock:
            if self.closed or not self.slots.acquire(blocking=False):
                self.rejected += 1
                raise _AdmissionRejected("registry operation capacity exhausted")
            self.events.add(cancel)
        context = copy_context()

        def work():
            unresolved = False
            # Context propagation may carry tracing/deadlines, never a native
            # connection pool belonging to the submitting event-loop thread.
            token = CONNECTIONS.set(None)
            with self.lock:
                self.running += 1
            try:
                remaining = expires - time.monotonic()
                if cancel.is_set() or remaining <= 0:
                    raise Unavailable("registry operation expired before execution")
                with deadline.scope(remaining, cancel):
                    return function(*args, **kwargs)
            except ReadCleanupError:
                unresolved = True
                raise
            finally:
                CONNECTIONS.reset(token)
                with self.lock:
                    self.running -= 1
                    self.events.remove(cancel)
                    if unresolved:
                        self.unresolved += 1
                    else:
                        self.slots.release()

        try:
            future = asyncio.get_running_loop().run_in_executor(self.executor, context.run, work)
        except BaseException:
            with self.lock:
                self.events.remove(cancel)
                self.slots.release()
            raise
        # Drain a late exception after the request has gone away. The worker,
        # rather than this callback/the cancelled request, releases admission.
        future.add_done_callback(lambda value: None if value.cancelled() else value.exception())
        try:
            async with asyncio.timeout(limit):
                return await asyncio.shield(future)
        except (TimeoutError, QueryTimeout, QueryCancelled, ReadCleanupError):
            cancel.set()
            raise Unavailable("registry operation unavailable or deadline exceeded") from None
        except asyncio.CancelledError:
            cancel.set()
            raise

    def close(self):
        with self.lock:
            self.closed = True
            for event in self.events:
                event.set()
        self.executor.shutdown(wait=False)


POOLS: dict[str, Workers] = {}
POOL_LOCK = Lock()
LIMITS = {"authority": (4, 5.0), "control": (2, 30.0), "lifecycle": (4, 120.0)}
QUEUES = {"authority": 16, "control": 0, "lifecycle": 0}


def configure(config):
    with POOL_LOCK:
        if any(pool.snapshot()["admitted"] for pool in POOLS.values()):
            raise WorkspaceError("registry workers must drain before reconfiguration")
        for pool in POOLS.values():
            pool.close()
        POOLS.clear()
        QUEUES["authority"] = config.registry_queue_limit
        LIMITS.update(
            authority=(config.registry_workers, config.registry_timeout_seconds),
            control=(config.registry_control_workers, config.registry_mutation_timeout_seconds),
            lifecycle=(
                config.registry_lifecycle_workers,
                config.registry_lifecycle_timeout_seconds,
            ),
        )


async def run(function, *args, lane="authority", timeout=None, **kwargs):
    with POOL_LOCK:
        if lane not in LIMITS:
            raise ValueError("unknown registry worker lane")
        if lane not in POOLS:
            POOLS[lane] = Workers(*LIMITS[lane], lane, queue=QUEUES[lane])
        pool = POOLS[lane]
    try:
        return await pool.run(partial(function, *args, **kwargs), timeout=timeout)
    except _AdmissionRejected:
        raise NotAdmitted() from None
    except (Busy, Unavailable):
        raise web.HTTPError(503, "Registry operation busy or unresolved") from None


def close():
    with POOL_LOCK:
        for pool in POOLS.values():
            pool.close()


async def drain(timeout=5.0):
    """Stop admission and let healthy native work finish before shutdown signals.

    Cancelling a healthy reconciliation immediately would enter its native
    fail-closed container removal path, defeating Hub's resume-on-restart policy.
    Unresponsive work still receives cancellation after this bounded grace.
    """
    with POOL_LOCK:
        pools = list(POOLS.values())
        for pool in pools:
            with pool.lock:
                pool.closed = True
    expires = asyncio.get_running_loop().time() + timeout
    while any(pool.snapshot()["admitted"] for pool in pools):
        remaining = expires - asyncio.get_running_loop().time()
        if remaining <= 0:
            break
        await asyncio.sleep(min(0.01, remaining))
