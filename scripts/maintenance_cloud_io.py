"""Bounded authenticated Google REST and immutable repair-state storage.

No HTTP mutation is retried. State writes use create-only preconditions; a lost
write reply must be reconciled by a read, never by submitting it again.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
import tempfile
import threading
import time
import traceback
from pathlib import Path
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

HOSTS = frozenset({"compute.googleapis.com", "run.googleapis.com", "storage.googleapis.com"})
MAX_BYTES = 2 * 1024**2


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value: object) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


class ProviderError(RuntimeError):
    def __init__(self, status: int):
        self.status = status
        super().__init__(f"Google request failed with HTTP{status}; no automatic retry")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RuntimeError("Authenticated provider redirects are forbidden")


class PrivateTrace:
    """Verified private capture before RPC, including bounded failure responses."""

    def __init__(self, root: Path):
        info = root.lstat()
        if (
            root.is_symlink()
            or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != 0o700
        ):
            raise ValueError("Owned mode0700 provider evidence directory required")
        self.root, self.lock, self.counter, self.bytes = root, threading.Lock(), 0, 0

    def write(self, name, value):
        raw = canonical(value)
        with self.lock:
            self.bytes += len(raw)
            if self.bytes > 64 * 1024**2:
                raise RuntimeError("Provider trace budget exhausted; no further forward work")
        fd = os.open(self.root / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())

    def begin(self, host, path, method, query, body, *, attempt=1, retry_of=None):
        with self.lock:
            self.counter += 1
            number = self.counter
        self.write(
            f"request-{number}.json",
            {
                "at": time.time(),
                "host": host,
                "path": path,
                "method": method,
                "query": query,
                "body_sha256": None if body is None else hashlib.sha256(body).hexdigest(),
                "attempt": attempt,
                "read_retry_of": retry_of,
            },
        )
        return number

    def finish(self, number, status, body, token, *, failure=None):
        clean = body.replace(token.encode(), b"<redacted-bearer>")
        self.write(
            f"response-{number}.json",
            {
                "at": time.time(),
                "status": status,
                "body_sha256": hashlib.sha256(body).hexdigest(),
                "body": clean[: 256 * 1024].decode(errors="replace"),
                "truncated": len(clean) > 256 * 1024,
                "failure": failure,
            },
        )


def transport_failure(error):
    """Bounded diagnostics without error text, URLs, credentials or response data."""
    cause = error.reason if isinstance(error, URLError) else error
    frames = traceback.extract_tb(cause.__traceback__) if isinstance(cause, BaseException) else []
    error_number = getattr(cause, "errno", None)
    return {
        "exception_type": type(error).__name__,
        "cause_type": type(cause).__name__,
        "errno": error_number if isinstance(error_number, int) else None,
        "phase": "TLS_handshake" if any(f.name == "do_handshake" for f in frames) else "transport",
    }


class GoogleJSON:
    """Existing identity; one bounded timeout retry for bodyless GETs only."""

    def __init__(self, gcloud: str = "gcloud", *, metadata: bool = False, evidence=None):
        self.gcloud = gcloud
        self.metadata = metadata
        self.opener = build_opener(NoRedirect())
        self.trace = PrivateTrace(evidence) if evidence is not None else None
        self.clock = time.monotonic

    def access_token(self):
        if self.metadata:
            req = Request(
                "http://metadata.google.internal/computeMetadata/v1/instance/"
                "service-accounts/default/token",
                headers={"Metadata-Flavor": "Google"},
            )
            with self.opener.open(req, timeout=5) as response:
                if response.headers.get("Metadata-Flavor") != "Google":
                    raise ValueError("Expected GCE metadata token response")
                value = response.read(16385)
            if len(value) > 16384:
                raise ValueError("Metadata token response exceeds bound")
            token = json.loads(value)["access_token"]
        else:
            token = subprocess.check_output(
                [self.gcloud, "auth", "print-access-token"], text=True, timeout=15
            ).strip()
        if not isinstance(token, str) or not token or any(c.isspace() for c in token):
            raise ValueError("Bounded existing bearer credential required")
        return token

    def request(self, host, path, *, method="GET", data=None, query=None, optional=False):
        if host not in HOSTS or not re.fullmatch(r"[A-Za-z0-9_./:%+-]+", path):
            raise ValueError("Canonical allowlisted Google endpoint required")
        if ".." in path.split("/") or path.startswith("/"):
            raise ValueError("Relative canonical provider path required")
        token = self.access_token()
        raw = None if data is None else canonical(data)
        if raw is not None and len(raw) > MAX_BYTES:
            raise ValueError("Provider body exceeds bound")
        url = "https://" + host + "/" + path
        if query:
            url += "?" + urlencode(query)
        req = Request(
            url,
            data=raw,
            method=method,
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        )
        reading = method == "GET" and raw is None
        deadline = self.clock() + 30
        first = None
        for attempt in range(1, 3 if reading else 2):
            remaining = deadline - self.clock() if reading else 30
            if remaining <= 0:
                raise TimeoutError("Provider read request budget exhausted")
            number = (
                self.trace.begin(host, path, method, query, raw, attempt=attempt, retry_of=first)
                if self.trace
                else None
            )
            first = number if first is None else first
            try:
                with self.opener.open(req, timeout=remaining) as response:
                    status = getattr(response, "status", 200)
                    value = response.read(MAX_BYTES + 1)
            except HTTPError as error:
                if self.trace:
                    self.trace.finish(number, error.code, error.read(MAX_BYTES + 1), token)
                if optional and method == "GET" and error.code == 404:
                    if reading and self.clock() > deadline:
                        raise TimeoutError(
                            "Provider read returned beyond its request budget"
                        ) from None
                    return None
                raise ProviderError(error.code) from None
            except Exception as error:
                if self.trace:
                    self.trace.finish(
                        number,
                        type(error).__name__,
                        getattr(error, "partial", b""),
                        token,
                        failure=transport_failure(error),
                    )
                cause = error.reason if isinstance(error, URLError) else error
                if (
                    reading
                    and attempt == 1
                    and isinstance(cause, TimeoutError)
                    and self.clock() < deadline
                ):
                    continue
                raise
            if self.trace:
                self.trace.finish(number, status, value, token)
            if reading and self.clock() > deadline:
                raise TimeoutError("Provider read returned beyond its request budget")
            if len(value) > MAX_BYTES:
                raise ValueError("Provider response exceeds bound")
            return json.loads(value) if value else {}
        raise AssertionError("Provider request attempt bound exhausted")


class State(Protocol):
    def get(self, name: str) -> dict | None: ...
    def create(self, name: str, value: dict) -> None: ...


def key(name: str) -> str:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,100}\.json", name):
        raise ValueError("Fixed bounded state-object name required")
    return name


class FileState:
    """Local qualification only; cross-host operation uses GCSState."""

    def __init__(self, root: Path):
        self.root = root
        info = root.lstat()
        if root.is_symlink() or not stat.S_ISDIR(info.st_mode):
            raise ValueError("Real state directory required")
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError("Owned mode0700 state directory required")

    def get(self, name):
        try:
            fd = os.open(self.root / key(name), os.O_RDONLY | os.O_NOFOLLOW)
        except FileNotFoundError:
            return None
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid():
                raise ValueError("Owned regular state file required")
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("State exceeds bound")
        return json.loads(raw)

    def create(self, name, value):
        raw = canonical(value)
        if len(raw) > MAX_BYTES:
            raise ValueError("State exceeds bound")
        target = self.root / key(name)
        fd, temporary = tempfile.mkstemp(prefix=".pending-", dir=self.root)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            # Atomic publication with no overwrite; readers never observe a partial JSON file.
            os.link(temporary, target, follow_symlinks=False)
        finally:
            os.unlink(temporary)
        directory = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)


class GCSState:
    """Create-only, strongly scoped shared journal for separate operator/supervisor hosts."""

    def __init__(self, api: GoogleJSON, bucket: str, prefix: str):
        if not re.fullmatch(r"[a-z][a-z0-9.-]{2,61}[a-z0-9]", bucket):
            raise ValueError("Exact bucket required")
        if not re.fullmatch(r"jarvis-forward-[a-z0-9-]{1,38}", prefix):
            raise ValueError("Exact repair lease prefix required")
        self.api, self.bucket, self.prefix = api, bucket, prefix

    def get(self, name):
        object_name = quote(self.prefix + "/" + key(name), safe="")
        return self.api.request(
            "storage.googleapis.com",
            "storage/v1/b/" + self.bucket + "/o/" + object_name,
            query={"alt": "media"},
            optional=True,
        )

    def create(self, name, value):
        try:
            self.api.request(
                "storage.googleapis.com",
                "upload/storage/v1/b/" + self.bucket + "/o",
                method="POST",
                data=value,
                query={
                    "uploadType": "media",
                    "name": self.prefix + "/" + key(name),
                    "ifGenerationMatch": "0",
                },
            )
        except ProviderError as error:
            if error.status in {409, 412}:
                raise FileExistsError("Immutable repair state already exists") from None
            raise
