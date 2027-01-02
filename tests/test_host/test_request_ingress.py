"""Actual HTTP/1 sockets: reject before decoding and recover after bounded faults."""

import asyncio
import gzip
import json
import logging
import shutil
import ssl
import subprocess
import time
from contextlib import asynccontextmanager, suppress
from types import SimpleNamespace

import pytest
from tornado import netutil, web
from tornado.httpserver import HTTPServer
from tornado.httputil import HTTPHeaders

from jobs.common.workspaces import ingress
from jobs.common.workspaces.ingress import BoundedHTTPServer, json_body


@pytest.mark.parametrize(
    "body,headers,status",
    [
        (b"x" * 1025, {"Content-Type": "application/json"}, 413),
        (b'{"v":"' + "é".encode() * 510 + b'"}', {"Content-Type": "application/json"}, 413),
        (b"{}", {"Content-Type": "application/x-www-form-urlencoded"}, 415),
        (b"{}", {"Content-Type": "application/json", "Content-Encoding": "gzip"}, 415),
        (b"{}", {}, 415),
    ],
    ids=["oversized_ascii", "oversized_utf8", "wrong_media", "compressed", "missing_media"],
)
def test_byte_and_media_limits_precede_json_decoder(body, headers, status, monkeypatch):
    calls = []
    handler = SimpleNamespace(
        request=SimpleNamespace(body=body, headers=HTTPHeaders(headers)),
        get_json_body=lambda: calls.append("decoded"),
    )
    monkeypatch.setattr(ingress, "decode_json", lambda _: calls.append("decoded"))
    with pytest.raises(web.HTTPError) as error:
        json_body(handler, 1024)
    assert error.value.status_code == status and calls == []


@pytest.mark.parametrize(
    "body",
    [b"{", b"[]", b"null", b'"x"', b"\xff", b"[[[" * 1000],
    ids=["syntax", "array", "null", "scalar", "invalid_utf8", "deep"],
)
def test_malformed_nonobject_unicode_and_deep_json_are_bounded_client_errors(body):
    handler = SimpleNamespace(
        request=SimpleNamespace(
            body=body, headers=HTTPHeaders({"Content-Type": "application/json"})
        ),
        get_json_body=lambda: json.loads(body),
    )
    with pytest.raises(web.HTTPError) as error:
        json_body(handler, 8192)
    assert error.value.status_code == 400


def test_malformed_json_does_not_call_the_upstream_body_logging_decoder(caplog):
    marker = "private-fixture-body-marker"
    raw = ('{"password":"' + marker + '",broken}').encode()

    def upstream():
        logging.getLogger("upstream-decoder").warning("Bad JSON: %s", raw)
        raise ValueError("invalid JSON")

    handler = SimpleNamespace(
        request=SimpleNamespace(
            body=raw, headers=HTTPHeaders({"Content-Type": "application/json"})
        ),
        get_json_body=upstream,
    )
    with pytest.raises(web.HTTPError) as error:
        json_body(handler, 8192)
    assert error.value.status_code == 400
    assert marker not in caplog.text and marker not in str(error.value)


@asynccontextmanager
async def endpoint_server(*, bounded=True, timeout=0.15, role="hub", tls=None):
    events = {"decoded": 0, "mutated": 0, "allowed": True, "entered": 0}

    class Endpoint(web.RequestHandler):
        def get_json_body(self):
            events["decoded"] += 1
            return json.loads(self.request.body)

        def prepare(self):
            if self.request.headers.get("Authorization") != "Bearer synthetic-owned-fixture":
                raise web.HTTPError(403)

        async def post(self):
            events["entered"] += 1
            if bounded:
                native = ingress.session_request(self.request.method, self.request.uri)
                body = json_body(self, 512 if native else 8192, native_session=native)
                events["decoded"] += 1
            else:
                body = self.get_json_body()
            # Re-read the current synthetic grant after a real scheduling point.
            await asyncio.sleep(0)
            if not events["allowed"]:
                raise web.HTTPError(403)
            events["mutated"] += 1
            self.finish({"accepted": body})

        put = post

    app = web.Application([(r"/.*", Endpoint)])
    server = (
        BoundedHTTPServer(
            app,
            role=role,
            body_timeout=timeout,
            idle_connection_timeout=timeout,
            decompress_request=True,
            ssl_options=tls,
        )
        if bounded
        else HTTPServer(app, max_body_size=64 * 1024**2)
    )
    sockets = netutil.bind_sockets(0, address="127.0.0.1")
    port = sockets[0].getsockname()[1]
    server.add_sockets(sockets)
    try:
        yield ("127.0.0.1", port), events, server
    finally:
        server.stop()
        await server.close_all_connections()


async def exchange(address, raw, *, timeout=1, tls=None):
    options = {"ssl": tls, "server_hostname": "localhost"} if tls is not None else {}
    reader, writer = await asyncio.open_connection(*address, **options)
    try:
        writer.write(raw)
        await writer.drain()
        try:
            return await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout)
        except asyncio.IncompleteReadError as error:
            return error.partial
    finally:
        writer.close()
        with suppress(ConnectionResetError, BrokenPipeError):
            await writer.wait_closed()


def request(body=b"{}", *, extra=b"", path=b"/hub/api/workspaces", chunked=False):
    framing = (
        b"Transfer-Encoding: chunked\r\n"
        if chunked
        else (b"Content-Length: " + str(len(body)).encode() + b"\r\n")
    )
    return (
        b"POST " + path + b" HTTP/1.1\r\nHost: localhost\r\n"
        b"Authorization: Bearer synthetic-owned-fixture\r\nContent-Type: application/json\r\n"
        b"Connection: close\r\n" + framing + extra + b"\r\n" + body
    )


def status(reply):
    return int(reply.split(b" ", 2)[1]) if reply else 0


def owned_tls(tmp_path):
    openssl = shutil.which("openssl")
    if not openssl:
        pytest.skip("owned TLS qualification requires OpenSSL")
    key, cert, configuration = (tmp_path / name for name in ("key.pem", "cert.pem", "openssl.cnf"))
    configuration.write_text(
        "[req]\ndistinguished_name=dn\nx509_extensions=extensions\nprompt=no\n"
        "[dn]\nCN=localhost\n[extensions]\nsubjectAltName=DNS:localhost,IP:127.0.0.1\n"
    )
    subprocess.run(
        [
            openssl,
            "req",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-x509",
            "-days",
            "1",
            "-config",
            str(configuration),
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        check=True,
        capture_output=True,
        timeout=10,
    )
    key.chmod(0o600)
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(cert, key)
    client = ssl.create_default_context(cafile=str(cert))
    return server, client, key, cert


async def stalled_tls(address):
    start = time.monotonic()
    reader, writer = await asyncio.open_connection(*address)
    try:
        assert await asyncio.wait_for(reader.read(1), 1) == b""
        assert time.monotonic() - start < 1
    finally:
        writer.close()
        await writer.wait_closed()


def test_verified_tls_transport_bounds_handshake_and_body_then_recovers(tmp_path):
    server_tls, client_tls, _, _ = owned_tls(tmp_path)

    async def run():
        async with endpoint_server(tls=server_tls) as (address, events, _):
            await stalled_tls(address)
            raw = request(b"").replace(b"Content-Length: 0", b"Content-Length: 8193")
            assert status(await exchange(address, raw, tls=client_tls)) == 400
            assert events["decoded"] == 0
            assert status(await exchange(address, request(), tls=client_tls)) == 200

    asyncio.run(run())


async def fault_suite(address, events):
    # Exact byte boundary and real chunked framing both reach the decoder.
    body = b'{"p":"' + b"x" * 8184 + b'"}'
    assert len(body) == 8192
    assert status(await exchange(address, request(body))) == 200
    assert status(await exchange(address, request(b"2\r\n{}\r\n0\r\n\r\n", chunked=True))) == 200
    before = events.copy()
    cases = [
        request(b"", extra=b"Expect: 100-continue\r\n").replace(
            b"Content-Length: 0", b"Content-Length: 8193"
        ),
        request(b"{}", extra=b"Content-Encoding: gzip\r\n"),
        request(gzip.compress(b"x" * 4_000_000), extra=b"Content-Encoding: gzip\r\n"),
        request(b"{}", extra=b"Content-Type: text/plain\r\n"),
        request(b"{}").replace(b"application/json", b"application/x-www-form-urlencoded"),
        request(b"{}", extra=b"X-Large: " + b"x" * 17_000 + b"\r\n"),
        request(b"{}", path=b"/" + b"x" * 8193),
        request(b"2001\r\n" + b"x" * 8193 + b"\r\n0\r\n\r\n", chunked=True),
        request(b"{}", extra=b"Content-Length: 2\r\n"),
        request(b"", path=b"/hub/%61pi/workspaces").replace(
            b"Content-Length: 0", b"Content-Length: 8193"
        ),
        request(b"", path=b"http://localhost/hub/api/workspaces").replace(
            b"Content-Length: 0", b"Content-Length: 8193"
        ),
        request(b"{}", extra=b"".join(f"X-Note-{i}: v\r\n".encode() for i in range(100))),
        request(
            b"2718\r\n" + (b'{"p":"' + "é".encode() * 5000 + b'"}') + b"\r\n0\r\n\r\n",
            chunked=True,
        ),
        request(b"{}", extra=b"Authorization: Bearer another-fixture\r\n"),
        request(b"0\r\n\r\n", chunked=True).replace(
            b"Transfer-Encoding: chunked", b"Transfer-Encoding: gzip, chunked"
        ),
    ]
    for index, raw in enumerate(cases):
        # Tornado closes immediately when its header buffer reaches the bound;
        # complete parseable request headers receive an explicit 4xx instead.
        allowed = {400, 413, 415, 431} | ({0} if index == 5 else set())
        assert status(await exchange(address, raw)) in allowed, index
    assert events == before, "rejected ingress reached decoding or mutation"
    events["allowed"] = False
    assert status(await exchange(address, request())) == 403
    assert events["mutated"] == before["mutated"]
    events["allowed"] = True
    assert status(await exchange(address, request())) == 200
    from tests.test_workspaces.ingress_qualification import denied_headers

    before = events.copy()
    for size, mime, extra in (
        (8193, "application/json", {}),
        (2, "application/x-www-form-urlencoded", {}),
        (2, "application/json", {"Content-Encoding": "gzip"}),
    ):
        code = await asyncio.to_thread(
            denied_headers,
            f"http://{address[0]}:{address[1]}",
            {"Authorization": "Bearer synthetic-owned-fixture"},
            size,
            mime,
            extra,
        )
        assert code in {400, 413, 415}
    assert events == before, "header rejection delivered a body to the backend"
    pinned = b"/user/viewer/dashboard/sessions/" + b"a" * 32 + b"/api/kernel/set_ui_element_value"
    assert status(await exchange(address, request(path=pinned))) == 200
    before = events.copy()
    for raw in (
        request(path=pinned).replace(b"application/json", b"text/plain"),
        request(b"", path=pinned).replace(b"Content-Length: 0", b"Content-Length: 32769"),
        request(b"", path=b"/hub/api/projects/example/records/record").replace(
            b"Content-Length: 0", b"Content-Length: 128001"
        ),
        request(path=b"/hub/api/projects/example/records/record").replace(
            b"application/json", b"application/x-www-form-urlencoded"
        ),
    ):
        assert status(await exchange(address, raw)) in {400, 413, 415}
    assert events == before, "pinned/project ingress rejection reached decoding"


def test_real_direct_backend_faults_and_permission_recovery():
    async def run():
        async with endpoint_server() as (address, events, _):
            await fault_suite(address, events)
            await session_suite(address, events)

    asyncio.run(run())


async def session_suite(address, events):
    """Frozen Fetch RTC type is supported only on its bounded native PUT."""
    body = b'{"format":"json","type":"notebook"}'
    raw = request(body, path=b"/user/document/api/collaboration/session/source.ipynb")
    raw = raw.replace(b"POST ", b"PUT ", 1).replace(
        b"application/json", b"text/plain;charset=UTF-8"
    )
    assert status(await exchange(address, raw)) == 200
    before = events.copy()
    for mime in (b"text/plain", b"text/plain;charset=utf-16", b"application/octet-stream"):
        denied = raw.replace(b"text/plain;charset=UTF-8", mime)
        assert status(await exchange(address, denied)) in {400, 415}
    assert status(await exchange(address, raw.replace(b"PUT ", b"POST ", 1))) in {400, 415}
    oversized = raw.replace(b"Content-Length: " + str(len(body)).encode(), b"Content-Length: 513")
    assert status(await exchange(address, oversized)) in {400, 413}
    # The browser type does not grant access to any management JSON endpoint.
    management = request().replace(b"application/json", b"text/plain;charset=UTF-8")
    assert status(await exchange(address, management)) in {400, 415}
    assert events == before
    events["allowed"] = False
    assert status(await exchange(address, raw)) == 403
    assert events["mutated"] == before["mutated"]
    events["allowed"] = True
    assert status(await exchange(address, raw)) == 200


async def slow_suite(address, events):
    initial = events["decoded"]
    for partial in (
        b"POST /hub/api/workspaces HTTP/1.1\r\nHost: localhost\r\nX-Slow: ",
        request(b"{}").replace(b"Content-Length: 2", b"Content-Length: 8192")[:-1],
    ):
        started = time.monotonic()
        reply = await exchange(address, partial)
        assert status(reply) != 200
        assert time.monotonic() - started < 1
    assert events["decoded"] == initial
    assert status(await exchange(address, request())) == 200

    reader, writer = await asyncio.open_connection(*address)
    started = time.monotonic()
    writer.write(request(b"{}").replace(b"Content-Length: 2", b"Content-Length: 8192")[:-2])
    await writer.drain()

    async def drip():
        try:
            for _ in range(20):
                writer.write(b" ")
                await writer.drain()
                await asyncio.sleep(0.03)
        except (ConnectionResetError, BrokenPipeError):
            pass

    sender = asyncio.create_task(drip())
    try:
        with suppress(asyncio.IncompleteReadError, ConnectionResetError):
            reply = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 1)
            assert status(reply) != 200
        assert time.monotonic() - started < 1
    finally:
        sender.cancel()
        with suppress(asyncio.CancelledError):
            await sender
        writer.close()
        with suppress(ConnectionResetError, BrokenPipeError):
            await writer.wait_closed()


def test_slow_headers_and_body_have_absolute_receipt_bounds_and_loop_progress(record_property):
    async def run():
        async with endpoint_server() as (address, events, _):
            ticks = []

            async def heartbeat():
                for _ in range(30):
                    start = time.monotonic()
                    await asyncio.sleep(0.005)
                    ticks.append(time.monotonic() - start)

            await asyncio.gather(slow_suite(address, events), heartbeat())
            record_property("slow_sender_max_loop_seconds", max(ticks))
            assert max(ticks) < 0.25

    asyncio.run(run())


@pytest.mark.parametrize(
    "role,limit",
    [
        ("hub", 4_100_000),
        ("collaboration", 4_100_000),
        ("dashboard", 32_768),
        ("workspace", 64 * 1024**2),
    ],
)
def test_role_transport_rejects_declared_body_over_its_ceiling_before_receiving_it(role, limit):
    async def run():
        async with endpoint_server(role=role) as (address, events, _):
            raw = request(b"", path=b"/api/test").replace(
                b"Content-Length: 0", b"Content-Length: " + str(limit + 1).encode()
            )
            assert status(await exchange(address, raw)) == 400
            for path in (
                b"/hub/api/collaboration/study",
                b"/hub/api/projects/example/records/record",
            ):
                raw = request(b"", path=path, extra=b"Expect: 100-continue\r\n").replace(
                    b"Content-Length: 0", b"Content-Length: " + str(limit + 1).encode()
                )
                assert status(await exchange(address, raw)) == 400
            assert events["decoded"] == events["mutated"] == 0

    asyncio.run(run())


def test_aggregate_body_reservations_bound_chunked_and_known_length_and_recover():
    async def run():
        async with endpoint_server(timeout=1) as (address, events, server):
            writers = []
            try:
                for _ in range(4):
                    _, writer = await asyncio.open_connection(*address)
                    writers.append(writer)
                    writer.write(
                        request(b"", path=b"/hub/api/collaboration/study").replace(
                            b"Content-Length: 0", b"Content-Length: 4100000"
                        )
                    )
                    await writer.drain()
                async with asyncio.timeout(0.25):
                    while server.buffered != 16_400_000:
                        await asyncio.sleep(0.005)
                assert server.buffered == 16_400_000
                assert status(await exchange(address, request())) == 200
                rejected = request(b"", path=b"/hub/api/collaboration/study").replace(
                    b"Content-Length: 0", b"Content-Length: 4100000"
                )
                assert status(await exchange(address, rejected)) == 400
                assert events["decoded"] == 1
            finally:
                for writer in writers:
                    writer.close()
                    await writer.wait_closed()
            for _ in range(50):
                if server.buffered == 0:
                    break
                await asyncio.sleep(0.01)
            assert server.buffered == 0
            assert status(await exchange(address, request())) == 200

    asyncio.run(run())
