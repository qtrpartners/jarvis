"""Full native Firefox/Chrome windows, capture and fail-first orchestration."""

import base64
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import browser_probe
import client_window as window
import mac_clients


@pytest.mark.parametrize("remaining", [539, 400, 120, 0, -1, True, 540.0])
def test_partial_window_never_becomes_a_shorter_client_run(remaining):
    with pytest.raises(RuntimeError, match="InsufficientFullNativeClientWindow"):
        window.reserve(remaining, "firefox")


@pytest.mark.parametrize("remaining", [540, 541, 1860])
def test_full_window_keeps_exit_and_post_case_reserves(remaining):
    value = window.reserve(remaining, "firefox")
    assert value["configured_browser_seconds"] == 400
    assert value["coordinator_timeout_seconds"] == 420
    assert value["post_case_reserve_seconds"] == 120
    assert value["client_budget_clipped"] is False


def test_no_preparation_if_full_first_case_is_unavailable():
    run = SimpleNamespace(
        state={},
        remaining=lambda: 719,
        save=lambda: None,
        controller_proof=lambda *_: pytest.fail("no partial case"),
    )
    mac_clients.qualify(run)
    assert run.state["budget_stopped_before_browser"] == "macos-firefox"
    assert (
        run.state["qualified_clients"] == [] and run.state["qualified_phase"] is False
    )


def report(browser):
    observation = {
        "passed": True,
        "method": "bounded-persistent-observer",
        "five_second_observation_passed": True,
        "clock_starts_before_mutation_dispatch": True,
        "scope_bound_operation_case_action_nonce": True,
        "deadline_seconds": 5,
        "observer_process_stopped": True,
        "seconds": 1.0,
        "native_state_receipt_seconds": 1.0,
        "denial_seconds": 0.5,
    }
    return {
        "qualified_client_slice": True,
        "browser_version": "146.0.1" if browser == "firefox" else "159.0.8154.113",
        "case": "macos-arm64-" + browser,
        "architecture": "arm64",
        "source_revision": mac_clients.base.SOURCE,
        "image": mac_clients.base.IMAGE,
        "harness_sha256": "a" * 64,
        "browser_closed": True,
        "cleanup_errors": [],
        "profile": {
            "ignore_https_errors": False,
            "bypass_csp": False,
            "network_notify_changed_override": False,
            "chromium_sandbox_requested": True,
        },
        "group_revocation": observation,
        "source_revocation": observation,
        "phase_budget_seconds": 400,
        "phase_budget_expired": False,
    }


@pytest.mark.parametrize(
    "remaining,failure,expected,phase_pass,raises",
    [
        ([1000, 539], None, [], False, True),
        ([1800, 1400, 900, 540], None, ["firefox", "chrome"], True, False),
        ([1800, 1400, 719], None, ["firefox"], False, False),
        ([1800, 1400], "child", ["firefox"], False, True),
        ([1800, 1400], "capture", ["firefox"], False, True),
        ([1800], "admission", [], False, True),
    ],
)
def test_actual_full_dispatch_preserves_order_windows_capture_and_first_failure(
    tmp_path, monkeypatch, remaining, failure, expected, phase_pass, raises
):
    output = tmp_path / "runs" / ("candidate-qualification-macos-" + "a" * 32)
    output.mkdir(parents=True)
    monkeypatch.setattr(mac_clients, "ROOT", tmp_path)
    monkeypatch.setattr(browser_probe, "validate", lambda *_: None)
    monkeypatch.setattr(mac_clients, "native_environment", lambda *_: [])
    monkeypatch.setattr(
        mac_clients, "open_relay", lambda *_: (1234, tmp_path / "socket", "local")
    )
    events, launched = [], []
    monkeypatch.setattr(mac_clients, "close_relay", lambda *_: events.append("close"))
    monkeypatch.setattr(
        mac_clients,
        "remove_client_stores",
        lambda p: events.append("stores-" + p.name) or [],
    )
    clock = iter(remaining)
    run = SimpleNamespace(
        state={},
        output=output,
        operation="a" * 32,
        remote="/owned",
        remaining=lambda: next(clock),
        save=lambda: None,
        controller_proof=lambda *_: None,
        clean_app=dict,
        manifest={"files": {"browser_probe.py": {"sha256": "a" * 64}}},
    )

    def admission(count, filename):
        events.append("admission-" + str(count))
        if failure == "admission":
            raise RuntimeError("InsufficientFullJourneyAdmissionBudget")

    def capture(filename):
        events.append(filename)
        if failure == "capture" and filename.startswith("after"):
            raise RuntimeError("CaptureCollectionFailed")

    run.require_admission_budget, run.collect_capture = admission, capture
    run.ssh = lambda *_: json.dumps(
        {"ca_pem_base64": base64.b64encode(b"synthetic public CA").decode()}
    )

    def command(arguments, timeout):
        if "--overall-seconds" not in arguments:
            return "{}"
        browser = arguments[arguments.index("--browser") + 1]
        directory = Path(arguments[arguments.index("--directory") + 1])
        launched.append(browser)
        assert (
            arguments[arguments.index("--overall-seconds") + 1] == "400"
            and timeout == 420
        )
        assert Path(arguments[1]).name == "browser_probe.py"
        if failure == "child":
            raise RuntimeError("FirstRequiredClientFailure")
        (directory / "browser-result.json").write_text(json.dumps(report(browser)))
        if browser == "firefox":
            (directory / "firefox-profile/prefs.js").write_text("// no override\n")
        return ""

    run.run = command
    if raises:
        with pytest.raises(RuntimeError):
            mac_clients.qualify(run)
    else:
        mac_clients.qualify(run)
        assert run.state["qualified_phase"] is phase_pass
    assert launched == expected
    if "firefox" in launched:
        assert events.index("after-macos-firefox-capture.json") < events.index("close")
    if len(expected) == 2:
        assert events.index("admission-2") < events.index("admission-1")
