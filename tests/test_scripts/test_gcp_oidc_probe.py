"""Trust-context, authorization failure and credential-retention regressions."""

import json

import pytest

from scripts.gcp_oidc_probe import ProbeConfig, run_probe


def environment() -> dict[str, str]:
    return {
        "GITHUB_ACTIONS": "true",
        "GITHUB_REPOSITORY": "qtrpartners/jarvis",
        "GITHUB_REF": "refs/heads/main",
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "GITHUB_RUN_ID": "123",
        "GITHUB_SHA": "a" * 40,
        "GITHUB_ACTOR": "operator",
        "GCP_STAGING_PROJECT_ID": "jarvis-stage",
        "GCP_STAGING_REGION": "us-central1",
        "GCP_STAGING_DATA_URI": "gs://jarvis-stage-data",
        "GCP_STAGING_WIF_PROVIDER": (
            "projects/1234/locations/global/workloadIdentityPools/"
            "research-stage-github/providers/jarvis-stage"
        ),
        "GCP_STAGING_INTEGRATION_SERVICE_ACCOUNT": (
            "research-stage-integration@jarvis-stage.iam.gserviceaccount.com"
        ),
    }


def test_untrusted_context_and_identity_are_rejected_before_authentication() -> None:
    for key, value in (
        ("GITHUB_REF", "refs/heads/feature"),
        ("GITHUB_REPOSITORY", "outside/jarvis"),
        ("GITHUB_EVENT_NAME", "pull_request"),
        ("GCP_STAGING_PROJECT_ID", "jarvis-prod"),
        ("GCP_STAGING_INTEGRATION_SERVICE_ACCOUNT", "deployer@example.com"),
        ("GCP_STAGING_DATA_URI", "https://outside.example/bucket"),
    ):
        with pytest.raises(ValueError):
            ProbeConfig.from_env(environment() | {key: value})


def responses(outside_status: int = 403, project_number: str = "1234"):
    def read(url: str, token: str) -> tuple[int, dict]:
        assert token == "sensitive-token"
        if "cloudresourcemanager" in url:
            return 200, {"projectId": "jarvis-stage", "projectNumber": project_number}
        if "artifactregistry" in url:
            return 200, {"description": "private-metadata-must-not-be-retained"}
        if "integration%2Fstaging_probe%2F" in url:
            return 404, {"message": "private-error-details"}
        return outside_status, {}

    return read


def test_success_requires_real_api_reads_and_prefix_denial_without_retaining_tokens() -> None:
    config = ProbeConfig.from_env(environment())
    report = run_probe(config, "sensitive-token", responses())
    assert report["status"] == "pass"
    assert len(report["checks"]) == 4
    serialized = json.dumps(report)
    for private in (
        "sensitive-token",
        "private-metadata-must-not-be-retained",
        "private-error-details",
    ):
        assert private not in serialized


def test_unexpected_access_or_wrong_project_is_a_failed_acceptance() -> None:
    config = ProbeConfig.from_env(environment())
    assert run_probe(config, "sensitive-token", responses(200))["status"] == "fail"
    assert run_probe(config, "sensitive-token", responses(project_number="999"))["status"] == "fail"


def test_missing_credentials_and_network_errors_are_not_success_or_raw_evidence() -> None:
    config = ProbeConfig.from_env(environment())
    assert run_probe(config, "")["error_code"] == "missing_access_token"

    def broken(url: str, token: str) -> tuple[int, dict]:
        raise RuntimeError("private-response-or-token")

    report = run_probe(config, "sensitive-token", broken)
    assert report["status"] == "fail"
    assert report["error_code"] == "cloud_request_failed"
    assert "private-response-or-token" not in json.dumps(report)
