"""Select a real browser explicitly; record the native client without claiming support."""

import hashlib
import os
import platform
import subprocess
from pathlib import Path


def selected_browser():
    name = os.environ.get("JARVIS_DASHBOARD_BROWSER", "chromium")
    if name not in {"chromium", "chrome", "firefox", "webkit", "safari"}:
        raise ValueError("Unsupported dashboard qualification browser")
    return name


def launch_options(name, *, docker_fixture=False):
    if name == "safari":
        raise ValueError("Native Safari requires SafariDriver; WebKit cannot substitute for it")
    options = {"headless": True}
    if name in {"chromium", "chrome"}:
        options["args"] = ["--no-sandbox"]
    if name == "chrome":
        if binary := os.environ.get("JARVIS_DASHBOARD_CHROME_BINARY"):
            if not Path(binary).is_absolute() or not Path(binary).is_file():
                raise ValueError("An existing absolute Chrome binary is required")
            options["executable_path"] = binary
        else:
            options["channel"] = "chrome"
    if name == "firefox" and docker_fixture:
        # Cold viewer startup creates host Docker interfaces. Firefox's host
        # topology notification can abort a healthy pending loopback POST.
        # Suppress that fixture-only notification in this disposable profile;
        # real socket failures, CSP, TLS and application readiness still apply.
        options["firefox_user_prefs"] = {"network.notify.changed": False}
    return options


def engine(runtime, name):
    return getattr(runtime, "chromium" if name == "chrome" else name)


def client_identity(name, version):
    return {
        "browser": name,
        "browser_version": version,
        "os": platform.system(),
        "os_release": platform.release(),
        "os_version": platform.version(),
        "architecture": platform.machine(),
        "native_safari": name == "safari" and platform.system() == "Darwin",
        "provider_acceptance": False,
    }


def harness_identity():
    root = Path(__file__).resolve().parents[2]
    files = [
        "tests/test_dashboard/" + name
        for name in [
            "browser_runtime.py",
            "network_namespace.py",
            "safari_probe.py",
            "test_run_mode.py",
            "test_linux.py",
            "load_browser.py",
            "load_diagnostics.py",
            "load_qualification.py",
            "navigation_probe.py",
            "navigation_hub.py",
        ]
    ]
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    dirty = subprocess.check_output(
        ["git", "status", "--porcelain", "--", *files], cwd=root, text=True
    )
    return {
        "git_revision": revision,
        "dirty": bool(dirty.strip()),
        "files": {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in files},
    }
