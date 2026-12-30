"""Bounded native Safari controls; no GCP, global proxy, DNS or trust changes."""

import ast
import hashlib
import http.server
import importlib.metadata
import ipaddress
import json
import os
import secrets
import select
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import httpx
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

ROOT = Path(__file__).resolve().parent
REPO = Path("/Users/josh/Projects/jarvis-dash006-private-gcp")
PYTHON = "/Users/josh/Projects/jarvis-research-integrated-acceptance/.venv/bin/python"
SENTINEL = "DASH006 local prerequisite control"
ERRORS = (
    AssertionError,
    OSError,
    ValueError,
    KeyError,
    TypeError,
    RuntimeError,
    TimeoutError,
    httpx.HTTPError,
    subprocess.SubprocessError,
)


def capabilities(proxy=None):
    # SafariDriver documents presence semantics: do not send a false bypass key.
    result = {"browserName": "safari", "timeouts": {"pageLoad": 15000}}
    if proxy is not None:
        result["proxy"] = proxy
    return {"capabilities": {"alwaysMatch": result}}


def require_strict(value):
    if value.get("browserName", "").lower() != "safari":
        raise RuntimeError("NativeSafariRequired")
    if value.get("acceptInsecureCerts") is not False:
        raise RuntimeError("ExplicitStrictCertificateCapabilityRequired")


def available_port():
    with socket.socket() as channel:
        channel.bind(("127.0.0.1", 0))
        return channel.getsockname()[1]


def stop(process):
    if process.poll() is None:
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=5)


class Driver:
    def __init__(self, port):
        self.http = httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=25
        )
        self.session = None

    def command(self, method, path, body=None):
        response = self.http.request(method, path, json=body)
        value = response.json().get("value")
        if response.status_code >= 400:
            code = value.get("error") if isinstance(value, dict) else None
            message = value.get("message", "") if isinstance(value, dict) else ""
            self.proxy_capability_rejected = "proxy" in message.lower() and any(
                word in message.lower()
                for word in ["unsupported", "unrecognized", "not supported"]
            )
            allowed = {
                "insecure certificate",
                "session not created",
                "invalid argument",
                "unsupported operation",
                "unknown error",
                "timeout",
            }
            raise RuntimeError(code if code in allowed else "BoundedWebDriverError")
        return value

    def open(self, proxy=None):
        value = self.command("POST", "/session", capabilities(proxy))
        self.session = value["sessionId"]
        require_strict(value["capabilities"])
        return value["capabilities"]

    def call(self, path, body):
        return self.command("POST", "/session/" + self.session + path, body)

    def execute(self, script, *args):
        return self.call("/execute/sync", {"script": script, "args": list(args)})

    def close(self):
        try:
            if self.session:
                self.command("DELETE", "/session/" + self.session)
        finally:
            self.session = None
            self.http.close()


@contextmanager
def serve(directory, *, tls=False, proxy=False):
    visits = []
    connections = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            visits.append(self.path)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(
                (
                    "<title>"
                    + SENTINEL
                    + '</title><body><div id="fixture"></div></body>'
                ).encode()
            )

        def log_message(self, *_):
            pass

        def do_CONNECT(self):
            # One public positive TLS target only; no TLS termination or trust override.
            if not proxy or self.path != "example.com:443":
                self.send_error(403)
                return
            upstream = socket.create_connection(("example.com", 443), timeout=5)
            connections.append(upstream)
            connections.append(self.connection)
            visits.append("CONNECT example.com:443")
            self.send_response(200)
            self.end_headers()
            deadline = time.monotonic() + 20
            try:
                while time.monotonic() < deadline:
                    ready, _, _ = select.select(
                        [self.connection, upstream], [], [], 0.5
                    )
                    for channel in ready:
                        data = channel.recv(16384)
                        if not data:
                            return
                        (
                            upstream if channel is self.connection else self.connection
                        ).sendall(data)
            except OSError:
                return
            finally:
                upstream.close()

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    if tls:
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name(
            [x509.NameAttribute(NameOID.COMMON_NAME, "DASH006 untrusted local control")]
        )
        now = datetime.now(UTC)
        certificate = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=1))
            .not_valid_after(now + timedelta(hours=1))
            .add_extension(
                x509.SubjectAlternativeName(
                    [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
                ),
                critical=False,
            )
            .sign(key, hashes.SHA256())
        )
        cert = directory / "untrusted-cert.pem"
        secret = directory / "untrusted-key.pem"
        cert.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
        secret.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        secret.chmod(0o600)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, secret)
        server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_port, visits
    finally:
        for channel in connections:
            channel.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def editor_controls(driver):
    sys.path.insert(0, str(REPO))
    from tests.test_dashboard.safari_probe import EDITOR

    assert driver.execute(EDITOR) is None
    driver.execute(
        "const h=document.createElement('div');h.id='shadow-control';document.body.append(h);h.attachShadow({mode:'open'}).innerHTML='<div class=cm-content>synthetic editor control</div>';return true"
    )
    assert (
        driver.execute("return document.querySelector('.cm-content') === null") is True
    )
    assert driver.execute(EDITOR) is not None
    driver.execute("document.querySelector('#shadow-control').remove();return true")
    assert driver.execute(EDITOR) is None
    return {
        "deep_detects_shadow_editor": True,
        "light_selector_misses_it": True,
        "deep_confirms_absence_after_removal": True,
    }


def component(endpoint, directory):
    sys.path.insert(0, str(REPO))
    from tests.test_dashboard import safari_probe

    source = REPO / "tests/test_dashboard/test_run_mode.py"
    module = ast.parse(source.read_text())
    app = next(
        ast.literal_eval(n.value)
        for n in module.body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "APP" for t in n.targets)
    )
    notebook = directory / "app.py"
    notebook.write_text(app)
    processes, ports, logs = [], [], []
    result = None
    token = secrets.token_urlsafe(32)
    original = safari_probe.Safari

    class StrictSafari(original):
        def open(self):
            value = super().open()
            require_strict(value)
            return value

    try:
        for index in range(2):
            port = available_port()
            ports.append(port)
            log = (ROOT / f"private-marimo-{index}.log").open("wb")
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
                    "--session-ttl",
                    "30",
                ],
                stdin=subprocess.PIPE,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            processes.append(process)
            process.stdin.write((token + "\n").encode())
            process.stdin.close()
            deadline = time.monotonic() + 45
            while True:
                if process.poll() is not None:
                    raise RuntimeError("LocalComponentBackendExited")
                try:
                    with httpx.Client(trust_env=False, timeout=1) as api:
                        if api.get(
                            f"http://127.0.0.1:{port}/apps/rex008/"
                        ).status_code in {200, 302, 303, 307}:
                            break
                except httpx.HTTPError:
                    pass
                if time.monotonic() >= deadline:
                    raise RuntimeError("LocalComponentReadinessBoundExceeded")
                time.sleep(0.2)
        with patch.object(safari_probe, "Safari", StrictSafari):
            result = safari_probe.probe(
                [f"http://127.0.0.1:{port}/apps/rex008/" for port in ports],
                token,
                endpoint,
            )
        result.update(
            marimo_version=importlib.metadata.version("marimo"),
            harness_sha256=hashlib.sha256(
                (REPO / "tests/test_dashboard/safari_probe.py").read_bytes()
            ).hexdigest(),
            synthetic_notebook_sha256=hashlib.sha256(app.encode()).hexdigest(),
            runtime="native macOS Python control; not frozen Linux image qualification",
            GCP_qualification=False,
        )
        return result
    finally:
        for process in processes:
            stop(process)
        for log in logs:
            log.close()
        if result is not None:
            result["owned_local_backends_stopped"] = all(
                process.poll() is not None for process in processes
            )


def main():
    os.umask(0o077)
    authority = json.loads((ROOT / "owner-enabled.json").read_text())
    if authority.get("owner_confirmed_remote_automation_enabled") is not True:
        raise RuntimeError("OwnerEnabledConfirmationRequired")
    with (ROOT / "one-local-attempt.json").open("x") as stream:
        json.dump(
            {"started_at": datetime.now(UTC).isoformat(), "GCP_start": False}, stream
        )
    report = {
        "started_at": datetime.now(UTC).isoformat(),
        "scope": "local native Safari prerequisite controls only",
        "GCP_qualification": False,
        "global_proxy_DNS_or_trust_changed": False,
    }
    processes = []
    driver = None
    port = available_port()
    listener_ports = [port]

    def expired(*_):
        raise TimeoutError("LocalPrerequisiteBudgetExceeded")

    previous_alarm = signal.signal(signal.SIGALRM, expired)
    signal.alarm(600)
    try:
        with (
            tempfile.TemporaryDirectory(prefix="dash006-safari-") as temporary,
            ExitStack() as stack,
        ):
            directory = Path(temporary)
            plain, _ = stack.enter_context(serve(directory))
            bad, bad_visits = stack.enter_context(serve(directory, tls=True))
            proxy_port, proxy_visits = stack.enter_context(serve(directory, proxy=True))
            listener_ports.extend([plain, bad, proxy_port])
            with (ROOT / "private-safaridriver.log").open("wb") as log:
                process = subprocess.Popen(
                    ["/usr/bin/safaridriver", "-p", str(port)],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
            processes.append(process)
            deadline = time.monotonic() + 15
            while True:
                if process.poll() is not None:
                    raise RuntimeError("SafariDriverExited")
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=1):
                        break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise RuntimeError("SafariDriverReadinessBoundExceeded")
                    time.sleep(0.2)
            listeners = subprocess.check_output(
                ["/usr/sbin/netstat", "-an", "-p", "tcp"], text=True
            )
            endpoints = [
                row.split()[3]
                for row in listeners.splitlines()
                if "LISTEN" in row
                and len(row.split()) >= 6
                and row.split()[3].endswith("." + str(port))
            ]
            if not endpoints or not all(
                x.startswith(("127.0.0.1.", "::1.")) for x in endpoints
            ):
                raise RuntimeError("SafariDriverMustBeLoopbackOnly")
            report["listener_loopback_only"] = True
            driver = Driver(port)
            caps = driver.open()
            report.update(
                browser_version=caps["browserVersion"],
                accept_insecure_certs=caps["acceptInsecureCerts"],
                bypass_key_omitted=True,
            )
            driver.call("/url", {"url": f"http://127.0.0.1:{plain}/"})
            assert (
                driver.command("GET", "/session/" + driver.session + "/title")
                == SENTINEL
            )
            report["local_HTTP_positive"] = True
            report["shadow_editor_controls"] = editor_controls(driver)
            try:
                driver.call("/url", {"url": f"https://127.0.0.1:{bad}/"})
            except RuntimeError as error:
                if str(error) != "insecure certificate":
                    raise
                assert not bad_visits
                report["untrusted_TLS_rejected"] = True
            else:
                raise RuntimeError("UntrustedTLSWasNotExplicitlyRejected")
            driver.call("/url", {"url": "https://example.com/"})
            assert (
                driver.command("GET", "/session/" + driver.session + "/title")
                == "Example Domain"
            )
            report["public_trusted_TLS_positive"] = True
            driver.close()
            driver = Driver(port)
            try:
                driver.open(
                    {
                        "proxyType": "manual",
                        "httpProxy": f"127.0.0.1:{proxy_port}",
                        "sslProxy": f"127.0.0.1:{proxy_port}",
                    }
                )
                driver.call("/url", {"url": "http://dash006-proxy-control.invalid/"})
                report["session_proxy_honored"] = (
                    "http://dash006-proxy-control.invalid/" in proxy_visits
                    and driver.command("GET", "/session/" + driver.session + "/title")
                    == SENTINEL
                )
                driver.call(
                    "/url",
                    {
                        "url": "https://example.com/?dash006-route="
                        + secrets.token_hex(6)
                    },
                )
                report["HTTPS_session_proxy_honored"] = (
                    "CONNECT example.com:443" in proxy_visits
                    and driver.command("GET", "/session/" + driver.session + "/title")
                    == "Example Domain"
                )
            except (RuntimeError, httpx.HTTPError, ValueError, KeyError) as error:
                report["session_proxy_honored"] = False
                report["proxy_capability_explicitly_rejected"] = getattr(
                    driver, "proxy_capability_rejected", False
                )
                report["proxy_error_code"] = (
                    str(error)
                    if str(error)
                    in {
                        "session not created",
                        "invalid argument",
                        "unsupported operation",
                        "unknown error",
                        "timeout",
                    }
                    else "OtherBoundedError"
                )
            finally:
                driver.close()
                driver = None
            report["native_marimo_component"] = component(
                f"http://127.0.0.1:{port}", directory
            )
            report["local_strict_TLS_and_editor_controls_passed"] = True
    except (*ERRORS, KeyboardInterrupt) as error:
        report["error_type"] = type(error).__name__
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous_alarm)
        if driver is not None:
            try:
                driver.close()
            except ERRORS:
                report["session_cleanup_failed"] = True
        for process in processes:
            stop(process)
        with socket.socket() as channel:
            channel.settimeout(1)
            report["driver_listener_stopped"] = (
                channel.connect_ex(("127.0.0.1", port)) != 0
            )
        stopped = []
        for owned_port in listener_ports:
            with socket.socket() as channel:
                channel.settimeout(0.5)
                stopped.append(channel.connect_ex(("127.0.0.1", owned_port)) != 0)
        report["all_owned_listeners_stopped"] = all(stopped)
        report["private_GCP_TLS_and_routing_qualified"] = False
        report["completed_at"] = datetime.now(UTC).isoformat()
        report["automatic_retry"] = False
        (ROOT / "result.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report))
    return (
        0
        if report.get("local_strict_TLS_and_editor_controls_passed")
        and report.get("driver_listener_stopped")
        and report.get("all_owned_listeners_stopped")
        and not report.get("session_cleanup_failed")
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
