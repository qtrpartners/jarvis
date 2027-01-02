"""Bounded parameters and deny-by-default run-mode request boundaries."""

import asyncio
from types import SimpleNamespace

import pytest
from tornado import web

from jobs.common.dashboard.parameters import schema, validate
from jobs.common.dashboard.server import route_allowed, trusted_origin


@pytest.mark.parametrize("status", [403, 503, 599])
def test_permission_failures_keep_the_original_bounds_and_redact_native_causes(
    monkeypatch, status
):
    import io
    import logging

    from tornado.httpclient import HTTPClientError

    from jobs.common.dashboard import server

    monkeypatch.setenv("JUPYTERHUB_API_URL", "http://127.0.0.1/hub/api")
    monkeypatch.setattr(
        server, "settings", lambda: ({"binding": {"app": "demo"}}, {"session_id": "a" * 32}, None)
    )

    async def fetch(request):
        assert request.request_timeout == 2 and request.connect_timeout == 1
        assert request.follow_redirects is False
        raise HTTPClientError(status, "SENTINEL_PRIVATE_TOKEN_AND_URL")

    monkeypatch.setattr(server, "AsyncHTTPClient", lambda: SimpleNamespace(fetch=fetch))
    with pytest.raises(server.PermissionUnavailable) as failure:
        asyncio.run(server.authorize("SENTINEL_PRIVATE_TOKEN_AND_URL"))
    assert failure.value.status_code == 403 and failure.value.authority_status == status
    stream = io.StringIO()
    logger = logging.Logger("controlled-boundary")
    handler = logging.StreamHandler(stream)
    handler.addFilter(server.BoundaryLogFilter())
    logger.addHandler(handler)
    server.rejected(SimpleNamespace(log=logger), "prepare", failure.value)
    text = stream.getvalue()
    assert "prepare_authority" in text and f"status={status}" in text
    assert "SENTINEL" not in text


def test_native_request_check_is_shared_only_within_one_http_handler(monkeypatch):
    from jobs.common.dashboard import server

    async def run():
        calls = []
        denied = False

        async def permit(handler):
            calls.append(handler)
            if denied:
                raise web.HTTPError(403)

        monkeypatch.setattr(server, "permit", permit)
        first, second = SimpleNamespace(), SimpleNamespace()
        await server.authorize_request(first)
        await server.authorize_request(first)
        await server.authorize_request(second)
        assert calls == [first, second]
        denied = True
        third = SimpleNamespace()
        with pytest.raises(web.HTTPError):
            await server.authorize_request(third)
        assert not getattr(third, "_dashboard_request_authorized", False)

    asyncio.run(run())


@pytest.mark.parametrize(
    "definition",
    [
        {"type": "object", "additionalProperties": True},
        {"type": "object", "additionalProperties": False, "$ref": "https://example.invalid/schema"},
        {"type": "object", "additionalProperties": False, "properties": {"x": {"type": "array"}}},
        {"type": "object", "additionalProperties": False, "properties": {"x": {"type": "number"}}},
        {"type": "object", "additionalProperties": False, "properties": {"x": {"type": "string"}}},
    ],
)
def test_parameters_reject_open_external_and_unbounded_schemas(definition):
    with pytest.raises(ValueError):
        schema(definition)


def test_parameters_bound_actual_payload_and_values():
    definition = {
        "type": "object",
        "additionalProperties": False,
        "properties": {"scale": {"type": "number", "minimum": 0, "maximum": 100}},
        "required": ["scale"],
    }
    assert validate({"scale": 7}, definition) == {"scale": 7}
    from jsonschema import ValidationError

    for value in ({"scale": -1}, {"scale": 101}, {"scale": 1, "actor": "someone_else"}):
        with pytest.raises(ValidationError):
            validate(value, definition)
    with pytest.raises(ValueError):
        validate({"scale": float("nan")}, definition)
    with pytest.raises(ValueError):
        validate({"scale": 1}, definition, byte_limit=1)


@pytest.mark.parametrize(
    "method,path,socket",
    [
        ("POST", "/api/kernels", False),
        ("GET", "/api/contents/source.py", False),
        ("GET", "/proxy/127.0.0.1:8080/", False),
        ("POST", "/dashboard/api/kernel/execute", False),
        ("POST", "/dashboard/api/kernel/function_call", False),
        ("GET", "/dashboard/@file/secret", False),
        ("GET", "/dashboard/public/secret", False),
        ("GET", "/dashboard/api/environment", False),
        ("GET", "/dashboard/assets/../../source.py", False),
        ("GET", "/dashboard/", True),
    ],
)
def test_run_mode_denies_control_source_export_and_arbitrary_targets(method, path, socket):
    assert not route_allowed(method, path, websocket=socket)


def test_run_mode_allows_view_assets_widgets_and_exact_websocket():
    assert route_allowed("GET", "/dashboard/")
    assert route_allowed("GET", "/dashboard/health")
    assert route_allowed("HEAD", "/dashboard/healthz")
    assert not route_allowed("POST", "/dashboard/health")
    assert not route_allowed("GET", "/dashboard/api/status")
    assert route_allowed("GET", "/dashboard/assets/index.js")
    assert route_allowed("POST", "/dashboard/api/kernel/set_ui_element_value")
    assert route_allowed("GET", "/dashboard/ws", websocket=True)


def test_origin_checks_ignore_spoofed_forwarded_identity(monkeypatch):
    monkeypatch.setenv("JUPYTERHUB_PUBLIC_URL", "https://viewer.apps.example/user/bot/")
    request = SimpleNamespace(
        host="viewer.apps.example", headers={"Origin": "https://viewer.apps.example"}
    )
    handler = SimpleNamespace(request=request)
    trusted_origin(handler, required=True)
    for origin in (
        "https://foreign.example",
        "null",
        "",
        "https://viewer.apps.example@foreign.example",
    ):
        request.headers.update(Origin=origin)
        with pytest.raises(web.HTTPError):
            trusted_origin(handler, required=True)
    request.headers.update(
        Origin="https://viewer.apps.example", **{"X-Forwarded-Host": "viewer.apps.example"}
    )
    request.host = "foreign.example"
    with pytest.raises(web.HTTPError):
        trusted_origin(handler, required=True)


def test_frontend_file_key_is_locked_to_exact_sealed_entrypoint():
    from jobs.common.dashboard.server import fixed_arguments

    entrypoint = "notebooks/marimo/study.py"
    fixed_arguments({}, entrypoint)
    fixed_arguments({"file": [b"/run/dashboard-source/notebooks/marimo/study.py"]}, entrypoint)
    for arguments in (
        {"file": [b"/home/another_viewer/secret.py"]},
        {"file": [b"/run/dashboard-source/notebooks/marimo/../../secret.py"]},
        {"file": [b"/run/dashboard-source/notebooks/marimo/study.py", b"another.py"]},
        {"filename": [b"study.py"]},
        {"token": [b"copied"]},
    ):
        with pytest.raises(web.HTTPError):
            fixed_arguments(arguments, entrypoint)


def test_boundary_logs_drop_tokens_rows_and_exception_text():
    import logging

    from jobs.common.dashboard.server import BoundaryLogFilter

    error = RuntimeError("SENTINEL_PRIVATE_ROWS_AND_TOKEN")
    record = logging.LogRecord(
        "server",
        logging.WARNING,
        __file__,
        1,
        "SENTINEL_PRIVATE_REQUEST_URL",
        (),
        (RuntimeError, error, None),
    )
    record.dashboard_stage = "identity"
    record.dashboard_status = 403
    assert BoundaryLogFilter().filter(record)
    text = logging.Formatter().format(record)
    assert "SENTINEL" not in text
    assert "RuntimeError" in text and "identity" in text and "403" in text
    assert record.exc_info is None
