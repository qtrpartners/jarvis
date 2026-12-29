"""The actual coordinator collects evidence before cleanup, without qualifying."""

import base64
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import browser_probe
import diagnostic_clients as client
import diagnostic_window as window


@pytest.mark.parametrize(
    "fault", [None, "capture_before", "capture_after", "subject", "browser_failure"]
)
def test_real_diagnostic_dispatch_collects_before_cleanup_or_blocks(
    tmp_path, monkeypatch, fault
):
    output = tmp_path / "runs" / ("candidate-qualification-macos-" + "a" * 32)
    output.mkdir(parents=True)
    monkeypatch.setattr(client, "ROOT", tmp_path)
    monkeypatch.setattr(browser_probe, "validate", lambda *_: None)
    monkeypatch.setattr(client, "native_environment", lambda *_: [])
    monkeypatch.setattr(
        client, "open_relay", lambda *_: (1234, tmp_path / "control", "local")
    )
    events = []
    monkeypatch.setattr(client, "close_relay", lambda *_: events.append("close_relay"))
    monkeypatch.setattr(
        client, "remove_client_stores", lambda *_: events.append("remove_stores") or []
    )
    manifest = {
        "files": {
            "browser_probe.py": {"sha256": "a" * 64},
            "diagnostic_browser.py": {"sha256": "b" * 64},
        }
    }
    config = {"ca_pem_base64": base64.b64encode(b"synthetic public CA").decode()}
    run = SimpleNamespace(
        state={},
        output=output,
        operation="a" * 32,
        remote="/owned",
        manifest=manifest,
        remaining=lambda: 550,
        save=lambda: None,
        controller_proof=lambda name: events.append(name),
        clean_app=lambda: events.append("clean_app") or {},
    )

    def collect(name):
        events.append(name)
        if (fault == "capture_before" and name.startswith("before")) or (
            fault == "capture_after" and name.startswith("after")
        ):
            raise RuntimeError("SyntheticCaptureMismatch")

    run.collect_capture = collect
    run.ssh = lambda *_: json.dumps(config)

    def command(args, timeout):
        if "--overall-seconds" not in args:
            return "{}"
        events.append("browser_launch")
        assert Path(args[1]).name == "diagnostic_browser.py"
        assert args[args.index("--overall-seconds") + 1] == "240" and timeout == 260
        directory = Path(args[args.index("--directory") + 1])
        profile = {
            key: False
            for key in [
                "ignore_https_errors",
                "bypass_csp",
                "network_notify_changed_override",
            ]
        }
        profile["chromium_sandbox_requested"] = True
        report = {
            "diagnostic_only": True,
            "diagnostic_adapter_sha256": "b" * 64,
            "harness_sha256": "a" * 64,
            "browser_version": "159.0.8154.113",
            "case": "macos-arm64-chrome",
            "architecture": "arm64",
            "source_revision": client.base.SOURCE,
            "image": client.base.IMAGE,
            "profile": profile,
            "tls": {
                k: {
                    v: True
                    for v in [
                        "chain_and_hostname_verified",
                        "exact_leaf_verified",
                        "untrusted_chain_rejected",
                    ]
                }
                for k in ["hub", "alice", "bob"]
            },
            "diagnostic_completed": fault != "browser_failure",
            "diagnostic_terminal": "http500",
            "qualified_client_slice": False,
            "browser_closed": True,
            "cleanup_errors": [],
            "phase_budget_seconds": 240,
            "phase_budget_expired": False,
        }
        if fault == "subject":
            report["diagnostic_adapter_sha256"] = "c" * 64
        (directory / "browser-result.json").write_text(json.dumps(report))
        raise RuntimeError("ChildStoppedOnHTTP500")

    run.run = command
    if fault:
        with pytest.raises(RuntimeError):
            client.qualify(run)
        assert run.state.get("diagnostic_completed") is not True
    else:
        client.qualify(run)
        assert run.state["diagnostic_completed"] is True
        assert (
            run.state["qualified_phase"] is False
            and run.state["qualified_clients"] == []
        )
    if fault == "capture_before":
        assert "browser_launch" not in events and "remove_stores" not in events
    else:
        assert (
            events.index("after-initial-viewer-capture.json")
            < events.index("close_relay")
            < events.index("remove_stores")
        )
        assert events.index("after-initial-viewer-capture.json") < len(events) - 1


@pytest.mark.parametrize("remaining", [379, 240, 0, -1, True, 380.0])
def test_partial_initial_diagnostic_window_never_launches(remaining):
    with pytest.raises(RuntimeError):
        window.reserve(remaining, "chrome")


def test_initial_diagnostic_budget_is_distinct_and_fixed():
    reservation = window.reserve(380, "chrome")
    assert reservation["configured_browser_seconds"] == 240
    assert reservation["coordinator_timeout_seconds"] == 260
    assert reservation["post_case_reserve_seconds"] == 120
    assert (
        reservation["diagnostic_only"] is True
        and reservation["client_budget_clipped"] is False
    )
