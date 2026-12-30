"""Complete independent controls inside the original owner-enabled600s window."""

import json
import re
import signal
import socket
import ssl
import subprocess
import tempfile
import time
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import httpx

import diagnose as d


def main():
    started = datetime.fromisoformat(
        json.loads((d.ROOT / "one-local-attempt.json").read_text())["started_at"]
    )
    remaining = 600 - (datetime.now(UTC) - started).total_seconds()
    assert remaining > 0
    assert (
        json.loads((d.ROOT / "owner-enabled.json").read_text())[
            "owner_confirmed_remote_automation_enabled"
        ]
        is True
    )
    with (d.ROOT / "one-continuation.json").open("x") as stream:
        json.dump(
            {
                "same_original_local_window": True,
                "remaining_seconds": remaining,
                "GCP_starts": 0,
            },
            stream,
        )
    report = {
        "scope": "independent continuation within original600-second local window",
        "GCP_qualification": False,
        "global_proxy_DNS_or_trust_changed": False,
    }
    failures = []

    def record(response):
        if response.status_code >= 400:
            response.read()
            value = response.json().get("value", {})
            message = str(value.get("message", "")).lower()
            failures.append(
                {
                    "code": value.get("error"),
                    "mentions_certificate": "certificate" in message,
                    "mentions_SSL_or_TLS": any(x in message for x in ["ssl", "tls"]),
                    "mentions_proxy": "proxy" in message,
                    "proxy_unsupported": "proxy" in message
                    and any(
                        x in message
                        for x in ["unsupported", "unrecognized", "not supported"]
                    ),
                    "Apple_URL_error_codes": re.findall(r"-12\d\d", message),
                }
            )

    def client(port):
        value = d.Driver(port)
        value.http.event_hooks["response"] = [record]
        return value

    def expired(*_):
        raise TimeoutError("OriginalLocalWindowExpired")

    old = signal.signal(signal.SIGALRM, expired)
    signal.alarm(int(remaining))
    process, driver = None, None
    owned = []
    try:
        with (
            tempfile.TemporaryDirectory(prefix="dash006-safari-controls-") as temp,
            ExitStack() as stack,
        ):
            directory = Path(temp)
            bad, bad_visits = stack.enter_context(d.serve(directory, tls=True))
            proxy, proxy_visits = stack.enter_context(d.serve(directory, proxy=True))
            port = d.available_port()
            owned = [bad, proxy, port]
            context = ssl.create_default_context(
                cafile=str(directory / "untrusted-cert.pem")
            )
            with httpx.Client(verify=context, trust_env=False) as api:
                assert d.SENTINEL in api.get(f"https://127.0.0.1:{bad}/").text
            bad_visits.clear()
            report["TLS_fixture_healthy_with_only_fixture_cert_trusted_in_HTTPX"] = True
            with (d.ROOT / "private-continuation-driver.log").open("wb") as log:
                process = subprocess.Popen(
                    ["/usr/bin/safaridriver", "-p", str(port)],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
            deadline = time.monotonic() + 15
            while True:
                assert process.poll() is None
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=1):
                        break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("DriverNotReady")
                    time.sleep(0.2)
            driver = client(port)
            caps = driver.open()
            report["accept_insecure_certs"] = caps["acceptInsecureCerts"]
            before = len(failures)
            try:
                driver.call("/url", {"url": f"https://127.0.0.1:{bad}/"})
                report["untrusted_navigation_returned_success"] = True
            except d.ERRORS as error:
                report["untrusted_navigation_error_type"] = type(error).__name__
            report["untrusted_navigation_classification"] = failures[before:]
            report["untrusted_application_requests"] = len(bad_visits)
            try:
                driver.call("/url", {"url": "https://example.com/"})
                report["public_trusted_TLS_positive"] = (
                    driver.command("GET", "/session/" + driver.session + "/title")
                    == "Example Domain"
                )
            except d.ERRORS as error:
                report["public_trusted_TLS_error_type"] = type(error).__name__
            driver.close()
            driver = None
            driver = client(port)
            before = len(failures)
            try:
                driver.open(
                    {
                        "proxyType": "manual",
                        "httpProxy": f"127.0.0.1:{proxy}",
                        "sslProxy": f"127.0.0.1:{proxy}",
                    }
                )
                driver.call("/url", {"url": "http://dash006-proxy-control.invalid/"})
                report["HTTP_session_proxy_honored"] = (
                    "http://dash006-proxy-control.invalid/" in proxy_visits
                )
                driver.call(
                    "/url", {"url": "https://example.com/?dash006-routing-control=1"}
                )
                report["HTTPS_session_proxy_honored"] = (
                    "CONNECT example.com:443" in proxy_visits
                    and driver.command("GET", "/session/" + driver.session + "/title")
                    == "Example Domain"
                )
            except d.ERRORS as error:
                report["proxy_error_type"] = type(error).__name__
            finally:
                report["proxy_classification"] = failures[before:]
                driver.close()
                driver = None
            import sys

            sys.path.insert(0, str(d.REPO))
            from tests.test_dashboard import safari_probe

            editor_observations = []
            original = safari_probe.Safari.execute

            def observe(self, script, *args):
                result = original(self, script, *args)
                if script == safari_probe.EDITOR:
                    editor_observations.append({"editor_present": result is not None})
                return result

            try:
                with patch.object(safari_probe.Safari, "execute", observe):
                    report["native_marimo_component"] = d.component(
                        f"http://127.0.0.1:{port}", directory
                    )
            except d.ERRORS as error:
                report["component_error_type"] = type(error).__name__
            report["component_editor_observations"] = editor_observations
    except (*d.ERRORS, KeyboardInterrupt) as error:
        report["error_type"] = type(error).__name__
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)
        if driver is not None:
            try:
                driver.close()
            except d.ERRORS:
                report["session_cleanup_error"] = True
        if process is not None:
            d.stop(process)
        checks = []
        for port in owned:
            with socket.socket() as channel:
                channel.settimeout(0.5)
                checks.append(channel.connect_ex(("127.0.0.1", port)) != 0)
        report["all_owned_listeners_stopped"] = bool(checks) and all(checks)
        report["completed_at"] = datetime.now(UTC).isoformat()
        report["elapsed_from_original_start_seconds"] = (
            datetime.now(UTC) - started
        ).total_seconds()
        report["automatic_retry"] = False
        (d.ROOT / "continuation-result.json").write_text(
            json.dumps(report, indent=2) + "\n"
        )
        print(json.dumps(report))


if __name__ == "__main__":
    main()
