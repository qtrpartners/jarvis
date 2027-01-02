"""Independent, stop/cancel-only repair supervisor; never starts or activates.

The live entry point uses GCS state and its own GCE identity on a separate VM.
It does not inherit the operator's PID, SSH sockets, keys or process session.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

from scripts.maintenance_cloud_adapter import ROLES, CloudAdapter, active
from scripts.maintenance_cloud_io import FileState, GCSState, GoogleJSON, canonical, digest


def pulse(adapter, identity, kind):
    at = adapter.clock()
    slot = int(at // 5)
    name = f"{kind}-{slot}.json"
    value = {
        "scope_sha256": adapter.scope_sha,
        # The slot names an immutable object; it is not the publication time.
        "at": at,
        ("supervisor_id" if kind == "heartbeat" else "controller_id"): identity,
    }
    existing = adapter.state.get(name)
    if existing is None:
        adapter.state.create(name, value)
    else:
        field = "supervisor_id" if kind == "heartbeat" else "controller_id"
        previous = existing.get("at")
        if not (
            set(existing) == set(value)
            and existing.get("scope_sha256") == adapter.scope_sha
            and existing.get(field) == identity
            and isinstance(previous, (int, float))
            and not isinstance(previous, bool)
            and slot * 5 <= previous < (slot + 1) * 5
            and previous <= adapter.clock()
        ):
            raise ValueError("Heartbeat slot belongs to another execution or time")
        # A second pulse in this slot retains the first publication timestamp.


class WorkerPulse:
    def __init__(self, adapter):
        self.adapter = adapter
        self.stop = threading.Event()
        self.error = None
        self.thread = threading.Thread(target=self.run, daemon=True)

    def run(self):
        while not self.stop.is_set():
            try:
                pulse(self.adapter, self.adapter.scope["controller_id"], "worker")
            except BaseException as error:
                self.error = error
                with contextlib.suppress(Exception):
                    self.adapter.abort("worker-heartbeat-failed")
                return
            self.stop.wait(5)

    def __enter__(self):
        pulse(self.adapter, self.adapter.scope["controller_id"], "worker")
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join(timeout=35)
        if self.thread.is_alive() or self.error is not None:
            raise RuntimeError("Worker heartbeat did not terminate cleanly")


class Supervisor:
    def __init__(self, adapter: CloudAdapter, identity: str, *, fallback=None):
        if identity != adapter.scope["supervisor_id"]:
            raise ValueError("Supervisor must run on its separately bound GCE VM")
        self.adapter, self.identity = adapter, identity
        self.fallback = fallback

    def contain(self, reason):
        a = self.adapter
        errors = []
        try:
            a.abort(reason)
        except Exception as error:
            errors.append("abort-state/" + type(error).__name__)

        def stop(role):
            try:
                a.stop_original(role)
            except Exception as error:
                found = ["stop/" + role + "/" + type(error).__name__]
                if self.fallback is not None:
                    try:
                        a.change_vm(role, "stop", cleanup_state=self.fallback)
                    except Exception as fallback_error:
                        found.append("emergency-stop/" + role + "/" + type(fallback_error).__name__)
                return found
            return []

        # Dispatch the independent stops without delaying owned-probe cancellation
        # behind three serial guest shutdowns.
        pool = ThreadPoolExecutor(max_workers=3)
        stops = [pool.submit(stop, role) for role in ROLES]
        submission = None
        try:
            submission = a.state.get("submit-probe.json")
        except Exception as error:
            errors.append("submission-state/" + type(error).__name__)
        if submission:
            try:
                owned = a.locate_owned_probe(submission["token"], submission["image"])
                if owned is not None:
                    try:
                        a.cancel_owned_probe(owned)
                    except FileExistsError:
                        # The repair process already owns cancellation; read, do not repeat it.
                        a.wait(lambda: not active(a.execution(owned)), cleanup=True)
            except Exception as error:
                errors.append("owned-probe/" + type(error).__name__)
        for stopped in stops:
            errors.extend(stopped.result())
        pool.shutdown(wait=True)
        verified = False
        observation = None
        try:
            observation = a.verify_containment()
            verified = True
        except Exception as error:
            errors.append("readback/" + type(error).__name__)
        result = {
            "scope_sha256": a.scope_sha,
            "reason": reason,
            "containment_verified": verified,
            "errors": errors,
            "observation": observation,
            "production_accepted": False,
        }
        try:
            a.state.create("supervisor-result.json", result)
        except Exception:
            if self.fallback is None:
                raise
            self.fallback.create("supervisor-result.json", result)
        return result

    def watch(self):
        a = self.adapter
        if not a.begin <= a.clock() < a.end:
            raise RuntimeError("Supervisor must arm inside the approved live lease")
        try:
            return self._watch()
        except (Exception, KeyboardInterrupt):
            return self.contain("supervisor-state-or-read-failure")

    def _watch(self):
        a = self.adapter
        a.state.create(
            "supervisor-ready.json",
            {"scope_sha256": a.scope_sha, "supervisor_id": self.identity, "at": a.clock()},
        )
        while a.clock() < a.end - 30:
            pulse(a, self.identity, "heartbeat")
            if a.state.get("abort.json") or a.state.get("candidate.json"):
                return self.contain("repair-completed-or-aborted")
            prepared = a.state.get("prepared.json")
            if prepared:
                if prepared.get("scope_sha256") != a.scope_sha:
                    raise ValueError("Foreign prepared state")
                beats = [
                    a.state.get(f"worker-{int(a.clock() // 5) - offset}.json")
                    for offset in range(10)
                ]
                live = any(
                    b
                    and b.get("scope_sha256") == a.scope_sha
                    and b.get("controller_id") == a.scope["controller_id"]
                    and 0 <= a.clock() - b["at"] <= 45
                    for b in beats
                )
                if not live:
                    return self.contain("worker-heartbeat-expired")
            a.sleep(5)
        return self.contain("lease-deadline")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", required=True, type=Path)
    parser.add_argument("--approval", required=True, type=Path)
    args = parser.parse_args()
    scope = json.loads(args.scope.read_text())
    fallback_root = Path("/run/jarvis-forward-supervisor") / scope["prefix"]
    fallback_root.mkdir(parents=True, mode=0o700)
    if fallback_root.resolve() != fallback_root:
        raise ValueError("Real private supervisor journal directory required")
    trace = fallback_root / "provider"
    trace.mkdir(mode=0o700)
    api = GoogleJSON(metadata=True, evidence=trace)
    state = GCSState(api, scope["state_bucket"], scope["prefix"])
    adapter = CloudAdapter(scope, json.loads(args.approval.read_text()), api, state, None)
    with urlopen(
        Request(
            "http://metadata.google.internal/computeMetadata/v1/instance/id",
            headers={"Metadata-Flavor": "Google"},
        ),
        timeout=5,
    ) as response:
        identity = response.read(128).decode()
    result = Supervisor(adapter, identity, fallback=FileState(fallback_root)).watch()
    # A separate non-capturing exporter avoids recursive trace generation. Only
    # this new private lease bucket is writable; no operator key is uploaded.
    exporter = GCSState(GoogleJSON(metadata=True), scope["state_bucket"], scope["prefix"])
    parts, records, size, count = [], [], 0, 0

    def export_part():
        if adapter.clock() >= adapter.cleanup_end - 120:
            raise TimeoutError("Trace export exhausted cleanup reserve")
        name = f"supervisor-trace-part-{len(parts)}.json"
        value = {"scope_sha256": adapter.scope_sha, "records": records}
        exporter.create(name, value)
        parts.append({"name": name, "sha256": digest(value), "records": len(records)})

    for path in sorted(trace.glob("*.json")):
        value = {"file": path.name, "value": json.loads(path.read_text())}
        length = len(canonical(value))
        if size + length > 1024**2 and records:
            export_part()
            records, size = [], 0
        records.append(value)
        size += length
        count += 1
    if records:
        export_part()
    exporter.create(
        "supervisor-trace-manifest.json",
        {
            "scope_sha256": adapter.scope_sha,
            "complete": True,
            "records": count,
            "parts": parts,
        },
    )
    print(
        json.dumps(
            {"containment_verified": result["containment_verified"], "production_accepted": False}
        )
    )
    if not result["containment_verified"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
