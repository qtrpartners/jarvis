"""Install the approved temporary observer only after stopped-guest isolation proof."""

import json
import os
import plistlib
import subprocess
from pathlib import Path

from lease_guard import require_owner
from prepare_guest import readback

ROOT = Path(__file__).resolve().parent
LABEL = "com.qtrpartners.jarvis.dash006.safari.vm.20261230"
PYTHON = "/Users/josh/Projects/jarvis-research-integrated-acceptance/.venv/bin/python"


def main():
    plan = require_owner(ROOT)
    proof = json.loads((ROOT / "isolation-verified.json").read_text())
    if (
        proof.get("vm_uuid") != plan["vm_uuid"]
        or proof.get("all_required_controls_verified") is not True
    ):
        raise RuntimeError("PrebootIsolationProofRequired")
    readback(plan, "before-observer-install")
    target = Path("/Users/josh/Library/LaunchAgents") / (LABEL + ".plist")
    if target.exists() or target.is_symlink():
        raise RuntimeError("ObserverPathAlreadyExists")
    target.parent.mkdir(exist_ok=True)
    config = {
        "Label": LABEL,
        "ProgramArguments": [PYTHON, str(ROOT / "observer.py")],
        "StartInterval": 30,
        "RunAtLoad": True,
        "ProcessType": "Background",
        "EnvironmentVariables": {
            "PATH": "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        },
        "StandardOutPath": str(ROOT / "private-observer-stdout.txt"),
        "StandardErrorPath": str(ROOT / "private-observer-stderr.txt"),
    }
    with target.open("xb") as file:
        plistlib.dump(config, file)
    target.chmod(0o600)
    subprocess.run(
        ["/bin/launchctl", "bootstrap", "gui/" + str(os.getuid()), str(target)],
        check=True,
        timeout=20,
        capture_output=True,
    )
    (ROOT / "observer-installed.json").write_text(
        json.dumps(
            {
                "label": LABEL,
                "plist": str(target),
                "VM_uuid": plan["vm_uuid"],
                "poll_seconds": 30,
                "temporary": True,
            },
            indent=2,
        )
        + "\n"
    )
    print(
        "Task observer installed; require fresh stopped identity readback before first boot."
    )


if __name__ == "__main__":
    main()
