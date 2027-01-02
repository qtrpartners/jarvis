"""Fixed isolated UID worker; exact approved execution, metadata-only output."""

import ctypes
import hashlib
import json
import os
import re
import stat
import sys
import time
from pathlib import PurePosixPath


def source(request):
    path = request["path"]
    parts = PurePosixPath(path).parts
    if (
        not parts
        or any(p.startswith(".") or p == ".." for p in parts)
        or PurePosixPath(path).is_absolute()
        or PurePosixPath(path).as_posix() != path
        or "\\" in path
        or len(path) > 240
    ):
        raise ValueError
    directory = os.open("/home/workspace", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    opened = [directory]
    if os.fstat(directory).st_uid != os.geteuid():
        os.close(directory)
        raise ValueError
    try:
        for part in parts[:-1]:
            directory = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory
            )
            opened.append(directory)
        descriptor = os.open(
            parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
        )
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid():
                raise ValueError
            raw = stream.read(128001)
        if len(raw) > 128000 or hashlib.sha256(raw).hexdigest() != request["source_sha256"]:
            raise ValueError
        if path.lower().endswith(".ipynb"):
            value = json.loads(raw)
            cell = value["cells"][request["cell"]]
            if cell["cell_type"] != "code":
                raise ValueError
            code = "".join(cell["source"])
        elif path.lower().endswith(".py") and request["cell"] is None:
            code = raw.decode()
        else:
            raise ValueError
        if code != request["code"]:
            raise ValueError
    finally:
        for descriptor in reversed(opened):
            os.close(descriptor)


def execute(request):
    from jupyter_client import BlockingKernelClient

    if (
        os.geteuid() < 100001
        or set(request) != {"kernel", "code", "seconds", "path", "source_sha256", "cell"}
        or not isinstance(request["kernel"], str)
        or re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", request["kernel"]) is None
        or not isinstance(request["code"], str)
        or not 1 <= len(request["code"].encode()) <= 64000
        or type(request["seconds"]) is not int
        or not 1 <= request["seconds"] <= 15
    ):
        raise ValueError
    if ctypes.CDLL(None, use_errno=True).prctl(4, 0, 0, 0, 0) != 0:
        raise RuntimeError
    source(request)
    directory = os.open("/tmp/jupyter-runtime", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise ValueError
        descriptor = os.open(
            "kernel-" + request["kernel"] + ".json",
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
            dir_fd=directory,
        )
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1
                or info.st_uid != os.geteuid()
                or info.st_mode & 0o077
                or info.st_size > 8192
            ):
                raise ValueError
            connection = json.loads(stream.read(8193))
    finally:
        os.close(directory)
    if (
        connection.get("ip") not in {"127.0.0.1", "::1"}
        or connection.get("transport") != "tcp"
        or any(
            type(connection.get(k)) is not int or not 1024 <= connection[k] <= 65535
            for k in ("shell_port", "iopub_port", "stdin_port", "control_port", "hb_port")
        )
    ):
        raise ValueError
    client = BlockingKernelClient()
    client.load_connection_info(connection)
    client.start_channels()
    identifier = None
    digest, size = hashlib.sha256(), 0
    try:
        client.wait_for_ready(timeout=3)
        # The owner policy explicitly dedicates this kernel/workspace to this integration.
        identifier = client.execute(
            request["code"], silent=False, store_history=True, allow_stdin=False, stop_on_error=True
        )
        expires = time.monotonic() + request["seconds"]
        while time.monotonic() < expires:
            message = client.get_iopub_msg(timeout=max(0.01, expires - time.monotonic()))
            if message.get("parent_header", {}).get("msg_id") != identifier:
                continue
            content = message.get("content", {})
            raw = json.dumps(
                content, sort_keys=True, separators=(",", ":"), allow_nan=False
            ).encode()
            size += len(raw)
            if size > 128000:
                raise TimeoutError
            digest.update(raw)
            if message.get("msg_type") == "status" and content.get("execution_state") == "idle":
                reply = client.get_shell_msg(timeout=max(0.01, min(2, expires - time.monotonic())))
                if reply.get("parent_header", {}).get("msg_id") != identifier:
                    raise ValueError
                return {
                    "state": "complete"
                    if reply.get("content", {}).get("status") == "ok"
                    else "failed",
                    "execution_id": identifier,
                    "output_sha256": digest.hexdigest(),
                }
        raise TimeoutError
    except Exception:
        if identifier is None:
            return {"state": "unavailable", "execution_id": None, "output_sha256": None}
        try:
            client.session.send(client.control_channel.socket, "interrupt_request", content={})
            expires = time.monotonic() + 2
            while time.monotonic() < expires:
                message = client.get_iopub_msg(timeout=max(0.01, expires - time.monotonic()))
                if (
                    message.get("parent_header", {}).get("msg_id") == identifier
                    and message.get("msg_type") == "status"
                    and message.get("content", {}).get("execution_state") == "idle"
                ):
                    return {
                        "state": "cancelled",
                        "execution_id": identifier,
                        "output_sha256": digest.hexdigest(),
                    }
        except Exception:
            pass
        return {
            "state": "interruption_unconfirmed",
            "execution_id": identifier,
            "output_sha256": None,
        }
    finally:
        client.stop_channels()


def main():
    if os.geteuid() < 100001 or ctypes.CDLL(None, use_errno=True).prctl(4, 0, 0, 0, 0) != 0:
        return 1
    raw = sys.stdin.buffer.read(128001)
    if len(raw) > 128000:
        return 1
    try:
        result = execute(json.loads(raw))
    except Exception:
        result = {"state": "unavailable", "execution_id": None, "output_sha256": None}
    sys.stdout.write(json.dumps(result, separators=(",", ":")) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
