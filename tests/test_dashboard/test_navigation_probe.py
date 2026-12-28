"""Instrumentation preserves handlers and excludes request data from evidence."""

import asyncio
from types import SimpleNamespace

import pytest

from tests.test_dashboard.navigation_hub import observed
from tests.test_dashboard.navigation_probe import (
    network_failure_code,
    route_kind,
    serialized_hub_post_counts,
    serialized_hub_redirect_counts,
)


def test_route_observations_exclude_query_credentials_and_actor_names():
    assert route_kind("https://private:secret@fixture/hub/login?next=/user/x/dashboard/") == "login"
    assert route_kind("https://fixture/user/private-account/dashboard/?token=secret") == "dashboard"
    assert route_kind("https://fixture/hub/dashboards/private-app") == "dashboard_form"
    assert route_kind("about:neterror?url=private") == "browser_page"
    assert serialized_hub_post_counts(
        "private raw log\ndash_nav:post_enter status=200\n"
        "dash_nav:post_exit status=302\npassword=private\n"
    ) == {"post:enter:200": 1, "post:exit:302": 1}


@pytest.mark.parametrize("asynchronous", [False, True])
def test_observer_calls_original_once_and_preserves_sync_or_async_return(capsys, asynchronous):
    calls = []
    handler = SimpleNamespace(
        request=SimpleNamespace(method="POST", path="/hub/dashboards/private"),
        get_status=lambda: 302,
    )

    def sync(handler, argument):
        calls.append(argument)
        return None  # An authentication decorator may finish synchronously.

    async def async_method(handler, argument):
        return sync(handler, argument)

    result = asyncio.run(
        observed(async_method if asynchronous else sync, "post")(handler, "secret")
    )
    assert result is None and calls == ["secret"]
    output = capsys.readouterr().out
    assert "secret" not in output and "private" not in output
    assert serialized_hub_post_counts(output) == {"post:enter:302": 1, "post:exit:302": 1}


def test_handler_failure_is_not_suppressed(capsys):
    handler = SimpleNamespace(
        request=SimpleNamespace(method="POST", path="/hub/dashboards/private"),
        get_status=lambda: 403,
    )

    async def denied(handler):
        raise PermissionError("private credential")

    with pytest.raises(PermissionError):
        asyncio.run(observed(denied, "post")(handler))
    assert "private" not in capsys.readouterr().out


def test_browser_error_metadata_never_retains_exception_text():
    assert network_failure_code("NS_ERROR_FAILURE") == "NS_ERROR_FAILURE"
    assert network_failure_code("net::ERR_ABORTED") == "net::ERR_ABORTED"
    assert network_failure_code("NS_ERROR_FAILURE https://private/?token=secret") == "other"
    assert network_failure_code("private credential") == "other"


def test_redirect_observation_excludes_origin_actor_and_query(capsys):
    handler = SimpleNamespace(
        request=SimpleNamespace(
            method="POST", path="/hub/dashboards/private", protocol="http", host="hub.private:12345"
        ),
        _headers={
            "Location": "http://private-actor.private:12345/user/private/dashboard/?token=secret"
        },
        get_status=lambda: 302,
    )
    asyncio.run(observed(lambda handler: None, "post")(handler))
    output = capsys.readouterr().out
    assert "private" not in output and "secret" not in output
    assert serialized_hub_redirect_counts(output) == {"dashboard:http:1": 1}
