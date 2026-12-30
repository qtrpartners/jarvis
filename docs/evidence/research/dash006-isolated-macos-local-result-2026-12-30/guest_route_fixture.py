"""Bounded private-NAT fixture, exact CONNECT allowlist and synthetic Marimo apps."""

import ast
import hashlib
import json
import os
import secrets
import select
import signal
import socket
import ssl
import subprocess
import threading
import time
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from lease_guard import require_owner

ROOT = Path(__file__).resolve().parent
PYTHON = "/Users/josh/Projects/jarvis-research-integrated-acceptance/.venv/bin/python"
SOURCE = Path("/Users/josh/Projects/jarvis-dash006-private-gcp")
HOST = "10.211.55.2"
GUEST = "10.211.55.5"
DOMAINS = ["control.dash006-route.test", "a.dash006-route.test", "b.dash006-route.test"]
STOP = threading.Event()
COUNTS = {
    "proxy_denials": 0,
    "proxy_connects": 0,
    "bad_certificate_alerts": 0,
    "bad_application_connections": 0,
    "good_application_connections": 0,
}


def pipe(left, right):
    sockets = [left, right]
    while not STOP.is_set():
        ready = [s for s in sockets if isinstance(s, ssl.SSLSocket) and s.pending()]
        if not ready:
            ready, _, _ = select.select(sockets, [], [], 0.5)
        for current in ready:
            data = current.recv(65536)
            if not data:
                return
            (right if current is left else left).sendall(data)


class Bridge:
    def __init__(self, context, target, bad=False):
        self.context, self.target, self.bad = context, target, bad
        self.socket = socket.socket()
        self.socket.bind(("127.0.0.1", 0))
        self.port = self.socket.getsockname()[1]
        self.socket.listen(16)
        self.socket.settimeout(0.5)
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        while not STOP.is_set():
            try:
                connection, _ = self.socket.accept()
            except (TimeoutError, OSError):
                continue
            threading.Thread(target=self.client, args=(connection,), daemon=True).start()

    def client(self, connection):
        connection.settimeout(10)
        try:
            with self.context.wrap_socket(connection, server_side=True) as secured:
                first = secured.recv(65536)
                if not first:
                    return
                COUNTS[
                    "bad_application_connections" if self.bad else "good_application_connections"
                ] += 1
                with socket.create_connection(("127.0.0.1", self.target), timeout=10) as upstream:
                    upstream.sendall(first)
                    secured.settimeout(10)
                    pipe(secured, upstream)
        except ssl.SSLError:
            if self.bad:
                COUNTS["bad_certificate_alerts"] += 1
        except (OSError, ValueError):
            pass
        finally:
            connection.close()


def make_certificates(directory):
    now = datetime.now(UTC)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "DASH006 isolated guest test CA")])
    ca = (
        x509.CertificateBuilder()
        .subject_name(ca_name)
        .issuer_name(ca_name)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=2))
        .not_valid_after(now + timedelta(hours=2))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(ca_key, hashes.SHA256())
    )
    ca_path = directory / "guest-test-CA.pem"
    ca_path.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    contexts = []
    for label, domains, signed in [
        ("good", DOMAINS, True),
        ("bad", ["bad.dash006-route.test"], False),
    ]:
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, domains[0])])
        cert = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(ca_name if signed else name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=2))
            .not_valid_after(now + timedelta(hours=2))
            .add_extension(
                x509.SubjectAlternativeName([x509.DNSName(x) for x in domains]), critical=False
            )
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .sign(ca_key if signed else key, hashes.SHA256())
        )
        cert_path, key_path = directory / (label + ".pem"), directory / (label + ".key")
        cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        key_path.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        key_path.chmod(0o600)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert_path, key_path)
        contexts.append(context)
    return ca_path, contexts


class Control(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        if self.path in {"/cookie/a", "/cookie/b"}:
            self.send_header(
                "Set-Cookie",
                "dash006_actor=" + self.path[-1] + "; Path=/; Secure; HttpOnly; SameSite=Lax",
            )
        self.end_headers()
        if self.path.startswith("/cookie/"):
            actor = None
            for item in self.headers.get("Cookie", "").split(";"):
                if item.strip().startswith("dash006_actor="):
                    actor = item.strip().split("=", 1)[1]
            self.wfile.write(json.dumps({"actor": actor}).encode())
        else:
            self.wfile.write(
                b"<html><head><title>DASH006 guest TLS fixture</title></head>"
                b"<body>Owned synthetic TLS control</body></html>"
            )


def main():
    plan = require_owner(ROOT)
    runtime = json.loads((ROOT / "runtime.json").read_text())
    deadline = runtime["work_deadline_epoch"]
    if (
        runtime["vm_uuid"] != plan["vm_uuid"]
        or deadline > runtime["started_at_epoch"] + 3600
        or deadline - time.time() < 600
    ):
        raise RuntimeError("InsufficientOriginalGuestWindow")
    directory = Path(plan["mountpoint"]) / "local-fixture"
    directory.mkdir(mode=0o700)
    ca_path, contexts = make_certificates(directory)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Control)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    bridges = [
        Bridge(contexts[0], server.server_port),
        Bridge(contexts[1], server.server_port, bad=True),
    ]
    mappings = {DOMAINS[0] + ":443": bridges[0].port, "bad.dash006-route.test:443": bridges[1].port}
    processes = []
    logs = []
    token = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(24)
    app_module = ast.parse((SOURCE / "tests/test_dashboard/test_run_mode.py").read_text())
    app = next(
        ast.literal_eval(n.value)
        for n in app_module.body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "APP" for t in n.targets)
    )
    notebook = directory / "app.py"
    notebook.write_text(app)
    try:
        for index in range(2):
            sock = socket.socket()
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            sock.close()
            log = (ROOT / ("private-route-marimo-" + str(index) + ".log")).open("wb")
            logs.append(log)
            process = subprocess.Popen(
                [
                    PYTHON,
                    "-m",
                    "marimo",
                    "-q",
                    "run",
                    str(notebook),
                    "--headless",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(port),
                    "--token",
                    "--token-password-file",
                    "-",
                    "--no-sandbox",
                    "--base-url",
                    "/apps/rex008",
                    "--allow-origins",
                    "https://" + DOMAINS[index + 1],
                    "--session-ttl",
                    "30",
                ],
                stdin=subprocess.PIPE,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                env=os.environ | {"PYTHONDONTWRITEBYTECODE": "1"},
            )
            processes.append(process)
            process.stdin.write((token + "\n").encode())
            process.stdin.close()
            ready_by = min(time.time() + 45, deadline)
            while time.time() < ready_by:
                if process.poll() is not None:
                    raise RuntimeError("SyntheticBackendExited")
                try:
                    with httpx.Client(trust_env=False, timeout=1) as client:
                        if client.get(
                            "http://127.0.0.1:" + str(port) + "/apps/rex008/"
                        ).status_code in {200, 302, 303, 307}:
                            break
                except httpx.HTTPError:
                    pass
                time.sleep(0.2)
            else:
                raise RuntimeError("SyntheticBackendNotReady")
            bridge = Bridge(contexts[0], port)
            bridges.append(bridge)
            mappings[DOMAINS[index + 1] + ":443"] = bridge.port

        class Proxy(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def allowed(self):
                return self.client_address[0] in {HOST, GUEST}

            def do_CONNECT(self):
                if not self.allowed() or self.path.lower() not in mappings:
                    COUNTS["proxy_denials"] += 1
                    self.send_error(403)
                    return
                COUNTS["proxy_connects"] += 1
                with socket.create_connection(
                    ("127.0.0.1", mappings[self.path.lower()]), timeout=10
                ) as upstream:
                    self.send_response(200, "Connection established")
                    self.end_headers()
                    self.wfile.flush()
                    self.connection.settimeout(10)
                    with suppress(OSError, ValueError):
                        pipe(self.connection, upstream)
                self.close_connection = True

            def do_GET(self):
                if not self.allowed():
                    self.send_error(403)
                    return
                if self.path == "/" + nonce + "/lease-state":
                    data = json.dumps(
                        {"stop": (ROOT / "request-guest-stop.json").exists()}
                    ).encode()
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                if self.path == "/" + nonce + "/metrics":
                    data = json.dumps(COUNTS).encode()
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                resources = {
                    "/" + nonce + "/CA.pem": ca_path,
                    "/" + nonce + "/bootstrap.sh": ROOT / "guest-bootstrap.sh",
                }
                path = resources.get(self.path)
                if path is None or not path.is_file():
                    self.send_error(404)
                    return
                data = path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                if not self.allowed() or self.client_address[0] != GUEST:
                    self.send_error(403)
                    return
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 4096:
                    self.send_error(400)
                    return
                data = self.rfile.read(length)
                if self.path == "/" + nonce + "/host-key" and data.startswith(b"ssh-ed25519 "):
                    (ROOT / "guest-ssh-host-key.pub").write_bytes(data)
                elif self.path == "/" + nonce + "/cleanup":
                    value = json.loads(data)
                    (ROOT / "guest-adapter-cleanup.json").write_text(
                        json.dumps(value, indent=2) + "\n"
                    )
                elif self.path == "/" + nonce + "/metadata":
                    value = json.loads(data)
                    (ROOT / "guest-native-metadata.json").write_text(
                        json.dumps(value, indent=2) + "\n"
                    )
                else:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

        proxy = ThreadingHTTPServer((HOST, 0), Proxy)
        proxy.daemon_threads = True
        threading.Thread(target=proxy.serve_forever, daemon=True).start()
        state = {
            "host": HOST,
            "guest": GUEST,
            "proxy_port": proxy.server_port,
            "nonce": nonce,
            "CA_sha256": hashlib.sha256(ca_path.read_bytes()).hexdigest(),
            "CA_path": str(ca_path),
            "token": token,
            "deadline_epoch": deadline,
            "domains": DOMAINS,
            "bad_domain": "bad.dash006-route.test",
            "notebook_sha256": hashlib.sha256(app.encode()).hexdigest(),
            "pid": os.getpid(),
        }
        path = ROOT / "private-route-fixture-state.json"
        path.write_text(json.dumps(state, indent=2) + "\n")
        path.chmod(0o600)
        print(
            json.dumps(
                {
                    "fixture_ready": True,
                    "proxy_port": proxy.server_port,
                    "original_deadline_epoch": deadline,
                }
            ),
            flush=True,
        )
        while not STOP.wait(1) and time.time() < deadline:
            pass
        proxy.shutdown()
        proxy.server_close()
    finally:
        STOP.set()
        server.shutdown()
        server.server_close()
        for bridge in bridges:
            bridge.socket.close()
        for process in processes:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
        for log in logs:
            log.close()
        for name in ["good.key", "bad.key", "good.pem", "bad.pem", "guest-test-CA.pem", "app.py"]:
            (directory / name).unlink(missing_ok=True)
        (ROOT / "route-fixture-cleanup.json").write_text(
            json.dumps(
                {
                    "at": datetime.now(UTC).isoformat(),
                    "owned_backends_stopped": all(x.poll() is not None for x in processes),
                    "owned_host_listeners_closed": True,
                    "temporary_keys_removed": True,
                    "GCP_starts": 0,
                    "counts": COUNTS,
                },
                indent=2,
            )
            + "\n"
        )


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: STOP.set())
    signal.signal(signal.SIGINT, lambda *_: STOP.set())
    main()
