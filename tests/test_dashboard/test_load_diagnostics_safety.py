"""Failure diagnostics must not retain fixture widget values or bearer URLs."""

import asyncio
from types import SimpleNamespace

import pytest

from tests.test_dashboard.load_browser import (
    activity_diagnostic,
    dashboard_or_consent,
    observe_transport,
)


@pytest.mark.parametrize(
    "url",
    [
        "https://fixture.invalid/user/account/dashboard/",
        "https://fixture.invalid/hub/api/oauth2/authorize?client_id=fixture",
    ],
)
def test_actual_routing_destination_is_observed(url):
    assert dashboard_or_consent(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://fixture.invalid/hub/login?next=/user/account/dashboard/",
        "https://fixture.invalid/hub/home?next=/hub/api/oauth2/authorize",
        "https://fixture.invalid/foreign/oauth2/authorize",
    ],
)
def test_query_text_or_lookalike_path_is_not_destination_readiness(url):
    assert not dashboard_or_consent(url)


class Locator:
    async def count(self):
        return 1

    async def evaluate(self, expression):
        return 8

    async def is_visible(self):
        return False


class Page:
    url = "https://private.example/dashboard/?token=must-not-be-recorded"

    def is_closed(self):
        return False

    def get_by_role(self, role):
        return Locator()

    def get_by_text(self, text, exact):
        return Locator()

    async def evaluate(self, expression):
        return False


def test_activity_diagnostic_excludes_urls_and_widget_payloads():
    result = asyncio.run(activity_diagnostic(Page(), 9, "private expected widget payload"))
    assert result == {
        "closed": False,
        "at_oauth": False,
        "at_dashboard": True,
        "document_has_focus": False,
        "slider_count": 1,
        "at_requested_slider_value": False,
        "expected_result_visible": False,
        "data_unavailable_visible": False,
    }
    assert "private" not in str(result) and "8" not in str(result) and "9" not in str(result)


def test_activity_diagnostic_does_not_record_exception_text():
    class Broken(Page):
        async def evaluate(self, expression):
            raise RuntimeError("private credential value")

    result = asyncio.run(activity_diagnostic(Broken(), 9, "private result"))
    assert result["diagnostic_error"] == "RuntimeError"
    assert "private" not in str(result)


def test_transport_diagnostics_keep_only_bounded_counts_without_queries_or_payloads():
    class Observed(Page):
        def __init__(self):
            self.callbacks = {}

        def on(self, event, callback):
            self.callbacks[event] = callback

    page = Observed()
    observe_transport(page)
    path = "https://private.example/user/account/dashboard/sessions/" + "a" * 32
    widget = path + "/api/kernel/set_ui_element_value?token=private-canary"
    page.callbacks["response"](SimpleNamespace(url=widget, status=403))
    page.callbacks["requestfailed"](SimpleNamespace(url=widget))
    page.callbacks["response"](SimpleNamespace(url=path + "/api/private", status=503))
    callbacks = {}
    page.callbacks["websocket"](
        SimpleNamespace(
            url=path + "/ws?token=private-canary",
            on=lambda event, callback: callbacks.update({event: callback}),
        )
    )
    callbacks["close"]()
    result = asyncio.run(activity_diagnostic(page, 9, "private result"))
    assert result["widget_http_status_counts"] == {"403": 1}
    assert (
        result["widget_request_failures"]
        == result["sockets_opened"]
        == result["sockets_closed"]
        == 1
    )
    assert "private" not in str(result) and "token" not in str(result)
