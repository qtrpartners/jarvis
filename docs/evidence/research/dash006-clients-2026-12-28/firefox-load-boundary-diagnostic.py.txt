"""Controlled local navigation experiment; no Jarvis qualification claim."""

import asyncio
import hashlib
import json
import platform
import time
from pathlib import Path

from playwright.async_api import TimeoutError as BrowserTimeout
from playwright.async_api import async_playwright


async def main():
    release = asyncio.Event()
    writers = set()

    async def serve(reader, writer):
        writers.add(writer)
        try:
            request = await reader.readuntil(b"\r\n\r\n")
            if request.split(b" ")[1] == b"/pending.js":
                await release.wait()
                body = b"/* finished */"
            else:
                body = (
                    b'<input type="range" aria-label="scale"><p>Ready</p>'
                    b'<script async src="/pending.js"></script>'
                )
            writer.write(
                b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: "
                + str(len(body)).encode()
                + b"\r\nConnection: close\r\n\r\n"
                + body
            )
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()
            writers.discard(writer)

    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    result = {
        "scope": "controlled loopback Firefox navigation experiment; no application qualification",
        "os": platform.platform(),
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    try:
        async with async_playwright() as p:
            browser = await p.firefox.launch(headless=True)
            result["actual_firefox_version"] = browser.version
            try:
                page = await browser.new_page()
                await page.goto(f"http://127.0.0.1:{port}/dashboard/", wait_until="commit")
                await page.get_by_role("slider").wait_for(timeout=3000)
                result["slider_visible_before_load"] = await page.get_by_role("slider").is_visible()
                result["result_visible_before_load"] = await page.get_by_text("Ready", exact=True).is_visible()
                result["document_loading"] = await page.evaluate("document.readyState === 'loading' || document.readyState === 'interactive'")
                try:
                    await page.wait_for_url("**/dashboard/", timeout=1500)
                except BrowserTimeout:
                    result["default_url_wait_timed_out"] = True
                else:
                    result["default_url_wait_timed_out"] = False
                started = time.monotonic()
                await page.wait_for_url("**/dashboard/", wait_until="commit", timeout=1500)
                result["commit_wait_seconds"] = round(time.monotonic() - started, 4)
                result["commit_wait_passed"] = True
                release.set()
                await page.wait_for_load_state("load", timeout=3000)
                result["load_completed_after_resource_release"] = True
                assert result["default_url_wait_timed_out"]
                assert result["slider_visible_before_load"] and result["result_visible_before_load"]
            finally:
                await browser.close()
    finally:
        release.set()
        server.close()
        await server.wait_closed()
        for writer in list(writers):
            writer.close()
    result["listeners_and_browser_closed"] = True
    Path(__file__).with_suffix(".json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


asyncio.run(main())
