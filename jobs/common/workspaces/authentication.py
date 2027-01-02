"""Finite executors for the maintained JupyterHub 6.3 PAM callback contract."""

from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore, Lock
from types import SimpleNamespace

from tornado.web import HTTPError

from jobs.common.workspaces import work_limits


class NativeCalls:
    def __init__(self, count, name):
        self.executor = ThreadPoolExecutor(count, thread_name_prefix=name)
        self.slots = BoundedSemaphore(count)
        self.quotas = work_limits.Quotas(min(2, count), count, count, 20)
        self.lock = Lock()
        self.closed = False

    def submit(self, function, identity, *args):
        with self.lock:
            if self.closed or not self.slots.acquire(blocking=False):
                raise HTTPError(429, "PAM capacity exceeded")
            try:
                keys = self.quotas.admit(identity)
            except work_limits.Limited:
                self.slots.release()
                raise HTTPError(429, "PAM work limit exceeded") from None
        try:
            future = self.executor.submit(function, *args)
        except BaseException:
            with self.lock:
                self.quotas.release(keys)
                self.slots.release()
            raise

        def finished(_):
            # This is the real concurrent future, not the abandoned request.
            with self.lock:
                self.quotas.release(keys)
                self.slots.release()

        future.add_done_callback(finished)
        return future

    def shutdown(self, wait=True, **kwargs):
        with self.lock:
            self.closed = True
        self.executor.shutdown(wait=wait, **kwargs)


class PAMExecutor:
    def __init__(self):
        self.normal = NativeCalls(4, "jarvis-pam")
        self.cleanup = NativeCalls(2, "jarvis-pam-cleanup")

    def submit(self, function, authenticator, subject, context):
        name = function.__name__
        if name in {"authenticate", "is_admin"}:
            principal = context.get("username", context.get("name", "@login"))
            # The pinned callbacks need only remote_ip for failure logging.
            subject = (
                None
                if subject is None
                else SimpleNamespace(request=SimpleNamespace(remote_ip=subject.request.remote_ip))
            )
            context = dict(context)
        elif name in {"pre_spawn_start", "post_spawn_stop"}:
            principal = subject.name  # snapshot Hub ORM state on its owner
            subject, context = SimpleNamespace(name=principal), None
        else:
            raise RuntimeError("unsupported maintained PAM callback")
        identity = work_limits.ACTIVE.get() or work_limits.Identity(
            work_limits.PROJECT, work_limits.HUB, principal, "authentication"
        )
        pool = self.cleanup if name == "post_spawn_stop" else self.normal
        return pool.submit(function, identity, authenticator, subject, context)

    def shutdown(self, wait=True, **kwargs):
        self.normal.shutdown(wait=wait, **kwargs)
        self.cleanup.shutdown(wait=wait, **kwargs)
