"""Generate a fresh local packet; no cloud calls, registration, or approval."""

import ast
import base64
import hashlib
import json
import os
import secrets
import subprocess
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import rehearsal_policy as policy

from scripts.maintenance_compact_bootstrap import _unpack, compact

ROOT = Path(__file__).resolve().parent
PARENT = Path("/Users/josh/jarvis-rehearsal-account-readiness-20270101")
SOURCE = Path("/Users/josh/Projects/jarvis-rehearsal-image-store-20270101")


def save(name, value):
    with (ROOT / name).open("x") as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write("\n")


def envelope(files, command):
    result = (
        "#!/bin/bash\nset -euo pipefail\numask 077\n"
        "/usr/bin/python3 - <<'JARVIS_PAYLOAD'\n"
        "import base64,hashlib,os,stat,subprocess\nfrom pathlib import Path\n"
    )
    for name, raw in files.items():
        digest = hashlib.sha256(raw).hexdigest()
        encoded = base64.b64encode(raw).decode()
        result += f"p=Path({name!r});p.parent.mkdir(parents=True,exist_ok=True,mode=0o700)\n"
        result += f"b=base64.b64decode({encoded!r},validate=True)\n"
        result += f"assert hashlib.sha256(b).hexdigest()=={digest!r}\n"
        result += "fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)\n"
        result += 'with os.fdopen(fd,"wb") as f:f.write(b)\n'
    return result + "subprocess.run(" + repr(command) + ",check=True)\nJARVIS_PAYLOAD\n"


def main():
    os.umask(0o077)
    p = json.loads((PARENT / "plan-private.json").read_text())
    old_members = dict(p["source_members"])
    p["source_members"] = {
        name: hashlib.sha256((SOURCE / name).read_bytes()).hexdigest() for name in old_members
    }
    p["source_head"] = "58ff76d4ac3a60c1a922cde4cb8a95e05c51c5ab"
    p["source_tree"] = subprocess.check_output(
        ["git", "rev-parse", "58ff76d4ac3a60c1a922cde4cb8a95e05c51c5ab^{tree}"],
        cwd=SOURCE,
        text=True,
    ).strip()
    p["qualification_harness"] = "58ff76d4ac3a60c1a922cde4cb8a95e05c51c5ab"
    p["host_module_sha256"] = {
        name: p["source_members"]["scripts/" + name + ".py"] for name in p["host_module_sha256"]
    }
    for role in ["control", "feed", "notebook"]:
        for name, before in old_members.items():
            p["startup_scripts"][role] = p["startup_scripts"][role].replace(
                before, p["source_members"][name]
            )
    with zipfile.ZipFile(
        ROOT / "source-bundle.zip",
        "x",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
    ) as archive:
        for name in sorted(p["source_members"]):
            info = zipfile.ZipInfo(name, date_time=(2000, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100600 << 16
            archive.writestr(info, (SOURCE / name).read_bytes(), compresslevel=9)
    p["source_bundle_sha256"] = hashlib.sha256(
        (ROOT / "source-bundle.zip").read_bytes()
    ).hexdigest()
    prefix = "jarvis-forward-" + secrets.token_hex(4)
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
            str(ROOT / "key/client"),
        ],
        check=True,
    )
    public_key = (ROOT / "key/client.pub").read_text()
    p.update(
        created_at=datetime.now(UTC).isoformat(),
        prefix=prefix,
        not_before="2027-01-01T22:30:00Z",
        start_before="2027-01-01T23:00:00Z",
        cleanup_before="2027-01-02T01:00:00Z",
        publisher_main="3e26d6b8e77abf7ffded6d59c04c6fe9a3177580",
        admission_main="75d5b176a2d684e3e2eb0b746417c1e1dc9b9225",
        phase_cap_USD="5.00",
        cumulative_cap_USD="47.00",
        previous_cumulative_cap_USD="42.00",
        retained_prior_USD="41.7938798050",
        retained_with_estimate_USD="46.4201816150",
        public_key=public_key,
        public_key_sha256=hashlib.sha256(public_key.encode()).hexdigest(),
        registry_proposal_before=None,
        registry_publish_before=None,
        publication_run=53155920976,
        asset_sha256={},
        prior_helper_acceptance_unresolved=True,
    )
    p["resource_bounds"].update(registry_copies=0, workflow_dispatches=0)
    p["operator_auth"].update(
        private_key=str(ROOT / "key/client"),
        public_key_sha256=p["public_key_sha256"],
        evidence_directory=str(ROOT / "native"),
    )
    for name, digest in p["source_members"].items():
        if hashlib.sha256((SOURCE / name).read_bytes()).hexdigest() != digest:
            raise ValueError("Frozen runtime module differs")
    reports = {}
    for role, program in [
        ("helper", "prepare_helper.py"),
        ("watch", "qualified_bootstrap.py"),
    ]:
        config = json.loads((PARENT / ("config-" + role + ".json")).read_text())
        config.update(prefix=prefix, state_bucket=prefix + "-state")
        config.update(
            bundle_base64=base64.b64encode((ROOT / "source-bundle.zip").read_bytes()).decode(),
            bundle_members=p["source_members"],
            bundle_sha256=p["source_bundle_sha256"],
        )
        save("config-" + role + ".json", config)
        files = {
            "/run/jarvis-copy-bootstrap/qualified_bootstrap.py": (
                ROOT / "qualified_bootstrap.py"
            ).read_bytes(),
            "/run/jarvis-copy-bootstrap/config.json": json.dumps(config, sort_keys=True).encode(),
        }
        if role == "helper":
            files["/run/jarvis-copy-bootstrap/prepare_helper.py"] = (ROOT / program).read_bytes()
        command = [
            "/usr/bin/python3",
            "/run/jarvis-copy-bootstrap/" + program,
            "/run/jarvis-copy-bootstrap/config.json",
        ]
        original = envelope(files, command)
        changed, manifest = compact(original)
        code = changed.split("<<'JARVIS_PAYLOAD'\n", 1)[1].rsplit("\nJARVIS_PAYLOAD\n", 1)[0]
        calls = [
            node
            for node in ast.walk(ast.parse(code))
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "_unpack"
        ]
        decoded = [_unpack(*(ast.literal_eval(arg) for arg in node.args)) for node in calls]
        if decoded != list(files.values()):
            raise ValueError("Fresh payload reconstruction differs")
        subprocess.run(["/bin/bash", "-n"], input=changed, text=True, check=True)
        p["startup_scripts"][role] = changed
        reports[role] = {
            "before_bytes": len(original.encode()),
            "after_bytes": len(changed.encode()),
            "embedded_files": manifest,
            "exact_bytes_and_commands_preserved": True,
        }
    for role, script in p["startup_scripts"].items():
        (ROOT / ("startup-" + role + ".sh")).write_text(script)
    p["tooling_directory"] = str(SOURCE)
    p["tooling_sha256"] = {
        name: hashlib.sha256((SOURCE / name).read_bytes()).hexdigest()
        for name in [
            "scripts/maintenance_operation_inventory.py",
            "scripts/maintenance_compact_bootstrap.py",
            "scripts/maintenance_helper_bootstrap.py",
            "scripts/maintenance_packet_assets.py",
            "scripts/maintenance_account_readiness.py",
            "scripts/qualify_maintenance_image_store.py",
        ]
    }
    policy.validate(p)
    save("plan-draft-private.json", p)
    save("COMPACT-VALIDATION.json", reports)
    save(
        "approval-template.json",
        {
            "owner": "joshuamyers22",
            "plan_sha256": "PENDING_FINAL_FREEZE",
            "review": "PENDING_PINNED_REVIEW",
            "phase_cap_USD": "5.00",
            "cumulative_cap_USD": "47.00",
            "original_changes_allowed": False,
            "production_deployment_allowed": False,
            **{
                flag: False
                for flag in [
                    "existing_publication_only",
                    "acknowledge_prior_unknown_acceptance",
                    "one_GCP_copy_phase",
                    "eight_VM_starts",
                    "four_native_authentications",
                    "one_key_registration",
                    "temporary_scoped_IAM",
                    "guest_packages_and_copy_boot",
                    "copy_data_and_configuration_writes",
                    "one_job_and_worker_SIGKILL",
                    "manual_delegation",
                    "shortened_out_of_window_notice",
                    "repository_reader_cleanup_exception",
                ]
            },
        },
    )
    print(
        json.dumps(
            {
                "fresh_prefix": prefix,
                "public_key_registered": False,
                "bootstrap_bytes": {r: v["after_bytes"] for r, v in reports.items()},
                "runtime_modules": len(p["source_members"]),
                "cloud_mutations": 0,
            }
        )
    )


if __name__ == "__main__":
    main()
