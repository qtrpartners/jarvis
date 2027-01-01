"""Local freeze refresh; preserves names/key/sockets and never grants authority."""

import base64
import hashlib
import json
from datetime import datetime
from pathlib import Path

import lease_policy as policy

ROOT = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name, value):
    p = ROOT / name
    p.write_text(
        value
        if isinstance(value, str)
        else json.dumps(value, sort_keys=True, indent=2) + "\n"
    )
    p.chmod(0o600)


if (ROOT / "phase-intent.json").exists():
    raise RuntimeError("A consumed plan cannot be refreshed")
p = json.loads((ROOT / "plan-private.json").read_text())
p["custom_permissions"] = {k: list(v) for k, v in policy.PERMISSIONS.items()}
for role in policy.SLOTS:
    config = json.loads((ROOT / ("config-" + role + ".json")).read_text())
    config["inhibition_token"] = hashlib.sha256(
        (p["prefix"] + "/" + role).encode()
    ).hexdigest()[:32]
    write("config-" + role + ".json", config)
    startup = """#!/bin/bash
set -euo pipefail
umask 077
export DEBIAN_FRONTEND=noninteractive
install -d -m 0700 /run/jarvis-forward-bootstrap
python3 - <<'INNER'
import base64,hashlib
from pathlib import Path
root=Path('/run/jarvis-forward-bootstrap')
"""
    for name, raw in [
        ("bootstrap.py", (ROOT / "bootstrap_guest.py").read_bytes()),
        ("config.json", json.dumps(config, sort_keys=True).encode()),
    ]:
        startup += (
            "raw=base64.b64decode("
            + repr(base64.b64encode(raw).decode())
            + ",validate=True)\n"
        )
        startup += (
            "assert hashlib.sha256(raw).hexdigest()=="
            + repr(hashlib.sha256(raw).hexdigest())
            + "\n"
        )
        startup += "p=root/" + repr(name) + "; p.write_bytes(raw); p.chmod(0o600)\n"
    startup += (
        "INNER\nexec timeout --signal=TERM --kill-after=15 "
        + ("5400" if role == "watch" else "1800")
        + (
            " /usr/bin/python3 /run/jarvis-forward-bootstrap/bootstrap.py"
            " /run/jarvis-forward-bootstrap/config.json\n"
        )
    )
    assert len(startup.encode()) < 200000
    write("startup-" + role + ".sh", startup)
    p["startup_scripts"][role] = startup
p["guest_bootstrap_sha256"] = sha(ROOT / "bootstrap_guest.py")
for name in [
    "trusted-stage-subject.json",
    "registry_preflight.py",
    "test_registry_preflight.py",
    "observe_cleanup.py",
    "test_observe_cleanup.py",
    "policy_readback.py",
    "test_policy_readback.py",
    "test_execute_setup.py",
    "rpc_timeouts.py",
    "test_rpc_timeouts.py",
    "test_manual_rpc.py",
    "execute_setup.py",
    "cleanup_setup.py",
    "registry-baseline-private.json",
    "direct_prices.py",
    "test_direct_prices.py",
    "schema-reference.json",
    "schema_preflight.py",
    "test_schema_preflight.py",
    "manual_rpc.py",
    "lease_policy.py",
    "bootstrap_guest.py",
    "docker-packages.json",
    "prepare_review.py",
    "refresh_review.py",
    "readonly_preflight.py",
    "original_guard.py",
    "test_lease_policy.py",
    "test_bootstrap_package_recovery.py",
    "MANUAL-RUNBOOK.md",
    "source.zip",
    "baseline-plan-private.json",
    "key/client.pub",
    *["startup-" + r + ".sh" for r in policy.SLOTS],
    *["config-" + r + ".json" for r in policy.SLOTS],
]:
    p["asset_sha256"][name] = sha(ROOT / name)
policy.validate_plan(p)
write("plan-private.json", p)
a = json.loads((ROOT / "approval-template.json").read_text())
a["plan_sha256"] = policy.sha(p)
write("approval-template.json", a)
write(
    "rendered-creation-requests-private.json",
    policy.create_requests(
        p, datetime.fromisoformat(p["not_before"].replace("Z", "+00:00"))
    ),
)
receipt = json.loads((ROOT / "local-preparation-receipt.json").read_text())
receipt.update(
    plan_sha256=policy.sha(p),
    private_plan_bytes_sha256=sha(ROOT / "plan-private.json"),
    bootstrap_sha256=sha(ROOT / "bootstrap_guest.py"),
    startup_sha256={r: sha(ROOT / ("startup-" + r + ".sh")) for r in policy.SLOTS},
    frozen_assets=len(p["asset_sha256"]),
)
write("local-preparation-receipt.json", receipt)
print(
    json.dumps(
        {"frozen_assets": len(p["asset_sha256"]), "GCP_mutations": 0, "approval": False}
    )
)
