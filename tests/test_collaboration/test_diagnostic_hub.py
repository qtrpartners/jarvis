"""Conflict capture preserves behavior and excludes source, queries and secrets."""

import asyncio
from types import SimpleNamespace

import psycopg
import pytest
from tornado import web

from tests.test_collaboration.diagnostic_hub import conflict_code, observed_get, observed_post


def test_success_and_nonconflict_errors_are_unchanged(capsys):
    async def successful(handler, identifier):
        return "unchanged"

    assert asyncio.run(observed_post(successful)(None, "private-document")) == "unchanged"
    error = web.HTTPError(403)

    async def denied(handler, identifier):
        raise error

    with pytest.raises(web.HTTPError) as caught:
        asyncio.run(observed_post(denied)(None, "private-document"))
    assert caught.value is error and not capsys.readouterr().out


def test_database_conflict_records_only_stage_and_sqlstate(capsys):
    def restore_finish():
        raise psycopg.errors.RaiseException("private-source-and-query-and-token")

    async def conflict(handler, identifier):
        try:
            restore_finish()
        except psycopg.Error:
            raise web.HTTPError(409, "private-response") from None

    with pytest.raises(web.HTTPError) as caught:
        asyncio.run(observed_post(conflict)(None, "private-document"))
    assert caught.value.status_code == 409
    output = capsys.readouterr().out
    assert output == "WARNING native_collaboration_failure=restore_finish/database_error/P0001\n"
    assert "private" not in output


def test_guard_and_unknown_exception_never_publish_error_text():
    assert conflict_code(web.HTTPError(409)) == "handler_guard/handler_guard/none"
    try:
        raise RuntimeError("private-source")
    except RuntimeError:
        try:
            raise web.HTTPError(409, "private-response") from None
        except web.HTTPError as error:
            assert conflict_code(error) == "handler_guard/other_exception/none"


def test_readiness_diagnostics_preserve_results_and_emit_only_changed_booleans(capsys):
    result = {"mode": "edit", "url": "private-source-url"}
    outputs = []
    spawner = SimpleNamespace(
        ready=True,
        pending=None,
        server=object(),
        workspace_session="private-session",
        collaboration_account=True,
        _check_pending=False,
    )

    async def successful(handler, identifier):
        handler.finish(result)

    wrapped = observed_get(successful)
    for _ in range(2):
        handler = SimpleNamespace(
            users={"rtc_private-document": SimpleNamespace(spawner=spawner)},
            finish=outputs.append,
        )
        asyncio.run(wrapped(handler, "private-document"))
    assert outputs == [result, result]
    assert capsys.readouterr().out == (
        "WARNING native_collaboration_readiness="
        "(True, True, True, True, False, True, True, True, False)\n"
    )


def test_readiness_http_denial_preserves_error_without_publishing_its_text(capsys):
    error = web.HTTPError(403, "private-response")

    async def denied(handler, identifier):
        raise error

    handler = SimpleNamespace(finish=lambda *_: None)
    with pytest.raises(web.HTTPError) as caught:
        asyncio.run(observed_get(denied)(handler, "private-document"))
    assert caught.value is error
    assert capsys.readouterr().out == "WARNING native_collaboration_readiness=('http', 403)\n"
