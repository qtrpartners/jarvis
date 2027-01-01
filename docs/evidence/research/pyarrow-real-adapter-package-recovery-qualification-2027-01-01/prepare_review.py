"""Local-only review preparation. Generates no cloud resources or approvals."""

import base64
import hashlib
import importlib
import io
import json
import os
import secrets
import subprocess
import sys
import tempfile
import zipfile
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import lease_policy as policy

ROOT = Path(__file__).resolve().parent
if (
    Path("/Users/josh/jarvis-maintenance-adapter-package-recovery-qualification-20270101")
    != ROOT
):
    raise RuntimeError(
        "Review copies must not run; use only the private qualification directory"
    )
SOURCE = Path("/Users/josh/Projects/jarvis-maintenance-cloud-adapter-20261231")
OLD = Path("/Users/josh/jarvis-production-cold-mask-lease-20261231")
os.umask(0o077)


def write(name, value):
    path = ROOT / name
    with path.open("x") as f:
        f.write(
            value
            if isinstance(value, str)
            else json.dumps(value, sort_keys=True, indent=2) + "\n"
        )
    path.chmod(0o600)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


if (ROOT / "plan-private.json").exists():
    raise FileExistsError("Already prepared; never regenerate keys/prefix silently")
head = subprocess.check_output(
    ["git", "rev-parse", "HEAD"], cwd=SOURCE, text=True
).strip()
assert head == "5cff5d82a5fd035af8729c470478221896e61c15"
assert not subprocess.check_output(
    ["git", "status", "--porcelain"], cwd=SOURCE, text=True
)
base = json.loads((OLD / "inspection-plan-private.json").read_text())
write("baseline-plan-private.json", base)
nonce = secrets.token_hex(4)
prefix = "jarvis-forward-" + nonce
keyroot = ROOT / "key"
keyroot.mkdir(mode=0o700)
key = keyroot / "client"
subprocess.run(
    [
        "/usr/bin/ssh-keygen",
        "-q",
        "-t",
        "ed25519",
        "-N",
        "",
        "-C",
        prefix,
        "-f",
        str(key),
    ],
    check=True,
)
key.chmod(0o600)
Path(str(key) + ".pub").chmod(0o600)
public = Path(str(key) + ".pub").read_text()
modules = [
    "__init__",
    "maintenance_cloud_io",
    "maintenance_cloud_adapter",
    "maintenance_cloud_runner",
    "maintenance_supervisor",
    "maintenance_forward_repair",
    "maintenance_host_agent",
    "maintenance_native_connector",
    "maintenance_native_hosts",
    "maintenance_host_keys",
    "maintenance_auth_observer",
]
buffer = io.BytesIO()
members = {}
with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
    for module in modules:
        name = "scripts/" + module + ".py"
        raw = (SOURCE / name).read_bytes()
        members[name] = hashlib.sha256(raw).hexdigest()
        info = zipfile.ZipInfo(name, (2026, 12, 31, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info, raw)
bundle = buffer.getvalue()
(ROOT / "source.zip").write_bytes(bundle)
(ROOT / "source.zip").chmod(0o600)
# Import fixed, side-effect-free image constants; no cloud invocation.
sys.path.insert(0, str(SOURCE))
promotion = importlib.import_module("scripts.maintenance_promotion")

image = promotion.normal.SOURCE_IMAGE + "@" + promotion.recovery.DIGEST
packages = json.loads((ROOT / "docker-packages.json").read_text())["packages"]
private_sockets = {
    r: str(Path(tempfile.mkdtemp(prefix="jfa-" + r[0] + "-", dir="/private/tmp")) / "m")
    for r in policy.ROLES
}
for v in private_sockets.values():
    Path(v).parent.chmod(0o700)
bootstrap_sha = sha(ROOT / "bootstrap_guest.py")
configs = {}
starts = {}
for role in policy.SLOTS:
    config = {
        "prefix": prefix,
        "role": role,
        "image": image,
        "state_bucket": prefix + "-state",
        "await_scope_seconds": 1500,
        "inhibition_token": hashlib.sha256((prefix + "/" + role).encode()).hexdigest()[
            :32
        ],
        "bundle_base64": base64.b64encode(bundle).decode(),
        "bundle_sha256": hashlib.sha256(bundle).hexdigest(),
        "bundle_members": members,
        "docker_packages": packages,
    }
    configs[role] = config
    configname = "config-" + role + ".json"
    write(configname, config)
    # Single bounded startup invocation. No credentials, raw key material or retry loop.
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
    starts[role] = startup
phase = (
    Decimal("0.60")
    + Decimal(110) * 2 * Decimal(".000232877")
    + Decimal(".25")
    + Decimal(".01")
    + Decimal(".10")
    + Decimal(".20")
)
prior = Decimal("18.1214139250")
p = {
    "schema_version": 1,
    "purpose": (
        "real isolated cloud adapter plus independent supervisor hard-worker-loss qualification"
    ),
    "prefix": prefix,
    "source_head": head,
    "source_tree": subprocess.check_output(
        ["git", "rev-parse", "HEAD^{tree}"], cwd=SOURCE, text=True
    ).strip(),
    "not_before": "2027-01-01T03:30:00Z",
    "start_before": "2027-01-01T07:00:00Z",
    "cleanup_before": "2027-01-01T08:30:00Z",
    "phase_cap_USD": "1.50",
    "previous_cumulative_cap_USD": "19.00",
    "cumulative_cap_USD": "20.50",
    "retained_prior_USD": str(prior),
    "new_phase_reservation_USD": str(phase),
    "retained_total_USD": str(prior + phase),
    "cpu_count": 4,
    "boot_GiB": {"control": 30, "feed": 30, "notebook": 30, "watch": 20},
    "custom_permissions": {k: list(v) for k, v in policy.PERMISSIONS.items()},
    "repository_iam_expiry_exception": "staged-host-and-managed-reader-revoked-on-cleanup",
    "repository_project": "qtr-jarvis-stage",
    "managed_run_agent": json.loads(
        (ROOT / "registry-baseline-private.json").read_text()
    )["managed_agent"],
    "managed_run_agent_reader_preexisting": json.loads(
        (ROOT / "registry-baseline-private.json").read_text()
    )["managed_agent_direct_reader_preexisting"],
    "original_changes_allowed": False,
    "production_deployment_allowed": False,
    "protected_numeric_ids": [str(v["id"]) for v in base["source_vms"].values()]
    + [str(v["id"]) for v in base["source_boot_disks"].values()],
    "network": base["network"],
    "subnetwork": base["subnetwork"],
    "iap_tags": {"items": base["source_vms"]["control"]["tags"]["items"]},
    "helper_image": base["helper_image"],
    "username": base["username"],
    "public_key": public,
    "image": image,
    "forbidden_digests": [base["expected_idle_batch_image"].rsplit("@", 1)[1]],
    "startup_scripts": starts,
    "controller_id": "operator-" + nonce,
    "host_agent_sha256": members["scripts/maintenance_host_agent.py"],
    "guest_bootstrap_sha256": bootstrap_sha,
    "socket_paths": private_sockets,
    "operator_auth": {
        "evidence_directory": str(ROOT / "worker"),
        "private_key": str(key),
        "public_key_sha256": sha(Path(str(key) + ".pub")),
        "gcloud": "/Users/josh/.local/share/jarvis-bootstrap/tools/google-cloud-sdk/bin/gcloud",
        "username": base["username"],
        "uid": base["oslogin_uid"],
        "observer_sha256": members["scripts/maintenance_auth_observer.py"],
    },
    "job_script": (
        "import json,time; import airflow,pyarrow; "
        "print(json.dumps({'airflow':airflow.__version__,'pyarrow':pyarrow.__version__,"
        "'arrow_cpp':pyarrow.cpp_version}),flush=True); time.sleep(110)"
    ),
    "asset_sha256": {},
}
(ROOT / "worker").mkdir(mode=0o700)
for n in [
    "lease_policy.py",
    "bootstrap_guest.py",
    "docker-packages.json",
    "source.zip",
    "baseline-plan-private.json",
    "key/client.pub",
    *["startup-" + r + ".sh" for r in policy.SLOTS],
    *["config-" + r + ".json" for r in policy.SLOTS],
]:
    p["asset_sha256"][n] = sha(ROOT / n)
policy.validate_plan(p)
write("plan-private.json", p)
write(
    "approval-template.json",
    {
        "owner": "joshuamyers22",
        "plan_sha256": policy.sha(p),
        "review": "PENDING-PINNED-REVIEW",
        "phase_cap_USD": "1.50",
        "cumulative_cap_USD": "20.50",
        "original_changes_allowed": False,
        "production_deployment_allowed": False,
        **{
            k: False
            for k in [
                "one_phase",
                "temporary_scoped_IAM",
                "guest_package_installation",
                "one_key_registration",
                "seven_VM_starts",
                "three_native_authentications",
                "one_job_submission",
                "worker_SIGKILL",
                "manual_delegation",
                "shortened_notice",
                "repository_unconditional_binding_authorized",
                "staging_managed_agent_reader_authorized",
            ]
        },
    },
)
write(
    "rendered-creation-requests-private.json",
    policy.create_requests(
        p, datetime.fromisoformat(p["not_before"].replace("Z", "+00:00"))
    ),
)
write(
    "local-preparation-receipt.json",
    {
        "prepared_at": datetime.now(UTC).isoformat(),
        "plan_sha256": policy.sha(p),
        "private_plan_bytes_sha256": sha(ROOT / "plan-private.json"),
        "source_head": head,
        "source_zip_sha256": sha(ROOT / "source.zip"),
        "source_members": members,
        "bootstrap_sha256": bootstrap_sha,
        "startup_sha256": {
            r: sha(ROOT / ("startup-" + r + ".sh")) for r in policy.SLOTS
        },
        "public_key_sha256": sha(Path(str(key) + ".pub")),
        "key_registered": False,
        "GCP_mutations": 0,
        "new_phase_reservation_USD": str(phase),
        "retained_total_USD": str(prior + phase),
    },
)
print(
    json.dumps(
        {
            "source_members": len(members),
            "phase_reservation_USD": str(phase),
            "retained_total_USD": str(prior + phase),
            "GCP_mutations": 0,
        }
    )
)
