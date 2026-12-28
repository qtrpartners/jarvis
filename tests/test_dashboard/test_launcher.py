"""Pinned backend origin enforcement across a trusted loopback reverse proxy."""

import asyncio

import pytest

from jobs.common.dashboard.launcher import public_origin


@pytest.mark.parametrize(
    "allow,origin,accepted",
    [
        (False, "https://viewer.apps.example", False),
        (True, "https://viewer.apps.example", True),
        (True, "https://foreign.apps.example", False),
    ],
)
def test_actual_marimo_origin_middleware_requires_exact_public_origin(allow, origin, accepted):
    from marimo._server.api.middleware import WebSocketOriginMiddleware

    trusted = public_origin("https://viewer.apps.example/user/app/")

    async def run():
        messages = []

        async def app(scope, receive, send):
            await send({"type": "websocket.accept"})

        async def send(message):
            messages.append(message)

        async def receive():
            return {"type": "websocket.connect"}

        middleware = WebSocketOriginMiddleware(
            app,
            host="127.0.0.1",
            allow_origins=(trusted,) if allow else (),
        )
        await middleware(
            {
                "type": "websocket",
                "scheme": "ws",
                "path": "/dashboard/ws",
                "server": ("127.0.0.1", 2718),
                "headers": [(b"host", b"127.0.0.1:2718"), (b"origin", origin.encode())],
            },
            receive,
            send,
        )
        assert messages[0]["type"] == ("websocket.accept" if accepted else "websocket.close")
        if not accepted:
            assert messages[0]["code"] == 1008

    asyncio.run(run())


@pytest.mark.parametrize(
    "value", ["https://*.example/", "https://user:secret@example/", "https://example/?token=x"]
)
def test_origin_cannot_include_wildcards_credentials_or_query_grants(value):
    with pytest.raises(ValueError):
        public_origin(value)
