"""A WebKit or foreign driver must never be credited as native Safari evidence."""

import pytest

from tests.test_dashboard.browser_runtime import launch_options, selected_browser
from tests.test_dashboard.safari_probe import loopback_url


@pytest.mark.parametrize("name", ["chromium", "chrome", "firefox", "webkit", "safari"])
def test_explicit_browser_selection(monkeypatch, name):
    monkeypatch.setenv("JARVIS_DASHBOARD_BROWSER", name)
    assert selected_browser() == name


def test_unknown_browser_and_safari_substitution_rejected(monkeypatch):
    monkeypatch.setenv("JARVIS_DASHBOARD_BROWSER", "other")
    with pytest.raises(ValueError):
        selected_browser()
    with pytest.raises(ValueError, match="Native Safari"):
        launch_options("safari")
    assert "args" not in launch_options("firefox")


def test_host_network_notification_isolation_requires_explicit_firefox_fixture():
    assert "firefox_user_prefs" not in launch_options("firefox")
    fixture = launch_options("firefox", docker_fixture=True)
    assert fixture["firefox_user_prefs"] == {"network.notify.changed": False}
    assert "ignore_https_errors" not in fixture and "bypass_csp" not in fixture
    for browser in ["chromium", "chrome", "webkit"]:
        assert launch_options(browser, docker_fixture=True) == launch_options(browser)


@pytest.mark.parametrize(
    "url",
    [
        "http://foreign.invalid:1",
        "https://127.0.0.1:1",
        "http://user:secret@127.0.0.1:1",
        "http://127.0.0.1:1?token=secret",
        "http://127.0.0.1:1#fragment",
    ],
)
def test_native_component_probe_does_not_accept_external_or_credential_urls(url):
    with pytest.raises(ValueError):
        loopback_url(url)
