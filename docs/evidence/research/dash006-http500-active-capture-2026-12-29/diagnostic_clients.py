"""Native macOS clients through a task-only IAP relay and normal profile CA trust."""

import base64
import hashlib
import json
import platform
import plistlib
import re
import shlex
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import connect_proxy
import coordinator_base as base
from diagnostic_window import MINIMUM_CASE_SECONDS, reserve

ROOT = Path(__file__).resolve().parent
BUNDLE = (
    ROOT.parent
    / "macos-package-preflight/expanded/GoogleChrome.pkg/Payload/Google Chrome.app"
)
CHROME = BUNDLE / "Contents/MacOS/Google Chrome"
PACKAGE = ROOT.parent / "macos-package-preflight/GoogleChrome.pkg"
PACKAGE_SHA = "6884f1f65cb8d4514f8855bd97d2e4ba1b2745f294e2cbb4c6323f1a94ff55d5"
CERTUTIL = Path("/opt/homebrew/opt/nss/bin/certutil")
FIREFOX_CACHE = Path("/Users/josh/Library/Caches/ms-playwright")


def native_environment(directory, ca):
    if not FIREFOX_CACHE.is_dir() or FIREFOX_CACHE.is_symlink():
        raise RuntimeError("MissingNativeFirefoxCache")
    return [
        "/usr/bin/env",
        "PLAYWRIGHT_BROWSERS_PATH=" + str(FIREFOX_CACHE),
        "NODE_EXTRA_CA_CERTS=" + str(ca),
        "HOME=" + str(directory / "home"),
        "DEBUG=",
        "PWDEBUG=0",
    ]


def local_preflight(run):
    from playwright.sync_api import sync_playwright

    if platform.system() != "Darwin" or platform.machine() != "arm64":
        raise RuntimeError("WrongNativeMacHost")
    if not CERTUTIL.is_file() or not CHROME.is_file():
        raise RuntimeError("MissingNativeClient")
    if hashlib.sha256(PACKAGE.read_bytes()).hexdigest() != PACKAGE_SHA:
        raise RuntimeError("ChromePackageHashMismatch")
    run.run(["codesign", "--verify", "--deep", "--strict", str(BUNDLE)], 45)
    run.run(["spctl", "--assess", "--type", "execute", str(BUNDLE)], 45)
    identity = subprocess.run(
        ["codesign", "--display", "--verbose=4", str(BUNDLE)],
        capture_output=True,
        text=True,
        check=True,
        timeout=20,
    )
    if "TeamIdentifier=EQHXZ8M8AV" not in identity.stderr:
        raise RuntimeError("WrongChromeIdentity")
    info = plistlib.loads((BUNDLE / "Contents/Info.plist").read_bytes())
    if info["CFBundleShortVersionString"] != "159.0.8154.113":
        raise RuntimeError("WrongNativeChromeVersion")
    native_environment(ROOT, ROOT / "unused-ca.pem")
    adapter = ROOT / "native_control.py"
    if (
        not adapter.is_file()
        or adapter.is_symlink()
        or adapter.stat().st_mode & 0o777 != 0o700
    ):
        raise RuntimeError("NativeControlAdapterUnavailable")
    with sync_playwright() as runtime:
        firefox = Path(runtime.firefox.executable_path)
    if not firefox.is_file() or not firefox.resolve().is_relative_to(FIREFOX_CACHE):
        raise RuntimeError("WrongNativeFirefoxCache")
    firefox_app = next(path for path in firefox.parents if path.suffix == ".app")
    firefox_info = plistlib.loads((firefox_app / "Contents/Info.plist").read_bytes())
    if firefox_info["CFBundleShortVersionString"] != "146.0.1":
        raise RuntimeError("WrongNativeFirefoxVersion")
    if "arm64" not in run.run(["/usr/bin/file", "-b", str(firefox)], 15):
        raise RuntimeError("WrongNativeFirefoxArchitecture")
    return {
        "os": "macOS",
        "os_version": platform.mac_ver()[0],
        "architecture": platform.machine(),
        "chrome_version": info["CFBundleShortVersionString"],
        "google_team": "EQHXZ8M8AV",
        "package_sha256": PACKAGE_SHA,
        "deep_strict_signature_valid": True,
        "gatekeeper_accepted": True,
        "firefox_version": firefox_info["CFBundleShortVersionString"],
        "firefox_executable_sha256": hashlib.sha256(firefox.read_bytes()).hexdigest(),
        "firefox_cache": str(FIREFOX_CACHE),
        "firefox_native_arm64": True,
        "task_HOME_does_not_change_browser_cache": True,
        "global_trust_or_proxy_changed": False,
    }


def close_relay(run):
    if run.proxy:
        connect_proxy.close(run.proxy, run.proxy_thread)
        run.proxy = None
        run.proxy_thread = None
    base.stop_process(run.tunnel)
    run.tunnel = None
    path = run.state.get("temporary_ssh_control_socket")
    if path:
        expected = "/private/tmp/jarvis-d6-" + run.operation[:16] + ".sock"
        if path != expected:
            raise RuntimeError("ForeignControlSocket")
        Path(path).unlink(missing_ok=True)


def open_relay(run, config):
    close_relay(run)
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    control = Path("/private/tmp/jarvis-d6-" + run.operation[:16] + ".sock")
    if control.exists():
        raise RuntimeError("ControlSocketAlreadyExists")
    run.state["temporary_ssh_control_socket"] = str(control)
    run.save()
    with (run.output / "private-native-iap.log").open("ab") as log:
        run.tunnel = subprocess.Popen(
            [
                base.GC,
                "compute",
                "ssh",
                base.VM,
                "--tunnel-through-iap",
                *base.FLAGS,
                "--ssh-flag=-N",
                "--ssh-flag=-oControlMaster=yes",
                "--ssh-flag=-oControlPath=" + str(control),
                "--ssh-flag=-oExitOnForwardFailure=yes",
                "--ssh-flag=-L127.0.0.1:" + str(port) + ":10.253.120.10:443",
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    end = time.monotonic() + 45
    while True:
        if run.tunnel.poll() is not None:
            raise RuntimeError("NativeTunnelExited")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                break
        except OSError:
            if time.monotonic() >= end:
                raise TimeoutError("NativeTunnelNotReady") from None
            time.sleep(0.2)
    hosts = {
        urlsplit(origin).hostname
        for origin in [config["base_url"], *config["origins"].values()]
    }
    if len(hosts) != 3:
        raise RuntimeError("WrongNativeOriginSet")
    run.proxy, run.proxy_thread = connect_proxy.create(
        "127.0.0.1", 0, ("127.0.0.1", port), hosts
    )
    return port, control, "http://127.0.0.1:" + str(run.proxy.server_port)


def remove_client_stores(directory):
    if (
        directory.is_symlink()
        or directory.name not in {"macos-arm64-firefox", "macos-arm64-chrome"}
        or directory.parent.parent.resolve() != (ROOT / "runs").resolve()
        or not re.fullmatch(
            r"candidate-qualification-macos-[0-9a-f]{32}", directory.parent.name
        )
    ):
        raise RuntimeError("UnsafeNativeDirectory")
    errors = []
    for name in ["chrome-profile", "firefox-profile", "home"]:
        path = directory / name
        if path.exists():
            if path.is_symlink() or path.parent != directory:
                raise RuntimeError("UnsafeNativeProfileCleanup")
            shutil.rmtree(path)
    for name in ["client-config.json", "task-ca.pem"]:
        (directory / name).unlink(missing_ok=True)
    if any(
        (directory / name).exists()
        for name in [
            "chrome-profile",
            "firefox-profile",
            "home",
            "client-config.json",
            "task-ca.pem",
        ]
    ):
        errors.append("native_stores")
    return errors


def validate_result(browser, result, manifest):
    expected = {"firefox": "146.0.1", "chrome": "159.0.8154.113"}
    if not (
        result.get("qualified_client_slice")
        and result.get("browser_version") == expected[browser]
        and result.get("case") == "macos-arm64-" + browser
        and result.get("architecture") == "arm64"
        and result.get("source_revision") == base.SOURCE
        and result.get("image") == base.IMAGE
        and result.get("harness_sha256")
        == manifest["files"]["browser_probe.py"]["sha256"]
        and result.get("browser_closed")
        and result.get("cleanup_errors") == []
        and result.get("client_fixture_cleanup_errors") == []
    ):
        raise RuntimeError("NativeClientNotQualified")
    profile = result["profile"]
    if (
        profile["ignore_https_errors"]
        or profile["bypass_csp"]
        or profile["network_notify_changed_override"]
    ):
        raise RuntimeError("NativeProfilePolicyMismatch")
    if (
        browser == "firefox"
        and result.get("actual_profile_network_notify_override") is not False
    ):
        raise RuntimeError("NativeFirefoxPreferenceUnobserved")
    if browser == "chrome" and profile.get("chromium_sandbox_requested") is not True:
        raise RuntimeError("NativeChromeSandboxUnobserved")


def validate_observations(result):
    for key in ["group_revocation", "source_revocation"]:
        value = result.get(key, {})
        if not (
            value.get("passed") is True
            and value.get("method") == "bounded-persistent-observer"
            and value.get("five_second_observation_passed") is True
            and value.get("clock_starts_before_mutation_dispatch") is True
            and value.get("scope_bound_operation_case_action_nonce") is True
            and value.get("deadline_seconds") == 5
            and value.get("observer_process_stopped") is True
            and type(value.get("seconds")) in {int, float}
            and 0 <= value["seconds"] <= 5
            and type(value.get("native_state_receipt_seconds")) in {int, float}
            and 0 <= value["native_state_receipt_seconds"] <= 5
            and type(value.get("denial_seconds")) in {int, float}
            and 0 <= value["denial_seconds"] <= 5
        ):
            raise RuntimeError("PersistentRevocationNotQualified")


def validate_diagnostic(result, manifest):
    if not (
        result.get("diagnostic_only") is True
        and result.get("diagnostic_adapter_sha256")
        == manifest["files"]["diagnostic_browser.py"]["sha256"]
        and result.get("harness_sha256")
        == manifest["files"]["browser_probe.py"]["sha256"]
        and result.get("browser_version") == "159.0.8154.113"
        and result.get("case") == "macos-arm64-chrome"
        and result.get("architecture") == "arm64"
        and result.get("source_revision") == base.SOURCE
        and result.get("image") == base.IMAGE
    ):
        raise RuntimeError("DiagnosticSubjectMismatch")
    profile = result["profile"]
    if (
        any(
            profile[key] is not False
            for key in [
                "ignore_https_errors",
                "bypass_csp",
                "network_notify_changed_override",
            ]
        )
        or profile.get("chromium_sandbox_requested") is not True
    ):
        raise RuntimeError("DiagnosticProfilePolicyMismatch")
    if set(result.get("tls", {})) != {"hub", "alice", "bob"} or not all(
        all(
            value.get(key) is True
            for key in [
                "chain_and_hostname_verified",
                "exact_leaf_verified",
                "untrusted_chain_rejected",
            ]
        )
        for value in result["tls"].values()
    ):
        raise RuntimeError("DiagnosticTLSNotVerified")


def qualify(run):
    completed = []
    for browser in ["chrome"]:
        if run.remaining() < MINIMUM_CASE_SECONDS:
            run.state["budget_stopped_before_browser"] = "macos-" + browser
            break
        run.controller_proof("before-macos-" + browser + "-controller.json")
        run.collect_capture("before-client-active-capture.json")
        base.write(
            run.output / ("before-macos-" + browser + "-cleanup.json"), run.clean_app()
        )
        case = "macos-arm64-" + browser
        directory = run.output / case
        directory.mkdir(mode=0o700)
        (directory / "home").mkdir(mode=0o700)
        result = {
            "case": case,
            "browser": browser,
            "qualified_client_slice": False,
            "owner_acceptance": False,
            "private_GCP_qualification_scope": "initial-viewer HTTP500 diagnosis only; no qualification",
            "diagnostic_only": True,
        }
        original_error = None
        try:
            config = json.loads(
                run.ssh(
                    base.PREFIX
                    + base.PYTHON
                    + " "
                    + shlex.quote(run.remote + "/provider_control.py")
                    + " prepare "
                    + run.operation
                    + " "
                    + case,
                    45,
                )
            )
            base.write(directory / "client-config.json", config)
            ca = directory / "task-ca.pem"
            ca.write_bytes(base64.b64decode(config["ca_pem_base64"], validate=True))
            ca.chmod(0o600)
            from browser_probe import validate

            validate(config, ca)
            port, control, proxy = open_relay(run, config)
            if browser == "firefox":
                profile = directory / "firefox-profile"
                profile.mkdir(mode=0o700)
                run.run(
                    [
                        str(CERTUTIL),
                        "-N",
                        "--empty-password",
                        "-d",
                        "sql:" + str(profile),
                    ],
                    20,
                )
                run.run(
                    [
                        str(CERTUTIL),
                        "-A",
                        "-d",
                        "sql:" + str(profile),
                        "-n",
                        "DASH006 temporary task CA",
                        "-t",
                        "C,,",
                        "-i",
                        str(ca),
                    ],
                    20,
                )
            else:
                command = native_environment(directory, ca) + [
                    sys.executable,
                    str(ROOT / "mac_profile_trust.py"),
                    "--directory",
                    str(directory),
                    "--binary",
                    str(CHROME),
                    "--proxy",
                    proxy,
                ]
                base.write(
                    directory / "profile-trust-receipt.json",
                    json.loads(run.run(command, 45)),
                )
            reservation = reserve(run.remaining(), browser)
            base.write(directory / "client-window-reservation.json", reservation)
            result["client_window_reservation"] = reservation
            args = native_environment(directory, ca) + [
                sys.executable,
                str(ROOT / "diagnostic_browser.py"),
                "--directory",
                str(directory),
                "--browser",
                browser,
                "--chrome-binary",
                str(CHROME),
                "--control-script",
                run.remote + "/provider_control.py",
                "--control-python",
                base.PYTHON,
                "--remote-control",
                str(ROOT / "native_control.py"),
                "--ssh-control-path",
                str(control),
                "--observer-script",
                run.remote + "/qualification_server.py",
                "--forward-port",
                str(port),
                "--proxy",
                proxy,
                "--overall-seconds",
                str(reservation["configured_browser_seconds"]),
            ]
            run.run(args, reservation["coordinator_timeout_seconds"])
        except base.ERRORS as error:
            original_error = error
            result["coordinator_error_type"] = type(error).__name__
        finally:
            path = directory / "browser-result.json"
            if path.is_file():
                try:
                    if path.stat().st_size > 1048576:
                        raise ValueError("NativeReportTooLarge")
                    result.update(json.loads(path.read_text()))
                except (OSError, ValueError, TypeError) as error:
                    result["qualified_client_slice"] = False
                    result["browser_report_error_type"] = type(error).__name__
            if browser == "firefox":
                preferences = directory / "firefox-profile/prefs.js"
                try:
                    result["actual_profile_network_notify_override"] = (
                        'user_pref("network.notify.changed"' in preferences.read_text()
                        if preferences.is_file()
                        else None
                    )
                except (OSError, UnicodeError) as error:
                    result["actual_profile_network_notify_override"] = None
                    result["profile_observation_error_type"] = type(error).__name__
                if result["actual_profile_network_notify_override"] is not False:
                    result["qualified_client_slice"] = False
            try:
                run.collect_capture("after-initial-viewer-capture.json")
            except base.ERRORS as error:
                result["capture_collection_error_type"] = type(error).__name__
                original_error = error
            errors = []
            try:
                close_relay(run)
            except base.ERRORS as error:
                errors.append("relay_" + type(error).__name__)
            try:
                errors.extend(remove_client_stores(directory))
            except base.ERRORS as error:
                errors.append("stores_" + type(error).__name__)
            result["client_fixture_cleanup_errors"] = errors
            result["ephemeral_browser_stores_removed"] = not errors
            result["client_network"] = {
                "authenticated_IAP_loopback_relay": True,
                "approved_TLS_origin_count": 3,
                "TLS_terminated_by_relay": False,
                "global_DNS_proxy_trust_changed": False,
                "cross_VM_firewall_qualified": False,
            }
            base.write(
                run.output / ("macos-" + browser + "-controlled-result.json"), result
            )
            base.write(
                run.output / ("after-macos-" + browser + "-cleanup.json"),
                run.clean_app(),
            )
        expected = result.get("diagnostic_terminal") in {
            "http500",
            "initial_viewers_complete_no_500",
        }
        if (
            result.get("diagnostic_completed") is not True
            or not expected
            or result.get("qualified_client_slice") is not False
            or result.get("browser_closed") is not True
            or result.get("client_fixture_cleanup_errors") != []
            or result.get("cleanup_errors") != []
            or result.get("phase_budget_seconds") != 240
            or result.get("phase_budget_expired") is not False
            or result.get("capture_collection_error_type")
        ):
            if original_error is not None:
                raise original_error
            raise RuntimeError("InitialDiagnosticIncomplete")
        validate_diagnostic(result, run.manifest)
        run.controller_proof("after-initial-diagnostic-controller.json")
        completed.append(browser)
        run.state["diagnostic_completed"] = True
        run.state["diagnostic_terminal"] = result["diagnostic_terminal"]
        run.state["capture_collected_before_client_cleanup"] = True
        run.save()
    run.state["qualified_clients"] = []
    run.state["qualified_phase"] = False
    run.save()
