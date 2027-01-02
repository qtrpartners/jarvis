"""Real lockfile-pinned CHP, independently guarded against an unrestricted backend."""

import asyncio
import json
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

import pytest

from tests.test_host.test_request_ingress import (
    endpoint_server,
    exchange,
    fault_suite,
    owned_tls,
    request,
    session_suite,
    slow_suite,
    stalled_tls,
    status,
)


def dependencies():
    node = shutil.which("node")
    local = Path("docker/workspace/proxy/node_modules/.bin/configurable-http-proxy")
    cli = shutil.which("configurable-http-proxy") or (
        str(local.resolve()) if local.exists() else None
    )
    if node and cli:
        return node, cli
    if os.getenv("JARVIS_TEST_WORKSPACE_NATIVE"):
        pytest.fail("native qualification requires the maintained Node/CHP proxy")
    pytest.skip("real maintained proxy requires Node and locked configurable-http-proxy")


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.mark.parametrize("fault", ["invalid", "slow", "tls", "client"])
def test_actual_maintained_proxy_bounds_before_an_unrestricted_backend(tmp_path, fault):
    if fault == "client":
        pytest.importorskip("dockerspawner")
        pytest.importorskip("oauthenticator")
    node, cli = dependencies()
    adapter = Path("jobs/common/workspaces/proxy.cjs").resolve()
    port, api = free_port(), free_port()
    assert port != api
    tls_options, client_tls = [], None
    if fault == "tls":
        _, client_tls, key, cert = owned_tls(tmp_path)
        tls_options = ["--ssl-key", str(key), "--ssl-cert", str(cert)]

    async def run():
        async with endpoint_server(bounded=False) as (backend, events, _):
            bootstrap = (
                "require(process.argv[1]).install({headerTimeout:150,bodyTimeout:150});"
                "const cli=require('node:fs').realpathSync(process.argv[2]);"
                "process.argv.splice(1,1);"
                "import(require('node:url').pathToFileURL(cli).href);"
            )
            log = tmp_path / "proxy.log"
            with log.open("wb") as output:
                process = subprocess.Popen(
                    [
                        node,
                        "-e",
                        bootstrap,
                        str(adapter),
                        cli,
                        "--ip",
                        "127.0.0.1",
                        "--port",
                        str(port),
                        "--api-ip",
                        "127.0.0.1",
                        "--api-port",
                        str(api),
                        "--default-target",
                        f"http://{backend[0]}:{backend[1]}",
                        "--log-level",
                        "error",
                    ]
                    + tls_options,
                    env=dict(os.environ)
                    | {"CONFIGPROXY_AUTH_TOKEN": "synthetic-owned-proxy-token"},
                    stdout=output,
                    stderr=subprocess.STDOUT,
                )
                try:
                    end = time.monotonic() + 5
                    while True:
                        assert process.poll() is None, log.read_text()
                        try:
                            _, writer = await asyncio.open_connection("127.0.0.1", port)
                            writer.close()
                            await writer.wait_closed()
                            break
                        except OSError:
                            assert time.monotonic() < end, "owned proxy did not start"
                            await asyncio.sleep(0.02)
                    address = "127.0.0.1", port
                    if fault == "invalid":
                        await fault_suite(address, events)
                        await session_suite(address, events)
                    elif fault == "slow":
                        await slow_suite(address, events)
                    elif fault == "client":
                        from jupyterhub.httpclient import JupyterHubHTTPClient

                        from jobs.common.workspaces.hub import JSONHTTPProxy

                        proxy = JSONHTTPProxy(
                            api_url=f"http://127.0.0.1:{api}",
                            auth_token="synthetic-owned-proxy-token",
                        )
                        try:
                            await proxy.add_route(
                                "/bounded-test/",
                                f"http://{backend[0]}:{backend[1]}",
                                {"user": "alice"},
                            )
                            routes = await proxy.get_all_routes()
                            assert routes["/bounded-test/"]["data"]["user"] == "alice"
                            await proxy.delete_route("/bounded-test/")
                            assert "/bounded-test/" not in await proxy.get_all_routes()
                            # The same endpoint still rejects an undeclared type
                            # before its maintained JSON parser.
                            raw = request().replace(
                                b"/hub/api/workspaces", b"/api/routes/type-test"
                            )
                            raw = raw.replace(b"Content-Type: application/json\r\n", b"")
                            assert status(await exchange(("127.0.0.1", api), raw)) == 415
                        finally:
                            await JupyterHubHTTPClient.loop_instance().close()
                    else:
                        await stalled_tls(address)
                        raw = request(b"").replace(b"Content-Length: 0", b"Content-Length: 8193")
                        assert status(await exchange(address, raw, tls=client_tls)) == 413
                        assert events["decoded"] == 0
                        assert status(await exchange(address, request(), tls=client_tls)) == 200
                finally:
                    process.terminate()
                    try:
                        await asyncio.to_thread(process.wait, timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        await asyncio.to_thread(process.wait, timeout=5)

    asyncio.run(run())


def test_owned_proxy_adapter_is_packaged_and_body_policy_matches_backend():
    node, _ = dependencies()
    from jobs.common.workspaces.ingress import body_limit

    paths = [
        "/hub/api/workspaces",
        "/hub/api/collaboration/study",
        "/hub/api/collaboration/study/authorize",
        "/hub/api/dashboards/demo/releases",
        "/hub/api/dashboards/demo/authorize",
        "/hub/dashboards/demo",
        "/api/routes",
        "/hub/api/projects/example/records/record",
        "/hub/projects/example/records/record/edit",
        "/user/viewer/dashboard/sessions/" + "a" * 32 + "/api/kernel/set_ui_element_value",
    ]
    command = (
        "const p=require(process.argv[1]);"
        "console.log(JSON.stringify(JSON.parse(process.argv[2]).map(v=>p.policy('POST',v).bytes)));"
    )
    adapter = Path("jobs/common/workspaces/proxy.cjs").resolve()
    result = subprocess.run(
        [node, "-e", command, str(adapter), json.dumps(paths)],
        capture_output=True,
        check=True,
        timeout=5,
    )
    assert json.loads(result.stdout) == [body_limit(path, "hub") for path in paths]
