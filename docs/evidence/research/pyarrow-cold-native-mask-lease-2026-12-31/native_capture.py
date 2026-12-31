"""Private output capture for the frozen native-only authenticated master."""

import subprocess
from datetime import UTC, datetime

from runtime_reads import ROOT, save


def native(master, name, command, *, input_text=None, timeout=180):
    started = datetime.now(UTC)
    try:
        result = master.run(command, stdin=input_text, timeout=timeout)
    except subprocess.TimeoutExpired:
        save(
            name + "-outcome-uncertain.json",
            {
                "at": datetime.now(UTC).isoformat(),
                "started": started.isoformat(),
                "repeat_forbidden": True,
            },
        )
        raise
    for suffix, value in [("stdout", result.stdout), ("stderr", result.stderr)]:
        path = ROOT / (name + "-" + suffix + "-private.txt")
        path.write_text(value)
        path.chmod(0o600)
    save(
        name + "-command-result.json",
        {
            "started": started.isoformat(),
            "finished": datetime.now(UTC).isoformat(),
            "returncode": result.returncode,
            "native_mux_only": True,
            "duration_is_server_runtime": False,
            "repeat_forbidden": True,
        },
    )
    if result.returncode:
        raise RuntimeError(
            "Native guest call failed; stop, retain diagnostics and do not authenticate again"
        )
    return result.stdout
