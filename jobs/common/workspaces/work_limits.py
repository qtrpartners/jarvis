"""Finite authority admission and token buckets; all mutation occurs under a lane lock."""

from __future__ import annotations

import asyncio
import time
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class Identity:
    project: str
    hub: str
    principal: str
    service: str
    lane: str = "authority"


ACTIVE: ContextVar[Identity | None] = ContextVar("authority_work_identity", default=None)
PROJECT, HUB = "unconfigured", "unconfigured"


@contextmanager
def scope(principal, service, *, inherit=False, lane="authority"):
    if inherit and ACTIVE.get() is not None:
        yield
        return
    token = ACTIVE.set(Identity(PROJECT, HUB, principal, service, lane))
    try:
        yield
    finally:
        ACTIVE.reset(token)


class Limited(Exception):
    """A principal/project/service admission or rate bound was reached."""


class Quotas:
    def __init__(
        self,
        principal: int,
        project: int,
        service: int,
        rate: float,
        *,
        clock=None,
        burst_seconds=2,
    ):
        if not 0 < burst_seconds <= 8:
            raise ValueError("invalid authority burst bound")
        self.limits = principal, project, service
        self.rates = rate, rate * 10, rate * 5
        self.burst_seconds = burst_seconds
        self.active: Counter = Counter()
        self.buckets: dict[tuple, tuple[float, float, float]] = {}
        self.maximum = 1024
        self.clock = clock or time.monotonic

    def keys(self, identity):
        return (
            ("principal", identity.project, identity.hub, identity.principal),
            ("project", identity.project),
            ("service", identity.project, identity.hub, identity.service),
        )

    def admit(self, identity: Identity | None):
        if identity is None:
            return ()
        keys, now = self.keys(identity), self.clock()
        missing = sum(key not in self.buckets for key in keys)
        if len(self.buckets) + missing > self.maximum:
            # Never evict a live or depleted bucket to reset an attacker's rate.
            for key, (tokens, stamp, rate) in list(self.buckets.items()):
                if (
                    not self.active[key]
                    and tokens + (now - stamp) * rate >= rate * self.burst_seconds
                ):
                    del self.buckets[key]
            if len(self.buckets) + missing > self.maximum:
                raise Limited("authority identity budget exhausted")
        updates = []
        for key, count, rate in zip(keys, self.limits, self.rates, strict=True):
            if self.active[key] >= count:
                raise Limited("authority concurrency limit exceeded")
            tokens, stamp, _ = self.buckets.get(key, (rate * self.burst_seconds, now, rate))
            tokens = min(rate * self.burst_seconds, tokens + (now - stamp) * rate)
            if tokens < 1:
                raise Limited("authority request rate exceeded")
            updates.append((key, tokens - 1, rate))
        for key, tokens, rate in updates:
            self.buckets[key] = tokens, now, rate
            self.active[key] += 1
        return keys

    def release(self, keys):
        for key in keys:
            self.active[key] -= 1
            if not self.active[key]:
                del self.active[key]


INPUT: dict[str, Quotas] = {}


@contextmanager
def decoding(size):
    identity = ACTIVE.get()
    if identity is None:
        yield
        return
    kind = "revalidate" if identity.lane == "revalidate" else "large" if size > 8192 else "small"
    if kind not in INPUT:
        INPUT[kind] = Quotas(1, 128, 128, {"large": 2, "small": 20, "revalidate": 40}[kind])
    quota = INPUT[kind]
    keys = quota.admit(identity)
    try:
        yield
    finally:
        quota.release(keys)


class LoginAdmission:
    """Bound maintained async/PAM authentication before it submits native work.

    Shield the maintained future so an abandoned caller cannot free a permit
    while a credential RPC/PAM thread is still running.
    """

    def __init__(self, count=4, timeout=30):
        self.count, self.timeout = count, timeout
        self.quotas = Quotas(2, count, count, 20)
        self.futures = set()
        self.closed = False

    async def run(self, factory, identity):
        if self.closed or len(self.futures) >= self.count:
            raise Limited("login capacity exhausted")
        keys = self.quotas.admit(identity)
        try:
            future = asyncio.ensure_future(factory())
        except BaseException:
            self.quotas.release(keys)
            raise
        self.futures.add(future)

        def finished(value):
            self.futures.remove(value)
            self.quotas.release(keys)
            if not value.cancelled():
                value.exception()

        future.add_done_callback(finished)
        async with asyncio.timeout(self.timeout):
            return await asyncio.shield(future)
