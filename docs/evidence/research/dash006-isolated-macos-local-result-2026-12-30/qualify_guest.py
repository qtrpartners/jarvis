"""One bounded native Safari prerequisite probe through a port-forward-only adapter."""

import hashlib
import json
import signal
import socket
import subprocess
import sys
import time
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import httpx

from lease_guard import require_owner

ROOT = Path(__file__).resolve().parent
SOURCE = Path("/Users/josh/Projects/jarvis-dash006-private-gcp")


def main():
    plan = require_owner(ROOT)
    runtime = json.loads((ROOT / "runtime.json").read_text())
    if runtime["work_deadline_epoch"] - time.time() < 660:
        raise RuntimeError("Full600SecondClientWindowRequired")
    state = json.loads((ROOT / "private-route-fixture-state.json").read_text())
    metadata = json.loads((ROOT / "guest-native-metadata.json").read_text())
    if any(
        metadata.get(k) != v
        for k, v in {
            "OS": "15.1",
            "build": "24B83",
            "architecture": "arm64",
            "guest_user": "dash006",
        }.items()
    ):
        raise RuntimeError("GuestIdentityMismatch")
    probe_path = SOURCE / "tests/test_dashboard/safari_probe.py"
    if (
        hashlib.sha256(probe_path.read_bytes()).hexdigest()
        != "5ffbdb5f279faf56b71b67293248469f4555cfcbde666682f07545206f9b90de"
    ):
        raise RuntimeError("MaintainedEditorProbeChanged")
    sys.path.insert(0, str(SOURCE))
    from tests.test_dashboard import safari_probe as native

    public = (ROOT / "guest-ssh-host-key.pub").read_text().split()
    if len(public) < 2 or public[0] != "ssh-ed25519":
        raise RuntimeError("GuestHostKeyRequired")
    known = ROOT / "guest-task-known-hosts"
    known.write_text("[10.211.55.5]:42222 " + public[0] + " " + public[1] + "\n")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    endpoint = "http://127.0.0.1:" + str(port)
    expected_urls = ["https://" + name + "/apps/rex008/" for name in state["domains"][1:]]
    deadline = time.time() + 600
    report = {
        "started_at": datetime.now(UTC).isoformat(),
        "vm_uuid": plan["vm_uuid"],
        "GCP_qualification": False,
        "host_trust_proxy_DNS_changes": False,
        "guest_identity": metadata,
        "native_prerequisites_pass": False,
        "client_window_seconds": 600,
    }
    stage = "SSH_forward_readiness"
    tunnel = None
    driver = None
    tunnel_log = (ROOT / "private-guest-tunnel.log").open("wb")
    base = "http://" + state["host"] + ":" + str(state["proxy_port"]) + "/" + state["nonce"]
    api = httpx.Client(trust_env=False, timeout=5)

    def metrics():
        return api.get(base + "/metrics").json()

    def expired(*_):
        raise TimeoutError("NativeGuestProbe600SecondLimit")

    signal.signal(signal.SIGALRM, expired)
    signal.alarm(600)

    def allowed(value):
        if value.rstrip("/") == endpoint or value in expected_urls:
            return value.rstrip("/")
        raise ValueError("OnlyOwnedGuestFixtureURLsAllowed")

    class GuestSafari(native.Safari):
        def command(self, method, path, body=None):
            if time.time() >= deadline or tunnel.poll() is not None:
                raise RuntimeError("OriginalGuestProbeWindowOrTunnelEnded")
            return super().command(method, path, body)

        def open(self):
            capabilities = super().open()
            if capabilities.get("acceptInsecureCerts") is not False:
                raise RuntimeError("ExplicitStrictNativeCertificateCapabilityRequired")
            return capabilities

    try:
        tunnel = subprocess.Popen(
            [
                "/usr/bin/ssh",
                "-F",
                "/dev/null",
                "-o",
                "BatchMode=yes",
                "-o",
                "IdentitiesOnly=yes",
                "-o",
                "IdentityAgent=none",
                "-o",
                "PasswordAuthentication=no",
                "-o",
                "KbdInteractiveAuthentication=no",
                "-o",
                "StrictHostKeyChecking=yes",
                "-o",
                "GlobalKnownHostsFile=/dev/null",
                "-o",
                "UserKnownHostsFile=" + str(known),
                "-o",
                "ExitOnForwardFailure=yes",
                "-o",
                "ConnectTimeout=10",
                "-i",
                str(ROOT / "guest-task-forward-key"),
                "-p",
                "42222",
                "-N",
                "-L",
                "127.0.0.1:" + str(port) + ":127.0.0.1:45678",
                "dash006@10.211.55.5",
            ],
            stdout=tunnel_log,
            stderr=tunnel_log,
        )
        ready_by = time.time() + 20
        while time.time() < ready_by:
            if tunnel.poll() is not None:
                raise RuntimeError("GuestForwardFailed")
            try:
                if api.get(endpoint + "/status").status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.25)
        else:
            raise RuntimeError("GuestDriverReadinessExceeded")
        with patch.object(native, "loopback_url", allowed):
            driver = GuestSafari(endpoint)
            stage = "strict_capabilities"
            caps = driver.open()
            report["native_capabilities"] = {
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
            stage = "strict_TLS_positive"
            driver.call("/url", {"url": "https://control.dash006-route.test/"})
            driver.until(
                "return document.readyState === 'complete' && "
                "document.title === 'DASH006 guest TLS fixture' && "
                "location.hostname === 'control.dash006-route.test' && "
                "location.protocol === 'https:'",
                timeout=30,
            )
            report["strict_TLS_positive"] = True
            stage = "untrusted_TLS_negative"
            before = metrics()
            with suppress(RuntimeError):
                driver.call("/url", {"url": "https://bad.dash006-route.test/"})
            time.sleep(0.5)
            after = metrics()
            report["untrusted_TLS_native_alert_delta"] = (
                after["bad_certificate_alerts"] - before["bad_certificate_alerts"]
            )
            report["untrusted_TLS_application_connections"] = after["bad_application_connections"]
            if (
                report["untrusted_TLS_native_alert_delta"] < 1
                or after["bad_application_connections"] != 0
            ):
                raise RuntimeError("NativeUntrustedTLSRejectionNotProven")
            report["strict_TLS_negative"] = True
            stage = "cookie_isolation"
            control = "https://control.dash006-route.test"

            def actor():
                return driver.until(
                    "if (document.readyState !== 'complete' || "
                    "location.pathname !== '/cookie/echo') return null; "
                    "try { return {ready: true, actor: "
                    "JSON.parse(document.body.textContent).actor}; } "
                    "catch (_) { return null; }",
                    timeout=20,
                )["actor"]

            first = driver.command("GET", "/session/" + driver.session + "/window")
            driver.call("/url", {"url": control + "/cookie/a"})
            driver.call("/url", {"url": control + "/cookie/echo"})
            assert actor() == "a"
            second = driver.call("/window/new", {"type": "window"})["handle"]
            driver.call("/window", {"handle": second})
            driver.call("/url", {"url": control + "/cookie/echo"})
            inherited = actor()
            report["second_window_inherited_first_cookie"] = inherited is not None
            if inherited is not None:
                raise RuntimeError("AutomationWindowsShareAuthenticationCookies")
            driver.call("/url", {"url": control + "/cookie/b"})
            driver.call("/url", {"url": control + "/cookie/echo"})
            assert actor() == "b"
            driver.call("/window", {"handle": first})
            driver.call("/url", {"url": control + "/cookie/echo"})
            assert actor() == "a"
            report["same_origin_window_cookie_isolation"] = True
            driver.close()
            driver = None
            stage = "native_Marimo_editor_component"
            with patch.object(native, "Safari", GuestSafari):
                component = native.probe(expected_urls, state["token"], endpoint)
            component["client"] = {
                "execution_location": "isolated_Parallels_guest",
                "OS": metadata["OS"],
                "OS_build": metadata["build"],
                "architecture": metadata["architecture"],
                "browser": "native_Safari",
                "browser_version": caps["browserVersion"],
            }
            component["runtime_boundary"] = (
                "native macOS Python Marimo0.26.1 fixtures; not frozen Linux/private GCP"
            )
            component["notebook_sha256"] = state["notebook_sha256"]
            report["native_Marimo_component"] = component
            report["native_prerequisites_pass"] = True
    except BaseException as error:
        report["failure_stage"] = stage
        report["failure_type"] = type(error).__name__
        if isinstance(error, RuntimeError):
            report["bounded_failure_code"] = str(error)[:120]
    finally:
        signal.alarm(0)
        if driver is not None:
            try:
                driver.close()
            except Exception:
                report["session_close_unverified"] = True
        if tunnel is not None and tunnel.poll() is None:
            tunnel.terminate()
            try:
                tunnel.wait(timeout=5)
            except subprocess.TimeoutExpired:
                tunnel.kill()
                tunnel.wait(timeout=5)
        tunnel_log.close()
        (ROOT / "request-guest-stop.json").write_text('{"stop": true}\n')
        cleanup_by = min(time.time() + 30, runtime["work_deadline_epoch"])
        while time.time() < cleanup_by and not (ROOT / "guest-adapter-cleanup.json").exists():
            time.sleep(0.5)
        report["guest_adapter_cleanup_received"] = (ROOT / "guest-adapter-cleanup.json").exists()
        report["completed_at"] = datetime.now(UTC).isoformat()
        report["tunnel_stopped"] = tunnel is None or tunnel.poll() is not None
        api.close()
        (ROOT / "native-guest-prerequisite-result.json").write_text(
            json.dumps(report, indent=2) + "\n"
        )
    print(json.dumps(report))
    return 0 if report["native_prerequisites_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
