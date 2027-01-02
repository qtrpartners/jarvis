"""Loopback-only Google wire-contract service and separate-process fixtures."""

from __future__ import annotations

import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, build_opener

from scripts.maintenance_cloud_adapter import CloudAdapter
from scripts.maintenance_cloud_io import FileState, GoogleJSON
from scripts.maintenance_forward_repair import run
from scripts.maintenance_supervisor import Supervisor, WorkerPulse
from tests.test_scripts.test_maintenance_cloud_adapter import API, Clock


class FixtureOpener:
    def __init__(self, url):
        if not url.startswith("http://127.0.0.1:"):
            raise ValueError("Fixture permits loopback only")
        self.url = url
        self.opener = build_opener()

    def open(self, request, timeout):
        parsed = urlsplit(request.full_url)
        req = Request(
            self.url + parsed.path + ("?" + parsed.query if parsed.query else ""),
            data=request.data,
            method=request.get_method(),
            headers={
                "Authorization": "Bearer fixture-only",
                "X-Fixture-Host": parsed.hostname,
                "Content-Type": "application/json",
            },
        )
        return self.opener.open(req, timeout=min(timeout, 10))


def client(url):
    api = GoogleJSON()
    api.access_token = lambda: "fixture-only"
    api.opener = FixtureOpener(url)
    return api


class Server:
    def __init__(self, scope):
        self.api = API(scope)
        api = self.api
        self.lock = threading.Lock()
        lock = self.lock

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                self.respond("GET")

            def do_POST(self):
                self.respond("POST")

            def do_PATCH(self):
                self.respond("PATCH")

            def respond(self, method):
                if self.headers.get("Authorization") != "Bearer fixture-only":
                    self.send_error(403)
                    return
                parsed = urlsplit(self.path)
                query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
                n = int(self.headers.get("Content-Length", "0"))
                if n > 2 * 1024**2:
                    self.send_error(413)
                    return
                data = json.loads(self.rfile.read(n)) if n else None
                try:
                    with lock:
                        result = api.request(
                            self.headers["X-Fixture-Host"],
                            parsed.path.lstrip("/"),
                            method=method,
                            data=data,
                            query=query,
                        )
                    raw = json.dumps(result).encode()
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                except Exception:
                    self.send_error(503)

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.http.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    @property
    def url(self):
        return "http://127.0.0.1:" + str(self.http.server_port)

    def __exit__(self, *_):
        self.http.shutdown()
        self.http.server_close()
        self.thread.join(timeout=3)


class ParkAfterStart:
    def __init__(self, scope, marker):
        self.scope, self.marker = scope, marker

    def call(self, role, action, image):
        if role == "control" and action == "inhibited":
            self.marker.write_text("worker reached a real HTTP accepted start")
            time.sleep(60)
        return {
            "role": role,
            "result": "pass",
            "instance_id": self.scope["vms"][role]["id"],
            "image": image,
        }


def main():
    mode, config = sys.argv[1:]
    value = json.loads(Path(config).read_text())
    scope = value["scope"]
    clock = Clock()
    clock.value = value["clock"] + (46 if mode == "supervisor" else 0)
    state = FileState(Path(value["state"]))
    adapter = CloudAdapter(
        scope,
        value["approval"],
        client(value["url"]),
        state,
        ParkAfterStart(scope, Path(value["marker"])),
        clock=clock.time,
        sleep=clock.sleep,
    )
    if mode == "worker":
        with WorkerPulse(adapter):
            run(adapter, adapter.subject, Path(value["journal"]))
    else:
        fallback = Path(value["fallback"])
        fallback.mkdir(mode=0o700)
        result = Supervisor(adapter, "999", fallback=FileState(fallback)).watch()
        Path(value["result"]).write_text(json.dumps(result))
        if not result["containment_verified"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
