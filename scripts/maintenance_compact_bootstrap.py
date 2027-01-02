"""Offline candidate: compress each embedded file without changing its bytes."""

import base64
import gzip
import hashlib
import inspect
import io
import re

MAX_RAW = 240 * 1024
PATTERN = re.compile(
    r"^b=base64\.b64decode\('([A-Za-z0-9+/=]+)',validate=True\)\n"
    r"assert hashlib\.sha256\(b\)\.hexdigest\(\)=='([0-9a-f]{64})'$",
    re.MULTILINE,
)


def _unpack(encoded, size, digest):
    if not 0 < size <= 240 * 1024 or len(encoded) > 240 * 1024:
        raise ValueError("Bounded embedded file required")
    packed = base64.b64decode(encoded, validate=True)
    with gzip.GzipFile(fileobj=io.BytesIO(packed)) as reader:
        raw = reader.read(size + 1)
    if len(raw) != size or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Embedded file size/digest differs")
    return raw


def compact(script):
    prefix = (
        "#!/bin/bash\nset -euo pipefail\numask 077\n"
        "/usr/bin/python3 - <<'JARVIS_PAYLOAD'\n"
        "import base64,hashlib,os,stat,subprocess\nfrom pathlib import Path\n"
    )
    if not script.startswith(prefix) or len(script.encode()) > MAX_RAW:
        raise ValueError("Exact reviewed bootstrap envelope required")
    manifest = []

    def replace(match):
        raw = base64.b64decode(match[1], validate=True)
        if hashlib.sha256(raw).hexdigest() != match[2] or not 0 < len(raw) <= MAX_RAW:
            raise ValueError("Original embedded file digest/size differs")
        encoded = base64.b64encode(gzip.compress(raw, compresslevel=9, mtime=0)).decode()
        assert _unpack(encoded, len(raw), match[2]) == raw
        manifest.append(
            {
                "raw_bytes": len(raw),
                "sha256": match[2],
                "compressed_base64_bytes": len(encoded),
            }
        )
        return (
            "b=_unpack("
            + repr(encoded)
            + ","
            + str(len(raw))
            + ","
            + repr(match[2])
            + ")\nassert hashlib.sha256(b).hexdigest()=="
            + repr(match[2])
        )

    transformed, count = PATTERN.subn(replace, script)
    if count not in {2, 3}:
        raise ValueError("Exact helper/watch file count required")
    transformed = transformed.replace(
        prefix, prefix + "import gzip,io\n" + inspect.getsource(_unpack) + "\n", 1
    )
    if len(transformed.encode()) >= len(script.encode()) or len(transformed.encode()) > 128 * 1024:
        raise ValueError("Candidate does not meet the experimental size target")
    return transformed, manifest
