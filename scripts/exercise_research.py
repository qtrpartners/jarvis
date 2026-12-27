"""Local synthetic notebook-to-container reproduction; never contacts market vendors."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import UTC, date, datetime
from pathlib import Path

from ctl.research import backends, service
from ctl.research.cli import build
from ctl.research.scaffold import initialize
from jobs.common.research.api import prepare, preview
from jobs.common.research.project import execute_notebooks, sha


def exercise(base_image: str, report: Path) -> None:
    from jobs.common.research.fixture import seed

    with tempfile.TemporaryDirectory(prefix="jarvis-research-exercise-") as temporary:
        directory = Path(temporary).resolve()
        project = directory / "project"
        initialize(project, "alpha", "alice")
        config = seed(directory / "fixture", "alpha", "alice")
        os.environ.update(config)
        execute_notebooks(project)
        expected = preview(project, date(2026, 12, 20), seed=17)
        tag = "jarvis-research-exercise:" + directory.name.rsplit("-", 1)[-1]
        build(project, base_image, tag)
        image = json.loads(backends.command(["docker", "image", "inspect", tag]))[0]["Id"]
        from jobs.common.profiles import ProfileIdentity

        metadata = json.loads((project / ".research/build.json").read_text())
        identity = (
            ProfileIdentity.model_validate(metadata["runtime_profile"])
            if metadata.get("runtime_profile")
            else None
        )
        request = prepare(
            project, date(2026, 12, 20), image_digest=image, seed=17, runtime_profile=identity
        )
        request_file = directory / "request.json"
        request_file.write_text(request.model_dump_json())
        receipt = directory / "submit.json"
        # This submitting process exits before the detached worker finishes.
        subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "import json,os,sys;from pathlib import Path;"
                    "from ctl.research.service import submit;"
                    "from jobs.common.research.models import ResearchRequest;"
                    "r=ResearchRequest.model_validate_json(Path(sys.argv[1]).read_text());"
                    "submit(r,r.image_reference,'local',dict(os.environ),Path(sys.argv[2]))"
                ),
                str(request_file),
                str(receipt),
            ],
            check=True,
            env=dict(os.environ),
            timeout=60,
        )
        containers = ["research-" + request.run_id]
        try:
            shutil.rmtree(project)
            receipt.unlink()  # Recover using only durable publication and the retained image.
            prefix = Path(config["RP_LOCAL_ROOT"]) / "artifacts/research" / request.run_id
            uri = str(prefix / "run-manifest.json")

            def wait(identifier: str) -> None:
                deadline = time.monotonic() + 120
                target = backends.Local(config)
                while time.monotonic() < deadline:
                    state = target.status(identifier)
                    if state == "succeeded":
                        return
                    if state in {"failed", "cancelled"}:
                        raise RuntimeError(target.logs(identifier))
                    time.sleep(0.5)
                raise RuntimeError("research fixture exceeded its deadline")

            wait(containers[0])
            _, original = service.from_manifest(uri)
            assert original.metrics == expected
            reproduced = service.reproduce(uri, "local", config, directory / "reproduction")
            containers.append(reproduced["identifier"])
            wait(containers[-1])
            replay = service.verify_result(reproduced)
            assert replay.metrics == original.metrics
            assert replay.inputs == original.inputs
            assert replay.runtime_hash == original.runtime_hash
            assert replay.code == original.code
            report.parent.mkdir(parents=True, exist_ok=True)
            report.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "qualified_at": datetime.now(UTC).isoformat(),
                        "scope": "local_synthetic_sqlite_detached_docker",
                        "base_image": base_image,
                        "project_image": image,
                        "code_commit": original.request.code_commit,
                        "code_tree_hash": original.request.code_tree_hash,
                        "dependency_lock_hash": original.request.dependency_lock_hash,
                        "runtime_hash": original.runtime_hash,
                        "inputs": [pin.model_dump(mode="json") for pin in original.inputs],
                        "metrics": original.metrics,
                        "result_sha256": original.outputs[0].sha256,
                        "manifest_sha256": sha(Path(uri).read_bytes()),
                        "reproduced_manifest_sha256": sha(
                            Path(reproduced["output_uri"] + "/run-manifest.json").read_bytes()
                        ),
                        "clean_notebook_executed": True,
                        "submitter_exited": True,
                        "workspace_and_receipt_removed": True,
                        "reproduction_metrics_and_runtime_equal": True,
                        "cloud_qualification": "pending",
                        "retention": (
                            "synthetic temporary databases and artifacts removed "
                            "after verification; local image retained"
                        ),
                    },
                    indent=2,
                )
                + "\n"
            )
        finally:
            for container in containers:
                backends.command(["docker", "rm", "--force", container])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-image", required=True)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    exercise(args.base_image, args.report)


if __name__ == "__main__":
    main()
