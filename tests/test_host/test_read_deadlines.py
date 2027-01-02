"""Native private-worker bounds: Windows jobs and POSIX process groups."""

from __future__ import annotations

import json
import os
import socket
import struct
import threading
import time
from pathlib import Path

import pytest

from jobs.common.data_access import QueryCancelled, QueryTimeout, deadline, opaque

FAULT = Path(__file__).resolve().parents[1] / "fixtures" / "read_deadline_worker.py"


@pytest.fixture
def faulty_worker(monkeypatch, tmp_path):
    processes = []
    launch = opaque.subprocess.Popen
    marker = tmp_path / "worker.json"
    monkeypatch.setenv("JARVIS_TEST_READ_MARKER", str(marker))

    def create(command, **kwargs):
        assert command[1] == "-I" and command[2].endswith("read_worker.py")
        child = launch([*command[:2], str(FAULT), *command[3:]], **kwargs)
        processes.append(child)
        return child

    monkeypatch.setattr(opaque.subprocess, "Popen", create)
    return processes, marker


@pytest.mark.parametrize("mode", ["dns", "credentials", "partial", "descendant"])
def test_stalled_private_calls_are_killed_reaped_and_never_return_late_values(
    faulty_worker, monkeypatch, mode, record_property
):
    processes, marker = faulty_worker
    monkeypatch.setenv("JARVIS_TEST_READ_FAULT", mode)
    threads = {thread.ident for thread in threading.enumerate()}
    started = time.monotonic()
    with pytest.raises(QueryTimeout), deadline.scope(0.6) as budget:
        opaque.call(
            "dns" if mode == "dns" else "secret",
            {
                "host": "fixture.invalid",
                "port": 5432,
                "provider": "gcp",
                "reference": "synthetic",
                "env": {},
            },
            budget,
        )
    elapsed = time.monotonic() - started
    record_property("read_elapsed_seconds", elapsed)
    assert elapsed < 1.2
    assert len(processes) == 1 and processes[0].poll() is not None
    assert not opaque.UNRESOLVED
    assert {thread.ident for thread in threading.enumerate()} <= threads
    assert marker.exists(), "fault must enter the real child before its deadline"
    if marker.exists():
        observed = json.loads(marker.read_text())
        assert observed["pid"] == processes[0].pid
        if "child" in observed:
            if os.name == "nt":
                # A new process with this PID must be absent or terminal after
                # the Job Object closes, rather than just its worker parent.
                import ctypes
                from ctypes import wintypes
                from typing import Any, cast

                api = cast(Any, ctypes).WinDLL("kernel32", use_last_error=True)
                api.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
                api.OpenProcess.restype = wintypes.HANDLE
                api.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
                api.CloseHandle.argtypes = [wintypes.HANDLE]
                handle = api.OpenProcess(0x1000, False, observed["child"])
                if handle:
                    try:
                        code = wintypes.DWORD()
                        assert api.GetExitCodeProcess(handle, ctypes.byref(code))
                        assert code.value != 259  # STILL_ACTIVE
                    finally:
                        api.CloseHandle(handle)
            else:
                proc = Path(f"/proc/{observed['child']}/stat")
                if proc.exists():
                    assert proc.read_text().split()[2] == "Z"
                else:
                    with pytest.raises(ProcessLookupError):
                        os.kill(observed["child"], 0)


def test_cancellation_before_private_credential_reply_reaps_the_worker(faulty_worker, monkeypatch):
    processes, _ = faulty_worker
    monkeypatch.setenv("JARVIS_TEST_READ_FAULT", "credentials")
    cancelled = threading.Event()
    trigger = threading.Thread(target=lambda: (time.sleep(0.15), cancelled.set()))
    trigger.start()
    try:
        started = time.monotonic()
        with pytest.raises(QueryCancelled), deadline.scope(2, cancelled) as budget:
            opaque.call("secret", {"provider": "gcp", "reference": "synthetic", "env": {}}, budget)
        assert time.monotonic() - started < 0.7
        assert all(process.poll() is not None for process in processes)
    finally:
        trigger.join(timeout=1)
        assert not trigger.is_alive()


def test_partial_frame_does_not_turn_readability_into_an_unbounded_receive():
    parent, child = socket.socketpair()
    try:
        child.sendall(struct.pack("!I", 1000) + b"{")
        started = time.monotonic()
        with pytest.raises(QueryTimeout), deadline.scope(0.05) as budget:
            opaque.exchange(parent, {"action": "dns"}, budget)
        assert time.monotonic() - started < 0.3
    finally:
        parent.close()
        child.close()


def test_nested_read_budget_never_renews_the_outer_deadline():
    with deadline.scope(1) as outer, deadline.scope(30) as inner:
        assert inner.finish == outer.finish
        assert inner.work_end == outer.work_end
        assert inner.cancelled is outer.cancelled


def test_cleanup_has_only_the_original_reserved_time(monkeypatch):
    from types import SimpleNamespace

    now = [0.0]
    monkeypatch.setattr(deadline, "time", SimpleNamespace(monotonic=lambda: now[0]))
    budget = deadline.Deadline(10)
    assert budget.reserve == 1 and budget.work_end == 9 and budget.finish == 10
    now[0] = 9.01
    with pytest.raises(QueryTimeout):
        budget.check()
    with budget.cleanup():
        assert 0.98 < budget.remaining() < 1
        now[0] = 10.01
        with pytest.raises(QueryTimeout):
            budget.check()


def test_private_helpers_use_the_same_deadline_and_recover_all_capacity():
    for _ in range(10):
        with deadline.scope(2) as budget:
            assert opaque.call("dns", {"host": "localhost", "port": 5432}, budget)
    assert not opaque.UNRESOLVED


def test_finalization_helper_can_use_only_the_original_cleanup_reserve():
    resolved = False
    with pytest.raises(QueryTimeout), deadline.scope(2) as budget:
        # Simulate entering finalization after the work cutoff, without a
        # scheduling-sensitive sleep. The public and reserved ends stay fixed.
        budget.work_end = time.monotonic() - 1
        budget.fail("timeout")
        with budget.cleanup():
            assert budget.expires == budget.cleanup_end <= budget.finish
            resolved = bool(opaque.call("dns", {"host": "localhost", "port": 5432}, budget))
    assert resolved
    assert not opaque.UNRESOLVED


def test_unverified_worker_reap_is_not_reported_as_a_clean_timeout(monkeypatch):
    import subprocess

    from jobs.common.data_access.models import ReadCleanupError

    launch = opaque.subprocess.Popen
    opened = []

    class Unobserved:
        def __init__(self, process):
            self.process = process

        def __getattr__(self, key):
            return getattr(self.process, key)

        def wait(self, timeout):
            raise subprocess.TimeoutExpired("synthetic lost readback", timeout)

    def create(*args, **kwargs):
        value = launch(*args, **kwargs)
        opened.append(value)
        return Unobserved(value)

    monkeypatch.setattr(opaque.subprocess, "Popen", create)
    monkeypatch.setattr(opaque, "exchange", lambda *_: {"status": "ok", "value": "synthetic"})
    try:
        with pytest.raises(ReadCleanupError), deadline.scope(2) as budget:
            opaque.call("dns", {"host": "localhost", "port": 5432}, budget)
        assert opened[0].pid in opaque.UNRESOLVED
        assert budget.metrics()["cleanup_verified"] is False
    finally:
        # The actual process was killed; only its simulated readback failed.
        # Release its retained slot only after this separate verified wait.
        for process in opened:
            process.wait(timeout=1)
            if opaque.UNRESOLVED.pop(process.pid, None) is not None:
                opaque.SLOTS.release()
