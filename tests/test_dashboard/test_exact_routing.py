"""Exact-release request parsing and replacement-session routing boundaries."""

from types import SimpleNamespace

import pytest
from tornado import web

from jobs.common.dashboard import hub, server
from jobs.common.dashboard.pins import ReleasePin, runtime_relative, session_prefix


def test_native_browser_wait_observes_exact_session_routes_and_rejects_invalid_versions():
    from tests.test_dashboard.load_browser import dashboard_or_consent

    origin = "https://owned-fixture.invalid/user/viewer/dashboard/"
    assert dashboard_or_consent(origin)
    assert dashboard_or_consent(origin + "sessions/" + "a" * 32 + "/")
    assert dashboard_or_consent("https://owned-fixture.invalid/hub/api/oauth2/authorize")
    for suffix in ("sessions/invalid/", "sessions/" + "a" * 31 + "/", "sessions/../", "api/query"):
        assert not dashboard_or_consent(origin + suffix)


def test_native_load_timings_match_exact_session_widget_requests():
    from tests.test_dashboard.load_browser import widget_request

    base = "/user/owned_viewer/dashboard/"
    endpoint = "api/kernel/set_ui_element_value"
    assert widget_request(base + endpoint)
    assert widget_request(base + "sessions/" + "a" * 32 + "/" + endpoint)
    assert not widget_request(base + "sessions/invalid/" + endpoint)
    assert not widget_request(base + "sessions/" + "a" * 32 + "/api/query")


def test_release_pin_requires_a_complete_bounded_tuple():
    values = {"release": "a" * 32, "generation": "1", "sha256": "b" * 64}
    request = SimpleNamespace(get_query_argument=lambda key, default=None: values.get(key, default))
    pin = hub.release_pin(request)
    assert pin == ReleasePin(release="a" * 32, generation=1, sha256="b" * 64)
    assert pin.query().startswith("release=" + "a" * 32 + "&generation=1&sha256=")
    values.pop("generation")
    with pytest.raises(web.HTTPError) as denied:
        hub.release_pin(request)
    assert denied.value.status_code == 400
    values.clear()
    assert hub.release_pin(request) is None


@pytest.mark.parametrize("suffix", ["", "assets/index.js", "api/version", "ws"])
def test_runtime_prefix_matches_only_its_immutable_session(suffix):
    sid = "a" * 32
    path = session_prefix(sid) + "/" + suffix
    assert runtime_relative(path, sid) == "/dashboard/" + suffix
    with pytest.raises(ValueError):
        runtime_relative(path, "b" * 32)


def test_runtime_guards_pinned_paths_before_proxy_and_preserves_legacy_diagnostics(monkeypatch):
    sid = "a" * 32
    monkeypatch.setenv("JUPYTERHUB_SERVICE_PREFIX", "/user/viewer/")
    monkeypatch.setattr(server, "settings", lambda: ({}, {"session_id": sid}, None))
    handler = SimpleNamespace(
        request=SimpleNamespace(path="/user/viewer" + session_prefix(sid) + "/ws")
    )
    assert server.relative(handler) == "/dashboard/ws"
    handler.request.path = "/user/viewer" + session_prefix("b" * 32) + "/assets/index.js"
    with pytest.raises(web.HTTPError) as denied:
        server.relative(handler)
    assert denied.value.status_code == 404

    class Proxy(server.GuardedProxy):
        def __init__(self):
            self.absolute_url = True
            self.request = SimpleNamespace(query="")

        def _get_context_path(self, host, port):
            return "/user/viewer/dashboard/"

    proxy = Proxy()
    for path in ("health", "sessions/" + sid + "/api/version"):
        url = proxy.get_client_uri("http", "127.0.0.1", 1234, path)
        assert "/dashboard/sessions/" + sid + "/" in url
        assert "/sessions/" + sid + "/sessions/" not in url
