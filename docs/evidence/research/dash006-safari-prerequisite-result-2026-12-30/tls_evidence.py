"""Observe peer TLS certificate alerts within the original local diagnostic window."""

import http.server
import json
import signal
import socket
import ssl
import subprocess
import tempfile
import time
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
    with (d.ROOT / "one-TLS-observation.json").open("x") as stream:
        json.dump(
            {"original_window_remaining_seconds": remaining, "GCP_starts": 0}, stream
        )
    alerts = []
    original = http.server.ThreadingHTTPServer

    class Observed(original):
        def get_request(self):
            try:
                return super().get_request()
            except ssl.SSLError as error:
                alerts.append(error.reason)
                raise

    result = {
        "same_original600s_window": True,
        "GCP_qualification": False,
        "global_trust_DNS_or_proxy_changed": False,
    }
    driver = process = None
    owned = []

    def expired(*_):
        raise TimeoutError("OriginalLocalWindowExpired")

    old = signal.signal(signal.SIGALRM, expired)
    signal.alarm(int(remaining))
    try:
        with tempfile.TemporaryDirectory(prefix="dash006-native-TLS-") as tmp:
            directory = Path(tmp)
            with (
                patch.object(http.server, "ThreadingHTTPServer", Observed),
                d.serve(directory, tls=True) as (bad, visits),
            ):
                context = ssl.create_default_context(
                    cafile=str(directory / "untrusted-cert.pem")
                )
                with httpx.Client(verify=context, trust_env=False) as api:
                    assert d.SENTINEL in api.get(f"https://127.0.0.1:{bad}/").text
                visits.clear()
                alerts.clear()
                port = d.available_port()
                owned = [bad, port]
                with (d.ROOT / "private-TLS-driver.log").open("wb") as log:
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
                driver = d.Driver(port)
                caps = driver.open()
                result["accept_insecure_certs"] = caps["acceptInsecureCerts"]
                try:
                    driver.call("/url", {"url": f"https://127.0.0.1:{bad}/"})
                except d.ERRORS as error:
                    result["navigation_error_type"] = type(error).__name__
                deadline = time.monotonic() + 5
                while not alerts and time.monotonic() < deadline:
                    time.sleep(0.1)
                result["native_peer_TLS_alerts"] = list(alerts)
                result["untrusted_application_requests"] = len(visits)
                result["untrusted_certificate_rejected"] = (
                    bool(
                        set(alerts)
                        & {
                            "TLSV1_ALERT_UNKNOWN_CA",
                            "SSLV3_ALERT_CERTIFICATE_UNKNOWN",
                            "SSLV3_ALERT_BAD_CERTIFICATE",
                        }
                    )
                    and not visits
                )
                try:
                    driver.call(
                        "/url", {"url": "https://example.com/?dash006-TLS-positive=1"}
                    )
                    deadline = time.monotonic() + 20
                    matched = False
                    while time.monotonic() < deadline:
                        if (
                            driver.command(
                                "GET", "/session/" + driver.session + "/title"
                            )
                            == "Example Domain"
                        ):
                            matched = True
                            break
                        time.sleep(0.25)
                    result["trusted_public_TLS_positive"] = matched
                except d.ERRORS as error:
                    result["trusted_control_error_type"] = type(error).__name__
    except (*d.ERRORS, KeyboardInterrupt) as error:
        result["error_type"] = type(error).__name__
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)
        if driver is not None:
            try:
                driver.close()
            except d.ERRORS:
                result["session_cleanup_failed"] = True
        if process is not None:
            d.stop(process)
        stopped = []
        for port in owned:
            with socket.socket() as channel:
                channel.settimeout(0.5)
                stopped.append(channel.connect_ex(("127.0.0.1", port)) != 0)
        result["all_owned_listeners_stopped"] = bool(stopped) and all(stopped)
        result["elapsed_from_original_start_seconds"] = (
            datetime.now(UTC) - started
        ).total_seconds()
        result["completed_at"] = datetime.now(UTC).isoformat()
        (d.ROOT / "TLS-evidence-result.json").write_text(
            json.dumps(result, indent=2) + "\n"
        )
        print(json.dumps(result))


if __name__ == "__main__":
    main()
