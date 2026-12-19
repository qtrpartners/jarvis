"""Read-only end-to-end GitHub OIDC acceptance; never retain bearer tokens."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener


@dataclass(frozen=True)
class ProbeConfig:
    project: str
    region: str
    bucket: str
    provider: str
    service_account: str
    run_id: str
    commit: str
    actor: str

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> ProbeConfig:
        if (
            env.get("GITHUB_ACTIONS") != "true"
            or env.get("GITHUB_REPOSITORY") != "qtrpartners/jarvis"
            or env.get("GITHUB_REF") != "refs/heads/main"
            or env.get("GITHUB_EVENT_NAME") != "workflow_dispatch"
        ):
            raise ValueError("probe requires a manual trusted-main GitHub Actions run")
        project = env.get("GCP_STAGING_PROJECT_ID", "")
        region = env.get("GCP_STAGING_REGION", "")
        data_uri = env.get("GCP_STAGING_DATA_URI", "")
        provider = env.get("GCP_STAGING_WIF_PROVIDER", "")
        account = env.get("GCP_STAGING_INTEGRATION_SERVICE_ACCOUNT", "")
        if not re.fullmatch(r"[a-z][a-z0-9-]{4,24}-stage", project):
            raise ValueError("invalid staging project")
        if not re.fullmatch(r"[a-z]+-[a-z]+[0-9]+", region):
            raise ValueError("invalid staging region")
        if not re.fullmatch(r"gs://[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]", data_uri):
            raise ValueError("invalid staging data bucket")
        if not re.fullmatch(
            r"projects/[0-9]+/locations/global/workloadIdentityPools/"
            r"research-stage-github/providers/jarvis-stage",
            provider,
        ):
            raise ValueError("invalid staging federation provider")
        if account != f"research-stage-integration@{project}.iam.gserviceaccount.com":
            raise ValueError("unexpected integration identity")
        run_id = env.get("GITHUB_RUN_ID", "")
        commit = env.get("GITHUB_SHA", "")
        if not run_id.isdecimal() or not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise ValueError("invalid source/run identity")
        return cls(
            project,
            region,
            data_uri.removeprefix("gs://"),
            provider,
            account,
            run_id,
            commit,
            env.get("GITHUB_ACTOR", ""),
        )


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(
        self, req: Request, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


def read_json(url: str, token: str) -> tuple[int, dict]:
    request = Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with build_opener(NoRedirect()).open(request, timeout=30) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        # Error bodies may contain sensitive details. Retain only the HTTP status.
        status = error.code
        error.close()
        return status, {}


def run_probe(
    config: ProbeConfig,
    token: str,
    reader: Callable[[str, str], tuple[int, dict]] = read_json,
) -> dict:
    report: dict = {
        "schema_version": 1,
        "status": "fail",
        "checked_at": datetime.now(UTC).isoformat(),
        "repository": "qtrpartners/jarvis",
        "ref": "refs/heads/main",
        "environment": "staging",
        "commit": config.commit,
        "run_id": config.run_id,
        "actor": config.actor,
        "project_id": config.project,
        "provider": config.provider,
        "service_account": config.service_account,
        "checks": [],
    }
    if not token:
        report["error_code"] = "missing_access_token"
        return report
    project_number = config.provider.split("/")[1]
    root = f"https://storage.googleapis.com/storage/v1/b/{config.bucket}/o/"
    requests = [
        (
            "project_read",
            f"https://cloudresourcemanager.googleapis.com/v1/projects/{config.project}",
            200,
        ),
        (
            "image_repository_read",
            "https://artifactregistry.googleapis.com/v1/projects/"
            f"{config.project}/locations/{config.region}/repositories/research",
            200,
        ),
        (
            "permitted_missing_probe",
            root + quote(f"integration/staging_probe/oidc-{config.run_id}.json", safe=""),
            404,
        ),
        (
            "outside_prefix_denied",
            root + quote(f"oidc-denied-probe/{config.run_id}.json", safe=""),
            403,
        ),
    ]
    try:
        for name, url, expected in requests:
            status, body = reader(url, token)
            passed = status == expected
            if name == "project_read" and passed:
                passed = (
                    body.get("projectId") == config.project
                    and str(body.get("projectNumber")) == project_number
                )
            report["checks"].append(
                {
                    "name": name,
                    "expected_http_status": expected,
                    "http_status": status,
                    "passed": passed,
                }
            )
    except Exception:
        report["error_code"] = "cloud_request_failed"
        return report
    if all(check["passed"] for check in report["checks"]):
        report["status"] = "pass"
    else:
        report["error_code"] = "unexpected_cloud_access"
    return report


def main() -> None:
    config = ProbeConfig.from_env(os.environ)
    report = run_probe(config, os.environ.get("GCP_OIDC_ACCESS_TOKEN", ""))
    path = Path("evidence/staging-oidc.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n")
    print(f"OIDC sign-in acceptance: {report['status']}")
    if report["status"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
