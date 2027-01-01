"""Read-only staged-manifest and cross-project IAM prerequisites before acquisition."""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import Request, build_opener

import manual_rpc as m

ROOT = Path(__file__).resolve().parent
REPO = "projects/qtr-jarvis-stage/locations/us-central1/repositories/research"
PERMISSIONS = {
    "artifactregistry.repositories.getIamPolicy",
    "artifactregistry.repositories.setIamPolicy",
    "artifactregistry.repositories.downloadArtifacts",
}


def check(p, image, project_policy, repository_policy, operator_permissions):
    summary = image.get("image_summary", {})
    if (
        summary.get("fully_qualified_digest") != p["image"]
        or summary.get("digest") != p["image"].rsplit("@", 1)[1]
    ):
        raise ValueError("Existing exact staged manifest must be read back before acquisition")
    member = "serviceAccount:" + p["managed_run_agent"]
    if not any(
        b["role"] == "roles/run.serviceAgent"
        and member in b.get("members", [])
        and not b.get("condition")
        for b in project_policy.get("bindings", [])
    ):
        raise ValueError("Existing production managed service-agent role required")
    preexisting = any(
        b["role"] == "roles/artifactregistry.reader"
        and member in b.get("members", [])
        and not b.get("condition")
        for b in repository_policy.get("bindings", [])
    )
    if preexisting != p["managed_run_agent_reader_preexisting"]:
        raise ValueError(
            "Managed reader baseline drift; never overwrite or remove preexisting access"
        )
    if set(operator_permissions.get("permissions", [])) != PERMISSIONS:
        raise ValueError(
            "Operator must have exact staging repository read/setIAM/download capability"
        )
    return {
        "observed_at": datetime.now(UTC).isoformat(),
        "manifest_exists": True,
        "immutable_reference_sha256": hashlib.sha256(p["image"].encode()).hexdigest(),
        "digest": summary["digest"],
        "managed_agent_sha256": hashlib.sha256(p["managed_run_agent"].encode()).hexdigest(),
        "managed_agent_role_confirmed": True,
        "managed_reader_preexisting": preexisting,
        "operator_exact_repository_permissions": True,
        "new_repository_grants_applied": False,
        "publication_or_promotion_performed": False,
        "runtime_or_pull_identity_qualified": False,
    }


def collect():
    p = m.P
    result = subprocess.run(
        [m.GCLOUD, "artifacts", "docker", "images", "describe", p["image"], "--format=json"],
        capture_output=True,
        text=True,
        timeout=45,
        check=False,
    )
    m.save(
        "registry-existence-readback-private.json",
        {
            "at": datetime.now(UTC).isoformat(),
            "reference": p["image"],
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        },
    )
    if result.returncode:
        raise ValueError("Registry prerequisite failed; no acquisition allowed")
    image = json.loads(result.stdout)
    production = m.read_policy("project")
    repository = m.read_policy("repository")
    token = subprocess.check_output(
        [m.GCLOUD, "auth", "print-access-token"], text=True, timeout=20
    ).strip()
    request = Request(
        "https://artifactregistry.googleapis.com/v1/" + REPO + ":testIamPermissions",
        data=json.dumps({"permissions": sorted(PERMISSIONS)}).encode(),
        method="POST",
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    )
    with build_opener(m.NoRedirect()).open(request, timeout=30) as response:
        permissions = json.load(response)
    value = check(p, image, production, repository, permissions)
    m.save(
        "registry-preflight-private.json",
        {
            "summary": value,
            "image": image,
            "production_policy": production,
            "repository_policy": repository,
            "operator_permissions": permissions,
        },
    )
    m.save("registry-preflight-result.json", value)
    return value


if __name__ == "__main__":
    print(json.dumps(collect()))
