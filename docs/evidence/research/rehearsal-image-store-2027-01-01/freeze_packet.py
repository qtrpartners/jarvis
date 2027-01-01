"""Freeze the already generated packet; this cannot approve or start a phase."""

import hashlib
import json
import os
from pathlib import Path

import rehearsal_policy as policy

ROOT = Path(__file__).resolve().parent
SOURCE = Path("/Users/josh/Projects/jarvis-rehearsal-image-store-20270101")


def main():
    os.umask(0o077)
    p = json.loads((ROOT / "plan-draft-private.json").read_text())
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
    names = [
        "MANUAL-RUNBOOK.md",
        "prepare_candidate.py",
        "preflight_readonly.py",
        "freeze_packet.py",
        "rehearsal_policy.py",
        "operator_http.py",
        "operator_reads.py",
        "manual_step.py",
        "test_account_operator.py",
        "cleanup_observer.py",
        "export_runtime_traces.py",
        "test_corrected_operator.py",
        "test_rehearsal_preparation.py",
        "baseline-plan-private.json",
        "original-disk-metadata-private.json",
        "original-subnet-metadata-private.json",
        "original_guard.py",
        "readonly_originals.py",
        "qualified_bootstrap.py",
        "prepare_helper.py",
        "rpc_timeouts.py",
        "source-bundle.zip",
        "docker-packages.json",
        "postgres16-fixture-pin.json",
        "fixed-image-oci-summary.json",
        "retained-compose-bindings.json",
        "config-helper.json",
        "config-watch.json",
        "startup-helper.sh",
        "startup-watch.sh",
        "startup-control.sh",
        "startup-feed.sh",
        "startup-notebook.sh",
        "key/client.pub",
        "COMPACT-VALIDATION.json",
        "github-main-protection-request.json",
        "github-main-protection-readback.json",
        "CURRENT-PRICE.json",
        "NATIVE-IMAGE-STORE-RESULT.json",
        "NATIVE-IMAGE-STORE-CLEANUP.json",
        "NATIVE-IMAGE-STORE-QUALIFIED.json",
        "direct_prices.py",
    ]
    p["asset_sha256"] = {
        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names
    }
    policy.validate(p)
    policy.verify_assets(ROOT, p)
    with (ROOT / "plan-private.json").open("x") as stream:
        json.dump(p, stream, indent=2, sort_keys=True)
        stream.write("\n")
    plan_sha = policy.sha(p)
    a = json.loads((ROOT / "approval-template.json").read_text())
    a["plan_sha256"] = plan_sha
    (ROOT / "approval-template.json").write_text(json.dumps(a, indent=2, sort_keys=True) + "\n")
    result = {
        "plan_sha256": plan_sha,
        "assets": len(names),
        "runtime_modules": len(p["source_members"]),
        "tooling_files": len(p["tooling_sha256"]),
        "approved": False,
        "started": False,
        "phase_cap_USD": p["phase_cap_USD"],
        "cumulative_cap_USD": p["cumulative_cap_USD"],
    }
    (ROOT / "FROZEN.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
