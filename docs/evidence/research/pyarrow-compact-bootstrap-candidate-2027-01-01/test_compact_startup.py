import ast
import base64
import gzip
import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from compact_startup import PATTERN, _unpack, compact

ROOT = Path("/Users/josh/jarvis-maintenance-original-rehearsal-20270101")
PLAN = json.loads((ROOT / "plan-private.json").read_text())


@pytest.mark.parametrize("role", ["helper", "watch"])
def test_preserves_every_embedded_file_and_launch_command(role):
    original = PLAN["startup_scripts"][role]
    changed, manifest = compact(original)
    before = [
        base64.b64decode(match[1], validate=True)
        for match in PATTERN.finditer(original)
    ]
    code = changed.split("<<'JARVIS_PAYLOAD'\n", 1)[1].rsplit("\nJARVIS_PAYLOAD\n", 1)[
        0
    ]
    tree = ast.parse(code)
    after = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "_unpack"
        ):
            after.append(_unpack(*(ast.literal_eval(arg) for arg in node.args)))
    assert after == before and len(manifest) == len(before)
    assert changed.split("subprocess.run(")[-1] == original.split("subprocess.run(")[-1]
    subprocess.run(
        ["/bin/bash", "-n"], input=changed.encode(), capture_output=True, check=True
    )
    assert compact(original)[0] == changed


@pytest.mark.parametrize("case", ["hash", "truncation", "expansion", "invalid-base64"])
def test_rejects_corruption_and_unbounded_expansion(case):
    raw = b"bounded verified file"
    packed = base64.b64encode(gzip.compress(raw, mtime=0)).decode()
    digest = hashlib.sha256(raw).hexdigest()
    size = len(raw)
    if case == "hash":
        digest = "0" * 64
    if case == "truncation":
        packed = base64.b64encode(gzip.compress(raw, mtime=0)[:-4]).decode()
    if case == "expansion":
        packed = base64.b64encode(gzip.compress(b"x" * 1000000, mtime=0)).decode()
    if case == "invalid-base64":
        packed = "***"
    with pytest.raises((ValueError, EOFError, OSError)):
        _unpack(packed, size, digest)
