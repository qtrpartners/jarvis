"""Native operator Safari, loopback fixtures, and two cached Linux Marimo backends."""

import ast
import hashlib
import http.server
import importlib.util
import json
import secrets
import signal
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager, suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import docker
import httpx

ROOT = Path(__file__).resolve().parent
SOURCE = Path("/Users/josh/Projects/jarvis-dash006-private-gcp")
HELPER = Path(
    "/Users/josh/jarvis-dash006-client-qualification-2026-12-28/safari-prerequisites-20261230/diagnose.py"
)
spec = importlib.util.spec_from_file_location("prior_safari_controls", HELPER)
controls = importlib.util.module_from_spec(spec)
spec.loader.exec_module(controls)


def require_enabled():
    value = json.loads((ROOT / "owner-enabled.json").read_text())
    if value.get("enabled_for_this_local_run") is not True:
        raise RuntimeError("NativeSafariEnabledConfirmationRequired")


@contextmanager
def cookie_server():
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            self.send_response(200)
            if self.path in {"/set/a", "/set/b"}:
                self.send_header(
                    "Set-Cookie",
                    "dash006_local_actor=" + self.path[-1] + "; Path=/; HttpOnly; SameSite=Lax",
                )
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            actor = None
            for item in self.headers.get("Cookie", "").split(";"):
                if item.strip().startswith("dash006_local_actor="):
                    actor = item.strip().split("=", 1)[1]
            with suppress(BrokenPipeError, ConnectionResetError):
                self.wfile.write(json.dumps({"actor": actor}).encode())

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=3)


def wait_js(driver, script, timeout=30):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        value = driver.execute(script)
        if value:
            return value
        time.sleep(0.15)
    raise RuntimeError("NativeLocalDocumentReadinessExceeded")


def main():
    require_enabled()
    plan = json.loads((ROOT / "plan.json").read_text())
    for name, expected in plan["harness_sha256"].items():
        if hashlib.sha256(Path(name).read_bytes()).hexdigest() != expected:
            raise RuntimeError("PreparedLocalHarnessChanged")
    image_id = plan["image_id"]
    client = docker.from_env(timeout=10)
    image = client.images.get(image_id)
    if image.id != image_id:
        raise RuntimeError("LocalImageChanged")
    attempt_path = ROOT / "one-local-attempt.json"
    if not attempt_path.exists():
        with attempt_path.open("x") as f:
            json.dump(
                {"started_at": datetime.now(UTC).isoformat(), "max_seconds": 900,
                 "GCP_starts": 0, "VM_starts": 0}, f,
            )
    attempt = json.loads(attempt_path.read_text())
    deadline = datetime.fromisoformat(attempt["started_at"]) + timedelta(seconds=900)
    remaining_seconds = int((deadline - datetime.now(UTC)).total_seconds())
    if remaining_seconds < 400:
        raise RuntimeError("OriginalLocalWorkWindowInsufficient")
    report = {
        "started_at": datetime.now(UTC).isoformat(),
        "original_work_deadline": deadline.isoformat(),
        "remaining_seconds_at_start": remaining_seconds,
        "scope": "native macOS Safari local component qualification only",
        "qualified_local_component": False,
        "qualified_Hub_service": False,
        "private_GCP_qualified": False,
        "image_id": image_id,
        "image_architecture": image.attrs["Architecture"],
        "browser_expected": plan["browser"],
        "host_trust_proxy_DNS_changes": False,
        "VM_starts": 0,
        "GCP_starts": 0,
        "cookie_check_scope": "synthetic HTTP loopback control only",
    }
    containers = []
    backend_processes = []
    process = None
    driver = None
    logs = []
    stage = "driver_start"
    tmp = None

    def expired(*_):
        raise TimeoutError("LocalSafari900SecondDeadline")

    signal.signal(signal.SIGALRM, expired)
    signal.alarm(remaining_seconds)
    sys.path.insert(0, str(SOURCE))
    from tests.test_dashboard import safari_probe

    try:
        with tempfile.TemporaryDirectory(prefix="controls-", dir=ROOT) as temp:
            tmp = Path(temp)
            tmp.chmod(0o755)
            port = controls.available_port()
            output = (ROOT / "private-safaridriver.log").open("wb")
            logs.append(output)
            process = subprocess.Popen(
                ["/usr/bin/safaridriver", "--port", str(port)],
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            endpoint = "http://127.0.0.1:" + str(port)
            with httpx.Client(trust_env=False, timeout=1) as api:
                by = time.monotonic() + 15
                while time.monotonic() < by:
                    if process.poll() is not None:
                        raise RuntimeError("OwnedSafariDriverExited")
                    try:
                        if api.get(endpoint + "/status").status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(0.15)
                else:
                    raise RuntimeError("OwnedSafariDriverNotReady")
            driver = controls.Driver(port)
            caps = driver.open()
            report["capabilities"] = {
                k: v
                for k, v in caps.items()
                if k
                in {
                    "browserName",
                    "browserVersion",
                    "platformName",
                    "acceptInsecureCerts",
                    "safari:platformVersion",
                    "safari:platformBuildVersion",
                }
            }
            report["strict_capability_returned_false"] = caps.get("acceptInsecureCerts") is False
            stage = "public_strict_TLS_positive"
            driver.call("/url", {"url": "https://example.com/"})
            wait_js(
                driver,
                "return document.readyState === 'complete' && "
                "document.title === 'Example Domain' && location.protocol === 'https:' && "
                "location.hostname === 'example.com'",
                30,
            )
            report["strict_public_TLS_positive"] = True
            stage = "untrusted_TLS_negative"
            alerts = []
            original = http.server.HTTPServer.get_request

            def observed(server):
                try:
                    return original(server)
                except ssl.SSLError as error:
                    alerts.append(getattr(error, "reason", None))
                    raise

            with (
                patch.object(http.server.HTTPServer, "get_request", observed),
                controls.serve(tmp, tls=True) as (badport, visits),
            ):
                context = ssl.create_default_context(cafile=str(tmp / "untrusted-cert.pem"))
                with httpx.Client(verify=context, trust_env=False, timeout=3) as api:
                    assert api.get("https://127.0.0.1:" + str(badport) + "/").status_code == 200
                visits.clear()
                with suppress(RuntimeError):
                    driver.call("/url", {"url": "https://127.0.0.1:" + str(badport) + "/"})
                time.sleep(0.5)
                report["untrusted_native_TLS_alerts"] = alerts
                report["untrusted_application_requests"] = len(visits)
                if not alerts or visits:
                    raise RuntimeError("NativeUntrustedTLSRejectionNotProven")
            report["strict_untrusted_TLS_negative"] = True
            stage = "cookie_behavior_diagnostic"
            with cookie_server() as cookieport:
                base = "http://127.0.0.1:" + str(cookieport)
                first = driver.command("GET", "/session/" + driver.session + "/window")
                driver.call("/url", {"url": base + "/set/a"})
                driver.call("/url", {"url": base + "/echo"})
                script = (
                    "if(document.readyState !== 'complete' || "
                    "location.pathname !== '/echo') return null; "
                    "try{return {actor:JSON.parse(document.body.textContent).actor};}"
                    "catch(_){return null;}"
                )
                assert wait_js(driver, script)["actor"] == "a"
                second = driver.call("/window/new", {"type": "window"})["handle"]
                driver.call("/window", {"handle": second})
                driver.call("/url", {"url": base + "/echo"})
                actor = wait_js(driver, script)["actor"]
                report["automation_windows_same_origin_cookie_isolated"] = actor is None
                report["cookie_behavior_is_not_Hub_user_acceptance"] = True
                driver.call("/window", {"handle": first})
            stage = "shadow_editor_controls"
            report["shadow_editor_controls"] = controls.editor_controls(driver)
            driver.close()
            driver = None
            stage = "linux_backends"
            module = ast.parse((SOURCE / "tests/test_dashboard/test_run_mode.py").read_text())
            app = next(
                ast.literal_eval(n.value)
                for n in module.body
                if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "APP" for t in n.targets)
            )
            app_path = tmp / "app.py"
            app_path.write_text(app)
            app_path.chmod(0o644)
            report["synthetic_notebook_sha256"] = hashlib.sha256(app.encode()).hexdigest()
            token = secrets.token_urlsafe(32)
            urls = []
            for index in range(2):
                name = plan["container_prefix"] + str(index)
                log = (ROOT / ("private-backend-" + str(index) + ".log")).open("wb")
                logs.append(log)
                args = [
                    "/usr/local/bin/docker",
                    "run",
                    "--pull=never",
                    "--name",
                    name,
                    "--label",
                    "com.jarvis.task=" + plan["label"],
                    "--read-only",
                    "--user",
                    "50000:50000",
                    "--cpus",
                    "1",
                    "--memory",
                    "1g",
                    "--memory-swap",
                    "1g",
                    "--pids-limit",
                    "128",
                    "--cap-drop",
                    "ALL",
                    "--security-opt",
                    "no-new-privileges",
                    "--tmpfs",
                    "/tmp:rw,nosuid,nodev,size=134217728,mode=1777",
                    "--env",
                    "XDG_CONFIG_HOME=/tmp/dash006-config",
                    "--env",
                    "XDG_CACHE_HOME=/tmp/dash006-cache",
                    "--env",
                    "AWS_EC2_METADATA_DISABLED=true",
                    "--publish",
                    "127.0.0.1::2718",
                    "--interactive",
                    "--mount",
                    "type=bind,source=" + str(app_path) + ",target=/synthetic/app.py,readonly",
                    "--entrypoint",
                    "python",
                    image_id,
                    "-m",
                    "marimo",
                    "-q",
                    "run",
                    "/synthetic/app.py",
                    "--headless",
                    "--host",
                    "0.0.0.0",
                    "--port",
                    "2718",
                    "--token",
                    "--token-password-file",
                    "-",
                    "--no-sandbox",
                    "--base-url",
                    "/apps/rex008",
                    "--session-ttl",
                    "30",
                ]
                backend = subprocess.Popen(
                    args,
                    stdin=subprocess.PIPE,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
                backend_processes.append(backend)
                backend.stdin.write((token + "\n").encode())
                backend.stdin.close()
                by_create = time.monotonic() + 15
                while True:
                    try:
                        container = client.containers.get(name)
                        containers.append(container)
                        break
                    except docker.errors.NotFound:
                        if backend.poll() is not None or time.monotonic() > by_create:
                            raise RuntimeError("OwnedContainerCreateFailed") from None
                        time.sleep(0.1)
                by = time.monotonic() + 90
                while time.monotonic() < by:
                    container.reload()
                    if container.status in {"exited", "dead"}:
                        report["failed_container_status"] = container.status
                        report["failed_container_exit_code"] = container.attrs["State"]["ExitCode"]
                        raise RuntimeError("OwnedLinuxBackendExited")
                    binding = container.attrs["NetworkSettings"]["Ports"].get("2718/tcp")
                    if binding:
                        url = "http://127.0.0.1:" + binding[0]["HostPort"] + "/apps/rex008/"
                        try:
                            with httpx.Client(trust_env=False, timeout=2) as api:
                                if api.get(url).status_code in {200, 302, 303, 307}:
                                    break
                        except httpx.HTTPError:
                            pass
                    time.sleep(0.2)
                else:
                    raise RuntimeError("OwnedLinuxBackendNotReady")
                urls.append(url)
            stage = "native_Safari_Linux_component"
            original_safari = safari_probe.Safari

            class StrictSafari(original_safari):
                def open(self):
                    value = super().open()
                    controls.require_strict(value)
                    return value

            with patch.object(safari_probe, "Safari", StrictSafari):
                result = safari_probe.probe(urls, token, endpoint)
            report["component"] = result
            report["qualified_local_component"] = True
    except BaseException as error:
        report["failure_stage"] = stage
        report["failure_type"] = type(error).__name__
        if isinstance(error, RuntimeError):
            report["bounded_failure_code"] = str(error)[:120]
    finally:
        signal.alarm(0)
        if driver is not None:
            with suppress(Exception):
                driver.close()
        errors = []
        cleanup_targets = {c.id: c for c in containers}
        for c in client.containers.list(
            all=True, filters={"label": "com.jarvis.task=" + plan["label"]}
        ):
            cleanup_targets[c.id] = c
        for c in cleanup_targets.values():
            try:
                c.reload()
                assert c.attrs["Config"]["Labels"]["com.jarvis.task"] == plan["label"]
                c.remove(force=True)
            except Exception:
                errors.append("owned_container_cleanup")
        for backend in backend_processes:
            with suppress(Exception):
                backend.wait(timeout=10)
            if backend.poll() is None:
                with suppress(Exception):
                    controls.stop(backend)
        if process is not None:
            with suppress(Exception):
                controls.stop(process)
        for log in logs:
            log.close()
        report["owned_containers_remaining"] = len(
            client.containers.list(all=True, filters={"label": "com.jarvis.task=" + plan["label"]})
        )
        report["owned_driver_stopped"] = process is None or process.poll() is not None
        report["cleanup_errors"] = errors
        report["temporary_controls_removed"] = tmp is None or not tmp.exists()
        report["completed_at"] = datetime.now(UTC).isoformat()
        (ROOT / "result.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))
    return (
        0
        if report["qualified_local_component"]
        and not errors
        and not report["owned_containers_remaining"]
        and report["owned_driver_stopped"]
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
