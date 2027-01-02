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
from jobs.common.workspaces import work_limits
from jobs.common.workspaces.models import WorkspaceError
from jobs.common.workspaces.work_limits import scope as scope


class Busy(WorkspaceError):
    """The bounded lane cannot admit another operation."""


class Unavailable(WorkspaceError):
    """The operation did not finish within its native deadline."""


class Workers:
    def __init__(
        self,
        count: int,
        timeout: float,
        name: str,
        *,
        queue: int = 0,
        quotas=None,
        principal_workers=None,
    ):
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
        self.quotas = quotas
        self.principal_workers = principal_workers
        self.principal_slots: dict[tuple, BoundedSemaphore] = {}

    def snapshot(self):
        with self.lock:
            return {
                "admitted": len(self.events) + self.unresolved,
                "running": self.running,
                "queued": len(self.events) - self.running,
                "rejected": self.rejected,
                "unresolved": self.unresolved,
            }

    async def run(self, function, *args, timeout=None, identity=None, _on_released=None, **kwargs):
        limit = min(self.timeout, timeout if timeout is not None else self.timeout)
        if not 0 < limit <= 3600:
            raise ValueError("invalid registry operation timeout")
        cancel = Event()
        expires = time.monotonic() + limit
        with self.lock:
            if self.closed or not self.slots.acquire(blocking=False):
                self.rejected += 1
                raise Busy("registry operation capacity exhausted")
            try:
                keys: tuple[tuple, ...] = self.quotas.admit(identity) if self.quotas else ()
            except work_limits.Limited:
                self.slots.release()
                self.rejected += 1
                raise
            self.events.add(cancel)
            gate = None
            if keys and self.principal_workers:
                gate = self.principal_slots.setdefault(
                    keys[0], BoundedSemaphore(self.principal_workers)
                )
        context = copy_context()

        def release_pending(acquired):
            with self.lock:
                self.events.remove(cancel)
                self.slots.release()
                if self.quotas:
                    self.quotas.release(keys)
                if gate is not None:
                    if acquired:
                        gate.release()
                    if not self.quotas.active[keys[0]]:
                        self.principal_slots.pop(keys[0], None)
            if _on_released is not None:
                _on_released()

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
                        if self.quotas:
                            self.quotas.release(keys)
                        if gate is not None:
                            gate.release()
                            if not self.quotas.active[keys[0]]:
                                self.principal_slots.pop(keys[0], None)
                if not unresolved and _on_released is not None:
                    _on_released()

        dispatch_started = False

        async def dispatch():
            nonlocal dispatch_started
            dispatch_started = True
            submitted, acquired = False, False
            try:
                if gate is not None:
                    while not gate.acquire(blocking=False):
                        remaining = expires - time.monotonic()
                        if cancel.is_set() or remaining <= 0:
                            raise Unavailable("principal queue expired before execution")
                        await asyncio.sleep(min(0.01, remaining))
                    acquired = True
                if cancel.is_set() or expires <= time.monotonic():
                    raise Unavailable("registry operation expired before submission")
                native = asyncio.get_running_loop().run_in_executor(
                    self.executor, context.run, work
                )
                submitted = True
                return await asyncio.shield(native)
            except BaseException:
                if not submitted:
                    release_pending(acquired)
                else:
                    cancel.set()
                raise

        future = asyncio.create_task(dispatch())

        # Drain a late exception after the request has gone away. The worker,
        # rather than this callback/the cancelled request, releases admission.
        def finished(value):
            if value.cancelled():
                if not dispatch_started:
                    release_pending(False)
            else:
                value.exception()

        future.add_done_callback(finished)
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
LIMITS = {
    "authority": (4, 5.0),
    "control": (2, 30.0),
    "lifecycle": (4, 120.0),
    "revalidate": (4, 5.0),
    "maintenance": (1, 120.0),
}
QUEUES = {"authority": 16, "control": 0, "lifecycle": 0, "revalidate": 32, "maintenance": 0}
QUOTAS = (2, 16, 12, 20.0)
PRINCIPAL_QUEUE = 6
LOGIN: work_limits.LoginAdmission | None = None
CLOSING = False


def configure(config):
    global QUOTAS, LOGIN, PRINCIPAL_QUEUE, CLOSING
    with POOL_LOCK:
        if any(pool.snapshot()["admitted"] for pool in POOLS.values()) or (LOGIN and LOGIN.futures):
            raise WorkspaceError("registry workers must drain before reconfiguration")
        for pool in POOLS.values():
            pool.close()
        POOLS.clear()
        CLOSING = False
        LOGIN = None
        work_limits.INPUT.clear()
        PRINCIPAL_QUEUE = config.registry_principal_queue_limit
        work_limits.PROJECT, work_limits.HUB = config.project, config.hub
        QUOTAS = (
            config.registry_principal_limit,
            config.registry_project_limit,
            config.registry_service_limit,
            config.registry_principal_rate,
        )
        QUEUES["authority"] = config.registry_queue_limit
        LIMITS.update(
            authority=(config.registry_workers, config.registry_timeout_seconds),
            control=(config.registry_control_workers, config.registry_mutation_timeout_seconds),
            lifecycle=(
                config.registry_lifecycle_workers,
                config.registry_lifecycle_timeout_seconds,
            ),
            revalidate=(config.registry_revalidation_workers, config.registry_timeout_seconds),
            maintenance=(1, config.registry_lifecycle_timeout_seconds),
        )


async def run(function, *args, lane=None, timeout=None, **kwargs):
    identity = work_limits.ACTIVE.get() or work_limits.Identity(
        work_limits.PROJECT, work_limits.HUB, "@system", "maintenance"
    )
    lane = lane or identity.lane
    with POOL_LOCK:
        if CLOSING:
            raise web.HTTPError(503, "Registry admission closed")
        if lane not in LIMITS:
            raise ValueError("unknown registry worker lane")
        if lane not in POOLS:
            principal, project, service, rate = QUOTAS
            if lane in {"control", "lifecycle", "maintenance"}:
                principal = 1
            if lane == "revalidate":
                # Ten live viewers can overlap identity refresh, widget/audit
                # and stream checks with a new browser's asset burst. Keep this
                # reserve independent of ordinary project/service admission;
                # its physical queue and per-principal running cap stay finite.
                capacity = LIMITS[lane][0] + QUEUES[lane]
                project, service, rate = max(project, capacity), max(service, capacity), rate * 4
            waiting = PRINCIPAL_QUEUE if lane in {"authority", "revalidate"} else 0
            if lane == "revalidate":
                waiting = max(waiting, 16)
            POOLS[lane] = Workers(
                *LIMITS[lane],
                lane,
                queue=QUEUES[lane],
                quotas=work_limits.Quotas(
                    principal + waiting,
                    project,
                    service,
                    rate,
                    burst_seconds=8 if lane == "revalidate" else 2,
                ),
                principal_workers=principal,
            )
        pool = POOLS[lane]
    try:
        return await pool.run(
            partial(function, *args, **kwargs), timeout=timeout, identity=identity
        )
    except work_limits.Limited:
        raise web.HTTPError(429, "Authority work limit exceeded") from None
    except (Busy, Unavailable):
        raise web.HTTPError(503, "Registry operation busy or unresolved") from None


def close():
    global CLOSING
    with POOL_LOCK:
        CLOSING = True
        for pool in POOLS.values():
            pool.close()
        if LOGIN is not None:
            LOGIN.closed = True


async def drain(timeout=5.0):
    """Stop admission and let healthy native work finish before shutdown signals.

    Cancelling a healthy reconciliation immediately would enter its native
    fail-closed container removal path, defeating Hub's resume-on-restart policy.
    Unresponsive work still receives cancellation after this bounded grace.
    """
    global CLOSING
    with POOL_LOCK:
        CLOSING = True
        pools = list(POOLS.values())
        for pool in pools:
            with pool.lock:
                pool.closed = True
        if LOGIN is not None:
            LOGIN.closed = True
    expires = asyncio.get_running_loop().time() + timeout
    while any(pool.snapshot()["admitted"] for pool in pools) or (LOGIN and LOGIN.futures):
        remaining = expires - asyncio.get_running_loop().time()
        if remaining <= 0:
            break
        await asyncio.sleep(min(0.01, remaining))


async def authenticate(factory):
    global LOGIN
    if CLOSING:
        raise web.HTTPError(503, "Login admission closed")
    if LOGIN is None:
        LOGIN = work_limits.LoginAdmission()
    identity = work_limits.ACTIVE.get() or work_limits.Identity(
        work_limits.PROJECT, work_limits.HUB, "@login", "authentication"
    )
    try:
        return await LOGIN.run(factory, identity)
    except work_limits.Limited:
        raise web.HTTPError(429, "Login capacity exceeded") from None
    except TimeoutError:
        raise web.HTTPError(503, "Login deadline exceeded") from None
