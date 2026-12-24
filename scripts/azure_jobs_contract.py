"""Prepare a non-secret candidate contract from reviewed inventory and ARM snapshots.

This command makes no Azure calls and does not approve or enable the candidate.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from ctl.azure_jobs import AcceptedJob, AzureJobError, definition_fingerprint, execution_template
from ctl.research.service import persist
from jobs.common.analysis import AnalysisPolicy
from jobs.common.resources import AdmissionConfig


def read(path: Path) -> dict:
    raw = path.read_bytes()
    if len(raw) > 1_048_576:
        raise ValueError("contract input exceeds its bound")
    result = json.loads(raw)
    if not isinstance(result, dict):
        raise ValueError("contract input must be an object")
    return result


def candidate(inventory: dict, directory: Path) -> dict:
    jobs = {}
    if not 4 <= len(inventory["jobs"]) <= 7:
        raise ValueError("inventory requires three batch classes, a probe and optional research")
    for name, entry in inventory["jobs"].items():
        if name not in {
            "small",
            "medium",
            "large-memory",
            "probe",
            "research-small",
            "research-medium",
            "research-large-memory",
        }:
            raise ValueError("unknown inventory job")
        document = read(directory / (name + ".json"))
        accepted = AcceptedJob(
            environment=inventory["environment"],
            definition_sha256=definition_fingerprint(document),
            **entry,
        )
        if document["id"].lower() != accepted.resource_id.lower():
            raise AzureJobError("ARM snapshot does not belong to reviewed inventory")
        if accepted.kind in {"batch", "probe"}:
            args = (
                ["job", "staging_probe", "--date", "1970-01-01"]
                if accepted.kind == "batch"
                else [
                    "release-probe",
                    "--release-id",
                    "candidate-review",
                    "--expected-cloud",
                    "azure",
                ]
            )
            execution_template(document, accepted, args)
        else:
            # A full research request needs pinned live inputs. Validate the
            # static profiles here; start() still validates the entire definition
            # and actual request before any execution can be submitted.
            properties = document["properties"]
            if properties["configuration"].get("secrets"):
                raise ValueError("candidate must not embed Azure job secrets")
            (container,) = properties["template"]["containers"]
            if container["image"] != accepted.image:
                raise ValueError("research snapshot image differs from inventory")
            env = {row["name"]: row["value"] for row in container["env"]}
            if (
                env.get("RP_STORAGE_URI") != accepted.storage_uri
                or env.get("RP_SCRATCH_URI") != accepted.scratch_uri
            ):
                raise ValueError("research artifact placement differs from inventory")
            AnalysisPolicy.from_env(env)
            AdmissionConfig.from_env(env)
        jobs[name] = asdict(accepted)
    return {"schema_version": 1, "log_workspace_id": inventory["log_workspace_id"], "jobs": jobs}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--definitions", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = candidate(read(args.inventory), args.definitions)
        args.output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        args.output.touch(mode=0o600, exist_ok=False)
        persist(args.output, result)
    except Exception as error:
        raise SystemExit("AZURE_CONTRACT_CANDIDATE_FAILED:" + type(error).__name__) from None
    print(json.dumps({"candidate_written": True, "automatically_approved": False}))


if __name__ == "__main__":
    main()
