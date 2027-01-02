"""Killable DNS/SDK calls using private sockets and bounded process ownership."""

from __future__ import annotations

import json
import os
import select
import signal
import socket
import struct
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path
from threading import BoundedSemaphore
from typing import Any, cast

from jobs.common.data_access.deadline import Deadline
from jobs.common.data_access.models import ConfigurationError, ConnectionError, ReadCleanupError

MAX_MESSAGE = 1048576
SLOTS = BoundedSemaphore(8)
UNRESOLVED: dict[int, subprocess.Popen] = {}


class WindowsJob:
    """Attach before sending work; closing the job kills SDK child processes."""

    def __init__(self, process):
        import ctypes
        from ctypes import wintypes

        class Basic(ctypes.Structure):
            _fields_ = [
                ("process_time", ctypes.c_int64),
                ("job_time", ctypes.c_int64),
                ("flags", wintypes.DWORD),
                ("minimum", ctypes.c_size_t),
                ("maximum", ctypes.c_size_t),
                ("process_limit", wintypes.DWORD),
                ("affinity", ctypes.c_size_t),
                ("priority", wintypes.DWORD),
                ("scheduling", wintypes.DWORD),
            ]

        class Io(ctypes.Structure):
            _fields_ = [
                (name, ctypes.c_uint64)
                for name in (
                    "read_ops",
                    "write_ops",
                    "other_ops",
                    "read_bytes",
                    "write_bytes",
                    "other_bytes",
                )
            ]

        class Limits(ctypes.Structure):
            _fields_ = [
                ("basic", Basic),
                ("io", Io),
                ("process_memory", ctypes.c_size_t),
                ("job_memory", ctypes.c_size_t),
                ("peak_process", ctypes.c_size_t),
                ("peak_job", ctypes.c_size_t),
            ]

        self.api = cast(Any, ctypes).WinDLL("kernel32", use_last_error=True)
        self.api.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        self.api.CreateJobObjectW.restype = wintypes.HANDLE
        self.api.SetInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        self.api.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        self.api.CloseHandle.argtypes = [wintypes.HANDLE]
        self.api.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        self.api.QueryInformationJobObject.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.c_void_p,
        ]
        self.handle = self.api.CreateJobObjectW(None, None)
        if not self.handle:
            raise OSError("private worker job unavailable")
        limits = Limits()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self.api.SetInformationJobObject(
            self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)
        ):
            self.close()
            raise OSError("private worker containment unavailable")
        if not self.api.AssignProcessToJobObject(self.handle, int(process._handle)):
            self.close()
            raise OSError("private worker containment unavailable")

    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None

    def stop(self, expires: float) -> None:
        import ctypes
        from ctypes import wintypes

        class Accounting(ctypes.Structure):
            _fields_ = [
                ("user_time", ctypes.c_int64),
                ("kernel_time", ctypes.c_int64),
                ("period_user", ctypes.c_int64),
                ("period_kernel", ctypes.c_int64),
                ("faults", wintypes.DWORD),
                ("total", wintypes.DWORD),
                ("active", wintypes.DWORD),
                ("terminated", wintypes.DWORD),
            ]

        try:
            if not self.api.TerminateJobObject(self.handle, 1):
                raise OSError("private worker termination unavailable")
            while time.monotonic() < expires:
                state = Accounting()
                if not self.api.QueryInformationJobObject(
                    self.handle, 1, ctypes.byref(state), ctypes.sizeof(state), None
                ):
                    raise OSError("private worker termination readback unavailable")
                if state.active == 0:
                    return
                time.sleep(min(0.005, max(0, expires - time.monotonic())))
            raise subprocess.TimeoutExpired("private read job", 0)
        finally:
            self.close()


def exchange(
    channel: socket.socket, payload: dict, deadline: Deadline, expires_at: float | None = None
) -> dict:
    def remaining() -> float:
        value = deadline.remaining()
        if expires_at is not None:
            value = min(value, expires_at - time.monotonic())
            if value <= 0:
                raise ConnectionError("database endpoint resolution exceeded its connection budget")
        return value

    encoded = json.dumps(payload).encode()
    if len(encoded) > MAX_MESSAGE:
        raise ConfigurationError("private read-helper request exceeds its bound")
    channel.setblocking(False)
    outgoing = memoryview(struct.pack("!I", len(encoded)) + encoded)
    while outgoing:
        deadline.check()
        if select.select([], [channel], [], min(0.01, remaining()))[1]:
            sent = channel.send(outgoing)
            if not sent:
                raise EOFError
            outgoing = outgoing[sent:]
    result = bytearray()
    expected = 4
    while len(result) < expected:
        deadline.check()
        if select.select([channel], [], [], min(0.01, remaining()))[0]:
            data = channel.recv(min(65536, expected - len(result)))
            if not data:
                raise EOFError
            result.extend(data)
            if len(result) == 4 and expected == 4:
                size = struct.unpack("!I", result)[0]
                if not 0 < size <= MAX_MESSAGE:
                    raise ConfigurationError("private read-helper response exceeds its bound")
                expected += size
    deadline.check()
    remaining()
    return json.loads(result[4:])


def call(action: str, payload: dict, deadline: Deadline, *, expires_at: float | None = None):
    if action not in {"dns", "secret", "azure_identity"}:
        raise ConfigurationError("unregistered private read-helper action")
    deadline.check()
    if not SLOTS.acquire(blocking=False):
        raise ConfigurationError("private read-helper capacity exhausted")
    try:
        parent, child = socket.socketpair()
    except BaseException:
        SLOTS.release()
        raise
    process = None
    job = None
    reaped = True
    try:
        script = Path(__file__).resolve().parents[1] / "read_worker.py"
        executable = sys.executable
        options: dict = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        if os.name == "nt":
            if sys.prefix != sys.base_prefix:
                # Match CPython's Windows multiprocessing spawn: a venv's
                # redirector changes the PID and breaks duplicated sockets.
                executable = cast(Any, sys)._base_executable
                options["env"] = dict(os.environ, __PYVENV_LAUNCHER__=sys.executable)
            options.update(
                stdin=subprocess.PIPE, creationflags=cast(Any, subprocess).CREATE_NO_WINDOW
            )
            argument = "share"
        else:
            options.update(
                stdin=subprocess.DEVNULL, pass_fds=(child.fileno(),), start_new_session=True
            )
            argument = str(child.fileno())
        process = subprocess.Popen([executable, "-I", str(script), argument], **options)
        reaped = False
        if os.name == "nt":
            job = WindowsJob(process)
            # A new empty pipe receives only the fixed-size socket descriptor.
            # No SDK runs before this containment handshake and work request.
            shared = cast(Any, child).share(process.pid).hex().encode() + b"\n"
            if len(shared) > 2048:
                raise ConfigurationError("private socket descriptor exceeds its bound")
            assert process.stdin is not None
            process.stdin.write(shared)
            process.stdin.close()
        child.close()
        request = {
            **payload,
            "action": action,
            "expires": min(
                deadline.expires, expires_at if expires_at is not None else deadline.expires
            ),
        }
        with deadline.operation("dns" if action == "dns" else "credentials"):
            response = exchange(parent, request, deadline, expires_at)
            if response.get("status") != "ok" or "value" not in response:
                raise ConfigurationError("private read-helper operation unavailable")
            return response["value"]
    finally:
        child.close()
        parent.close()
        if process is not None:
            expires = min(
                deadline.finish,
                deadline.cleanup_end if deadline.cleanup_end is not None else deadline.finish,
                time.monotonic() + deadline.reserve,
                time.monotonic() + 0.25,
            )
            job_stopped = True
            group_unverified = False
            if job is not None:
                try:
                    job.stop(expires)
                except (OSError, subprocess.TimeoutExpired):
                    job_stopped = False
            elif os.name != "nt":
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                except PermissionError:
                    # Darwin may reject a signal to an already exited group
                    # leader. Reap it, then require absence of the whole group;
                    # a real permission/containment failure stays unresolved.
                    group_unverified = True
            else:
                with suppress(OSError):
                    process.kill()
            # Never use an unbounded wait/communicate or leave pipe-reader
            # threads running. An unresolved kill retains its capacity slot.
            budget = max(0.001, expires - time.monotonic())
            try:
                process.wait(timeout=budget)
                reaped = job_stopped
                if group_unverified:
                    reaped = False
                    try:
                        os.killpg(process.pid, 0)
                    except ProcessLookupError:
                        reaped = True
                    except OSError:
                        pass
            except subprocess.TimeoutExpired:
                pass
            if not reaped:
                UNRESOLVED[process.pid] = process
        if reaped:
            SLOTS.release()
        else:
            deadline.unresolved()
            raise ReadCleanupError("private read-helper cleanup unresolved; capacity remains held")
