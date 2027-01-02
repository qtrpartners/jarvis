import ast
import base64
import gzip
import hashlib
import subprocess

import pytest

from scripts.maintenance_compact_bootstrap import _unpack, compact


def bootstrap(files):
    script = (
        "#!/bin/bash\nset -euo pipefail\numask 077\n"
        "/usr/bin/python3 - <<'JARVIS_PAYLOAD'\n"
        "import base64,hashlib,os,stat,subprocess\nfrom pathlib import Path\n"
    )
    for raw in files:
        script += (
            f"b=base64.b64decode({base64.b64encode(raw).decode()!r},validate=True)\n"
            f"assert hashlib.sha256(b).hexdigest()=={hashlib.sha256(raw).hexdigest()!r}\n"
        )
    return script + "subprocess.run(['python3','unchanged.py'],check=True)\nJARVIS_PAYLOAD\n"


@pytest.mark.parametrize("count", [2, 3])
def test_preserves_all_file_bytes_and_launch_command(count):
    files = [(b"configuration fixture\n" * 2000) + bytes([index]) for index in range(count)]
    original = bootstrap(files)
    changed, manifest = compact(original)
    code = changed.split("<<'JARVIS_PAYLOAD'\n", 1)[1].rsplit("\nJARVIS_PAYLOAD\n", 1)[0]
    calls = [
        node
        for node in ast.walk(ast.parse(code))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "_unpack"
    ]
    assert [_unpack(*(ast.literal_eval(arg) for arg in node.args)) for node in calls] == files
    assert len(manifest) == count
    assert changed.split("subprocess.run(")[-1] == original.split("subprocess.run(")[-1]
    assert compact(original)[0] == changed
    subprocess.run(["/bin/bash", "-n"], input=changed, text=True, check=True)


@pytest.mark.parametrize("case", ["hash", "truncation", "expansion", "invalid-base64", "oversized"])
def test_corrupt_or_unbounded_embedded_files_are_rejected(case):
    raw = b"bounded verified file"
    packed = base64.b64encode(gzip.compress(raw, mtime=0)).decode()
    digest, size = hashlib.sha256(raw).hexdigest(), len(raw)
    if case == "hash":
        digest = "0" * 64
    elif case == "truncation":
        packed = base64.b64encode(gzip.compress(raw, mtime=0)[:-4]).decode()
    elif case == "expansion":
        packed = base64.b64encode(gzip.compress(b"x" * 1000000, mtime=0)).decode()
    elif case == "invalid-base64":
        packed = "***"
    elif case == "oversized":
        size = 240 * 1024 + 1
    with pytest.raises((ValueError, EOFError, OSError)):
        _unpack(packed, size, digest)


def test_unreviewed_envelope_is_rejected():
    with pytest.raises(ValueError):
        compact("#!/bin/bash\nunreviewed-command\n")
