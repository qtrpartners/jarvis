"""Failure diagnostics must not retain fixture widget values or bearer URLs."""

import asyncio

from tests.test_dashboard.load_browser import activity_diagnostic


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
    }
    assert "private" not in str(result) and "8" not in str(result) and "9" not in str(result)


def test_activity_diagnostic_does_not_record_exception_text():
    class Broken(Page):
        async def evaluate(self, expression):
            raise RuntimeError("private credential value")

    result = asyncio.run(activity_diagnostic(Broken(), 9, "private result"))
    assert result["diagnostic_error"] == "RuntimeError"
    assert "private" not in str(result)
