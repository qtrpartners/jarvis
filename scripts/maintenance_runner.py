"""Trusted entry point copied as scripts-only code beside the frozen runtime checkout."""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

# A scripts-only copy contains no ctl, jobs, configuration or dependency lock.
# Those imports and subprocesses resolve from the frozen working directory.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(1, str(Path.cwd()))

from scripts import gcp_promotion_deploy as deploy  # noqa: E402
from scripts import maintenance_promotion as promotion  # noqa: E402
from scripts import maintenance_publication as policy  # noqa: E402
from scripts import maintenance_staging as staging  # noqa: E402
from scripts import maintenance_subject as subject  # noqa: E402

VERSION_PROBE = """import importlib.metadata,json,pyarrow
value={name:importlib.metadata.version(name) for name in ['apache-airflow','pyarrow']}
value['arrow_cpp']=pyarrow.cpp_version
assert value=={'apache-airflow':'3.3.2','pyarrow':'26.0.1','arrow_cpp':'26.0.1'}
print(json.dumps(value,sort_keys=True))
"""


def legacy_batch_images(m: dict, *, before: bool = False) -> dict[str, str]:
    inventory = json.loads(
        deploy.output(
            deploy.cloud(
                "run",
                "jobs",
                "list",
                f"--region={deploy.REGION}",
                "--format=json(metadata.name)",
            )
        )
    )
    policy.require(
        [v.get("metadata", {}).get("name") for v in inventory] == ["research-job"],
        "Legacy production job inventory changed; review the new scope",
    )
    job = json.loads(
        deploy.output(
            deploy.cloud(
                "run",
                "jobs",
                "describe",
                "research-job",
                f"--region={deploy.REGION}",
                "--format=json",
            )
        )
    )
    image = job["spec"]["template"]["spec"]["template"]["spec"]["containers"][0]["image"]
    digest = m["expected_current_digest"] if before else m["image"]["digest"]
    policy.require(
        image.startswith(promotion.normal.TARGET_IMAGE + ":") and image.endswith("@" + digest),
        "Legacy batch image differs from reviewed state",
    )
    return {"medium": image}


def runtime_command(reference: str) -> str:
    policy.require(
        reference == f"{promotion.normal.TARGET_IMAGE}:{promotion.TAG}@{promotion.recovery.DIGEST}",
        "Unexpected production runtime probe subject",
    )
    script = """import subprocess,json,sys
reference=sys.argv[1];probe=sys.argv[2]
ids=subprocess.check_output(['docker','ps','-q'],text=True,timeout=15).split()
assert len(ids)<=64,'container inventory exceeds readback budget'
results=[]
for identifier in ids:
 image=subprocess.check_output(['docker','inspect','--format','{{.Config.Image}}',identifier],
     text=True,timeout=15).strip()
 if image!=reference:continue
 value=subprocess.check_output(['docker','exec',identifier,'python','-c',probe],
     text=True,timeout=60)
 results.append(json.loads(value))
assert results,'no running container matches the reviewed immutable image'
print(json.dumps({'image_reference':reference,'runtime_versions':results},sort_keys=True))
"""
    return shlex.join(["sudo", "python3", "-c", script, reference, VERSION_PROBE])


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "ssh":
        raise SystemExit(subprocess.run(deploy.ssh_command(sys.argv[2:])).returncode)
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    check = sub.add_parser("check-source")
    check.add_argument("--source", type=Path, default=Path.cwd())
    finish = sub.add_parser("finalize")
    finish.add_argument("--mode", choices=["integration", "recovery"], required=True)
    finish.add_argument("--evidence-dir", type=Path, required=True)
    for name in ["deploy", "cleanup"]:
        command = sub.add_parser(name)
        command.add_argument("--manifest", type=Path, required=True)
        command.add_argument("--evidence-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "cleanup":
        # Cleanup must survive source/runtime/CI drift after a partial operation.
        deploy.cleanup(args.evidence_dir)
    elif args.action == "check-source":
        staging.check_source(args.source)
        print(json.dumps(staging.check_runtime()))
    elif args.action == "finalize":
        staging.finalize(args.mode, args.evidence_dir)
    else:
        staging.check_source(Path.cwd())
        staging.check_runtime()
        subject.guard("maintenance-production-promotion", "production")
        m = json.loads(args.manifest.read_text())
        promotion.validate_manifest(m)
        policy.require(
            m["execution_lease"] == os.environ.get("MAINTENANCE_LEASE_REVIEW"),
            "Production lease differs from the exact reviewed manifest",
        )
        legacy_batch_images(m, before=True)
        deploy.deploy(
            args.manifest,
            args.evidence_dir,
            manifest_validator=promotion.validate_manifest,
            ssh_entrypoint=Path(__file__).resolve(),
            batch_validator=legacy_batch_images,
        )
        reference = f"{promotion.normal.TARGET_IMAGE}:{promotion.TAG}@{promotion.recovery.DIGEST}"
        readback = {}
        for role in deploy.ROLES:
            value = json.loads(deploy.ssh(role, runtime_command(reference)))
            policy.require(
                value.get("image_reference") == reference
                and isinstance(value.get("runtime_versions"), list)
                and bool(value["runtime_versions"])
                and all(
                    v == {**staging.RUNTIME, "arrow_cpp": "26.0.1"}
                    for v in value["runtime_versions"]
                ),
                "Deployed runtime versions differ from the reviewed maintenance baseline",
            )
            readback[role] = value
        result = {
            "schema_version": 1,
            "kind": "pyarrow-maintenance-deployment",
            "result": "pass",
            "workflow_commit": os.environ["GITHUB_SHA"],
            "run": os.environ["GITHUB_RUN_ID"],
            "source_commit": policy.SOURCE,
            "configuration_commit": policy.SOURCE,
            "verification_run": subject.VERIFICATION_RUN,
            "manifest_sha256": policy.sha(args.manifest),
            "deployment_sha256": policy.sha(args.evidence_dir / "deployment.json"),
            "runtime_readback": readback,
        }
        (args.evidence_dir / "maintenance-deployment.json").write_text(
            json.dumps(result, indent=2) + "\n"
        )


if __name__ == "__main__":
    main()
