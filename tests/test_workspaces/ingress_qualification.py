"""Owned native Hub/proxy/direct-backend input and current-grant qualification."""

import socket
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import httpx


def qualify(fixture, config, token, *, backend_host):
    username = fixture["workspace_users"]["alice"].username
    roots = {
        "proxy": config.public_url,
        "backend": f"http://{backend_host}:{config.api_port}",
    }
    results = {}
    headers = {"Authorization": "token " + token}
    for label, root in roots.items():
        endpoint = root + "/hub/api/workspaces"
        with httpx.Client(trust_env=False, headers=headers, timeout=15) as client:
            assert client.get(endpoint).status_code == 200
            cases = {
                "oversized": (b"x" * 8193, "application/json", {}),
                "malformed": (b"{", "application/json", {}),
                "nonobject": (b"[]", "application/json", {}),
                "wrong_media": (b"{}", "application/x-www-form-urlencoded", {}),
                "compressed": (b"{}", "application/json", {"Content-Encoding": "gzip"}),
            }
            statuses = {}
            for name, (body, mime, extra) in cases.items():
                reply = client.post(endpoint, content=body, headers={"Content-Type": mime} | extra)
                assert reply.status_code in {400, 413, 415}, (label, name, reply.status_code)
                statuses[name] = reply.status_code
            assert client.get(endpoint).status_code == 200
            results[label] = statuses

    # All four real proxy/backend receipts have fixed ten-second deadlines.
    def stalled(label, kind):
        root = urlsplit(roots[label])
        started = time.monotonic()
        with socket.create_connection((root.hostname, root.port), timeout=15) as connection:
            raw = (
                "POST /hub/api/workspaces HTTP/1.1\r\nHost: "
                + root.netloc
                + "\r\nAuthorization: token "
                + token
                + "\r\nContent-Type: application/json\r\n"
            )
            raw += "X-Slow: " if kind == "headers" else "Content-Length: 8192\r\n\r\n{"
            connection.sendall(raw.encode())
            try:
                reply = connection.recv(1024)
            except ConnectionResetError:
                reply = b""
            assert b" 200 " not in reply
        elapsed = time.monotonic() - started
        assert elapsed < 15
        return label + "_" + kind, round(elapsed, 3)

    with ThreadPoolExecutor(4) as executor:
        futures = [
            executor.submit(stalled, label, kind) for label in roots for kind in ("headers", "body")
        ]
        with httpx.Client(trust_env=False, headers=headers, timeout=5) as client:
            assert client.get(roots["proxy"] + "/hub/api/workspaces").status_code == 200
        results["slow_receipt_seconds"] = dict(future.result(timeout=15) for future in futures)

    owner = fixture["owner"]
    owner.execute("UPDATE workspace_user SET enabled=FALSE WHERE username=%s", (username,))
    owner.commit()
    try:
        for label, root in roots.items():
            with httpx.Client(trust_env=False, headers=headers, timeout=5) as client:
                code = client.get(root + "/hub/api/workspaces").status_code
                assert code == 403
                results[label]["current_grant_denied"] = code
    finally:
        owner.execute("UPDATE workspace_user SET enabled=TRUE WHERE username=%s", (username,))
        owner.commit()
    for label, root in roots.items():
        with httpx.Client(trust_env=False, headers=headers, timeout=5) as client:
            assert client.get(root + "/hub/api/workspaces").status_code == 200
            results[label]["recovery"] = True
    return results
