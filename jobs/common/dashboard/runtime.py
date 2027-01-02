"""Governed immutable-input queries with one bounded in-flight query per viewer."""

from __future__ import annotations

import fcntl
import json
import os
import select
import signal
import subprocess
import sys
import time
import uuid
from contextlib import nullcontext, suppress
from pathlib import Path

import httpx

from jobs.common.analysis import AnalysisPolicy
from jobs.common.dashboard.descriptor import SOURCE, settings
from jobs.common.dashboard.parameters import validate
from jobs.common.research.models import ResearchError


def permission(event=None, query=None, *, client=None, deadline_at=None):
    body, claims, _ = settings()
    if "candidate" in body:
        # Only the root-written, read-only candidate descriptor selects this
        # path. Native SQL binds this short lease to the app's own data login;
        # neither an environment flag nor a browser can create probe authority.
        from jobs.common.data_access.incremental import StateStore

        policy = AnalysisPolicy.from_env()
        assert policy.governance is not None
        store = StateStore(policy.governance.authority, os.environ)
        try:
            if store.connection.execute(
                "SELECT dashboard_probe_authorize(%s)", (body["candidate"],)
            ).fetchone() != (True,):
                raise ResearchError("dashboard candidate permission unavailable")
        finally:
            store.close()
        return body, claims
    binding = body["binding"]
    transport = (
        httpx.Client(trust_env=False, timeout=2, follow_redirects=False)
        if client is None
        else nullcontext(client)
    )
    expires = deadline_at if deadline_at is not None else time.monotonic() + 2
    with transport as active_client:
        for attempt in range(3):
            remaining = expires - time.monotonic()
            if remaining <= 0:
                raise ResearchError("dashboard permission deadline exceeded")
            reply = active_client.request(
                "POST" if event else "GET",
                os.environ["JUPYTERHUB_API_URL"].rstrip("/")
                + f"/dashboards/{binding['app']}/authorize",
                params={"session": claims["session_id"]},
                headers={"Authorization": "token " + os.environ["JUPYTERHUB_API_TOKEN"]},
                json={"event": event, "query": query} if event else None,
                timeout=min(5, remaining),
            )
            # Admission can reject a burst before authority runs. Retry only
            # that unavailable status, with the same idempotent event identity
            # and original total deadline. Every attempt checks fresh SQL rights.
            if reply.status_code == 503 and attempt < 2:
                remaining = expires - time.monotonic()
                if remaining <= 0:
                    raise ResearchError("dashboard permission deadline exceeded")
                time.sleep(min(0.05 * (attempt + 1), remaining))
                continue
            if reply.status_code != 200 or reply.json() != binding | {"account": body["account"]}:
                raise ResearchError("dashboard permission unavailable")
            break
    return body, claims


def bounded_reply(stream, deadline):
    # A readable pipe may contain only part of a line. Buffered readline()
    # would then block beyond the query deadline if the worker hangs mid-reply.
    raw = bytearray()
    while b"\n" not in raw:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([stream], [], [], remaining)[0]:
            raise ResearchError("dashboard query timed out")
        chunk = os.read(stream.fileno(), 32769 - len(raw))
        if not chunk:
            raise ResearchError("dashboard data unavailable")
        raw.extend(chunk)
        if len(raw) > 32768:
            raise ResearchError("dashboard result exceeds its bounded reply")
    if not raw.endswith(b"\n"):
        raise ResearchError("dashboard data unavailable")
    return bytes(raw)


class Context:
    def __init__(self):
        self.body, self.claims, self.release = settings()
        self.worker = None
        self.provenance = {
            "state": "pinned_inputs",
            "release": self.body["binding"]["release"],
            "code_tree_hash": self.release.manifest.code.code_tree_hash,
            "known_at": self.release.manifest.request.known_at.isoformat(),
            "inputs": [
                {
                    "dataset": pin.dataset,
                    "snapshot": pin.snapshot_id,
                    "revision": pin.source_revision,
                }
                for pin in self.release.manifest.inputs
            ],
            "notice": self.release.state_notice,
        }

    def close(self):
        if self.worker is not None:
            with suppress(ProcessLookupError):
                os.killpg(self.worker.pid, signal.SIGKILL)
            self.worker.wait(timeout=5)
            for stream in (self.worker.stdin, self.worker.stdout):
                if stream is not None:
                    stream.close()
            self.worker = None

    def query(self, parameters):
        validate(
            parameters, self.release.parameter_schema, byte_limit=self.release.limits.widget_bytes
        )
        deadline = time.monotonic() + self.release.limits.query_seconds
        fd = os.open("/scratch/dashboard-query.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ResearchError("dashboard is busy") from None
            if self.worker is None or self.worker.poll() is not None:
                self.close()
                self.worker = subprocess.Popen(
                    [sys.executable, "-m", "jobs.common.dashboard.runtime", "--query-worker"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                    cwd=SOURCE,
                )
            identifier = uuid.uuid4().hex
            assert self.worker.stdin is not None and self.worker.stdout is not None
            self.worker.stdin.write(
                (
                    json.dumps({"id": identifier, "parameters": parameters, "deadline": deadline})
                    + "\n"
                ).encode()
            )
            self.worker.stdin.flush()
            # The subprocess's own signal deadline also bounds computation. The
            # parent kills its whole process group on any missing/invalid reply.
            raw = bounded_reply(self.worker.stdout, deadline)
            result = json.loads(raw)
            if result.get("id") != identifier or set(result) != {"id", "metrics"}:
                raise ResearchError("dashboard data unavailable")
            if time.monotonic() > deadline:
                raise ResearchError("dashboard query timed out")
            return result["metrics"]
        except Exception:
            self.close()
            raise
        finally:
            os.close(fd)


def _query_worker(client):
    from contextlib import redirect_stderr, redirect_stdout

    from jobs.common.data_access.connection_scope import connections
    from jobs.common.research.runner import evaluate

    _, _, release = settings()
    policy = AnalysisPolicy.from_env()
    if policy.principal != "dashboard_" + release.app or any(
        grant.timeout_seconds > release.limits.query_seconds for grant in policy.grants.values()
    ):
        raise ResearchError("dashboard data policy exceeds its reviewed envelope")

    def expired(*_):
        raise TimeoutError

    from jobs.common.dashboard.timings import FAILURE_KINDS, TimingLog

    timings = TimingLog() if os.environ.get("RP_DASHBOARD_PROFILE") == "1" else None
    signal.signal(signal.SIGALRM, expired)
    while raw := sys.stdin.buffer.readline(32769):
        if len(raw) > 32768 or not raw.endswith(b"\n"):
            return 1
        message = json.loads(raw)
        started, cpu, started_unix = time.monotonic(), time.process_time(), time.time()
        phase = "validation"
        try:
            validate(message["parameters"], release.parameter_schema)
            remaining = message["deadline"] - time.monotonic()
            if not 0 < remaining <= release.limits.query_seconds:
                raise TimeoutError
            signal.setitimer(signal.ITIMER_REAL, remaining)
            phase = "start_authority"
            permission(
                "query_started", message["id"], client=client, deadline_at=message["deadline"]
            )
            authorized = time.monotonic()
            request = release.manifest.request.model_copy(
                update={
                    "actor": policy.principal,
                    "parameters": message["parameters"],
                    "cache_mode": "bypass",
                }
            )
            phase = "evaluation"
            with (
                connections(),
                Path(os.devnull).open("w") as sink,
                redirect_stdout(sink),
                redirect_stderr(sink),
            ):
                metrics = evaluate(request, SOURCE, release.manifest.code, cache_mode="bypass")
            evaluated = time.monotonic()
            phase = "finish_authority"
            permission(
                "query_finished", message["id"], client=client, deadline_at=message["deadline"]
            )
            finished = time.monotonic()
            if timings is not None:
                timings.record(
                    message["id"],
                    {
                        "start_authority_seconds": authorized - started,
                        "evaluation_seconds": evaluated - authorized,
                        "finish_authority_seconds": finished - evaluated,
                        "worker_total_seconds": finished - started,
                        "worker_cpu_seconds": time.process_time() - cpu,
                        "worker_start_unix_seconds": started_unix,
                        "worker_finish_unix_seconds": time.time(),
                    },
                )
            result = {"id": message["id"], "metrics": metrics}
        except Exception as error:
            if timings is not None:
                kind = type(error).__name__
                timings.failure(
                    message.get("id"),
                    phase,
                    kind if kind in FAILURE_KINDS else "Unavailable",
                    time.monotonic() - started,
                )
            result = {"id": message.get("id"), "unavailable": True}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        sys.stdout.write(json.dumps(result, allow_nan=False) + "\n")
        sys.stdout.flush()
    return 0


def query_worker():
    # Transport reuse retains no authority decision. Every request still
    # authenticates and rechecks the exact viewer/session/release at the Hub.
    with httpx.Client(
        trust_env=False,
        timeout=2,
        follow_redirects=False,
        limits=httpx.Limits(max_connections=1, max_keepalive_connections=1, keepalive_expiry=30),
    ) as client:
        return _query_worker(client)


def context():
    # Published applications always need the root descriptor. Private author
    # preview uses the existing research API explicitly, never this authority.
    return Context()


if __name__ == "__main__":
    if sys.argv[1:] != ["--query-worker"]:
        raise SystemExit("fixed dashboard query worker only")
    raise SystemExit(query_worker())
