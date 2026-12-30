"""Keep fixture browsers outside the Docker host's changing network topology."""

from __future__ import annotations

import argparse
import asyncio
import ipaddress
import json
import os
import platform
import shlex
import shutil
import signal
import subprocess
import sys
import uuid
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from urllib.parse import urlsplit


def ip(*arguments, check=True):
    binary = shutil.which("ip")
    if binary is None:
        raise RuntimeError("Native browser fixture requires iproute2")
    return subprocess.run(
        [binary, *arguments], capture_output=True, text=True, check=check, timeout=10
    )


async def relay(reader, writer, target, tasks):
    task = asyncio.current_task()
    tasks.add(task)
    upstream = None
    try:
        incoming, upstream = await asyncio.open_connection(*target)

        async def pump(source, destination):
            while data := await source.read(65536):
                destination.write(data)
                await destination.drain()
            with suppress(OSError):
                destination.write_eof()

        await asyncio.gather(pump(reader, upstream), pump(incoming, writer))
    finally:
        for stream in (writer, upstream):
            if stream is not None:
                stream.close()
        tasks.discard(task)


def owned_processes_stop(name, inode):
    for raw in ip("netns", "pids", name).stdout.split():
        pid = int(raw)
        with suppress(ProcessLookupError, FileNotFoundError):
            descriptor = os.pidfd_open(pid)
            try:
                if Path(f"/proc/{pid}/ns/net").stat().st_ino == inode:
                    signal.pidfd_send_signal(descriptor, signal.SIGKILL)
            finally:
                os.close(descriptor)


def browser_executable(browser_type, options):
    if value := options.get("executable_path"):
        return value
    if options.get("channel") == "chrome":
        value = shutil.which("google-chrome") or shutil.which("google-chrome-stable")
        if not value:
            raise RuntimeError("Actual Chrome binary is unavailable")
        return value
    return browser_type.executable_path


@asynccontextmanager
async def stable_browser(browser_type, options, public_url, directory, evidence):
    if platform.system() != "Linux" or os.geteuid() != 0:
        raise RuntimeError("Browser network isolation requires the owned root Linux fixture")
    if os.environ.get("JARVIS_TEST_DASHBOARD_NATIVE") != "1":
        raise RuntimeError("Native dashboard fixture authorization is missing")
    parsed = urlsplit(public_url)
    if parsed.scheme not in {"http", "https"} or parsed.username or parsed.password:
        raise ValueError("A credential-free fixture origin is required")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    selected = browser_executable(browser_type, options)
    if not Path(selected).is_file():
        raise RuntimeError("The selected real browser binary is unavailable")
    used = []
    for route in json.loads(ip("-j", "route", "show").stdout):
        if route.get("dst") and route["dst"] != "default":
            with suppress(ValueError):
                used.append(ipaddress.ip_network(route["dst"], strict=False))
    for _ in range(16):
        suffix = uuid.uuid4().hex[:10]
        octet = int(suffix[:2], 16)
        last = (int(suffix[2:4], 16) % 63) * 4
        subnet = ipaddress.ip_network(f"198.18.{octet}.{last}/30")
        if not any(subnet.overlaps(old) for old in used if old.version == 4):
            break
    else:
        raise RuntimeError("No unused fixture network prefix is available")
    name, host, peer = "jarvis-browser-" + suffix, "jbc" + suffix, "jbp" + suffix
    host_address, peer_address = str(subnet[1]), str(subnet[2])
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    wrapper = directory / "browser"
    created = linked = False
    inode = None
    server = process = None
    tasks = set()
    evidence.update(
        kind="owned Linux network namespace",
        global_browser_preferences_changed=False,
        owned_namespace_removed=False,
        owned_link_removed=False,
    )
    try:
        ip("netns", "add", name)
        created = True
        inode = Path("/run/netns", name).stat().st_ino
        ip("link", "add", host, "type", "veth", "peer", "name", peer)
        linked = True
        ip("link", "set", peer, "netns", name)
        ip("addr", "add", host_address + "/30", "dev", host)
        ip("link", "set", host, "up")
        ip("-n", name, "addr", "add", peer_address + "/30", "dev", peer)
        ip("-n", name, "link", "set", peer, "up")
        ip("-n", name, "link", "set", "lo", "up")
        ip("-n", name, "route", "add", "default", "via", host_address, "dev", peer)
        server = await asyncio.start_server(
            lambda r, w: relay(r, w, ("127.0.0.1", port), tasks), host_address, 0
        )
        forwarding_port = server.sockets[0].getsockname()[1]
        process = await asyncio.create_subprocess_exec(
            shutil.which("ip"),
            "netns",
            "exec",
            name,
            sys.executable,
            "-m",
            __name__,
            "--listen",
            str(port),
            "--target",
            host_address,
            "--port",
            str(forwarding_port),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        ready = await asyncio.wait_for(process.stdout.readline(), timeout=10)
        if ready != b"READY\n":
            raise RuntimeError("Owned browser relay did not become ready")
        command = [shutil.which("ip"), "netns", "exec", name, selected]
        wrapper.write_text("#!/bin/sh\nexec " + shlex.join(command) + ' "$@"\n')
        wrapper.chmod(0o700)
        yield options | {"executable_path": str(wrapper)}
    finally:
        if process is not None and process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), timeout=5)
            except TimeoutError:
                process.kill()
                await process.wait()
        if server is not None:
            server.close()
            await server.wait_closed()
        for task in list(tasks):
            task.cancel()
        if tasks:
            await asyncio.gather(*list(tasks), return_exceptions=True)
        if created:
            if Path("/run/netns", name).stat().st_ino != inode:
                raise RuntimeError("Owned namespace identity changed; cleanup stopped")
            owned_processes_stop(name, inode)
        if linked:
            ip("link", "delete", host)
        if created:
            ip("netns", "delete", name)
        wrapper.unlink(missing_ok=True)
        directory.rmdir()
        evidence["owned_namespace_removed"] = not Path("/run/netns", name).exists()
        evidence["owned_link_removed"] = ip("link", "show", host, check=False).returncode != 0
        if not evidence["owned_namespace_removed"] or not evidence["owned_link_removed"]:
            raise RuntimeError("Owned browser network cleanup is incomplete")


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--listen", type=int, required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    tasks = set()
    server = await asyncio.start_server(
        lambda r, w: relay(r, w, (args.target, args.port), tasks), "127.0.0.1", args.listen
    )
    print("READY", flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
