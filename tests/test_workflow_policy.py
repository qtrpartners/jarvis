"""Repository policy tests for GitHub Actions privilege boundaries."""

import re
import tomllib
from pathlib import Path

WORKFLOWS = Path(".github/workflows")
AUTOMATION_CONTRACT = Path("config/automation.toml")
GITHUB_APPS_CONTRACT = Path("config/github-apps.toml")
ACTION_REFERENCE = re.compile(r"^[ \t]*(?:-[ \t]+)?uses:[ \t]+([^\s#]+)", re.MULTILINE)
PINNED_ACTION = re.compile(r"^[^@]+@[0-9a-f]{40}$")
PULL_REQUEST_TRIGGER = re.compile(r"^[ \t]*pull_request(?:_target)?:", re.MULTILINE)


def workflow(name: str) -> str:
    return (WORKFLOWS / name).read_text()


def workflow_paths() -> list[Path]:
    return sorted([*WORKFLOWS.glob("*.yml"), *WORKFLOWS.glob("*.yaml")])


def test_pull_request_workflows_are_read_only_and_credential_free() -> None:
    pull_request_workflows = [
        path for path in workflow_paths() if PULL_REQUEST_TRIGGER.search(path.read_text())
    ]
    assert pull_request_workflows

    forbidden = (
        "id-token: write",
        "environment:",
        "${{ secrets.",
        "google-github-actions/auth@",
        "aws-actions/configure-aws-credentials@",
        "azure/login@",
        "docker/login-action@",
        "docker login",
        "docker push",
        "gcloud auth",
        "aws ecr",
        "az acr",
        "push: true",
    )
    for path in pull_request_workflows:
        source = path.read_text()
        assert "permissions:\n  contents: read" in source, path
        assert "pull_request_target:" not in source, path
        assert not re.search(r"^[ \t]+[a-z-]+:[ \t]+write[ \t]*$", source, re.MULTILINE), path
        assert not re.search(r"\$\{\{[ \t]*secrets\.", source), path
        for marker in forbidden:
            assert marker not in source, f"{path} grants pull requests access to {marker!r}"


def test_release_requires_successful_main_ci_from_this_repository() -> None:
    source = workflow("staging-publication.yml")

    for required in (
        "workflow_dispatch:",
        "github.ref == 'refs/heads/main'",
        "github.repository == 'qtrpartners/jarvis'",
        "actions/workflows/ci.yml/runs?branch=main&event=push&head_sha=$RELEASE_SHA",
        'r["head_sha"] == os.environ["RELEASE_SHA"]',
        'r["conclusion"] == "success"',
        "ref: ${{ github.sha }}",
        "persist-credentials: false",
        "environment: staging",
        "id-token: write",
    ):
        assert required in source

    assert "pull_request:" not in source
    assert "workflow_run:" not in source
    assert "${{ secrets." not in source


def test_centralized_validation_is_immutable_and_least_privilege() -> None:
    contract = tomllib.loads(AUTOMATION_CONTRACT.read_text())["validation"]
    revision = contract["revision"]
    reference = f"{contract['repository']}/{contract['workflow']}@{revision}"
    source = workflow("ci.yml")

    assert re.fullmatch(r"[0-9a-f]{40}", revision)
    assert reference in source
    assert contract["allowed_callers"] == ["qtrpartners/jarvis"]
    assert contract["token_permissions"] == ["contents:read"]
    assert contract["cloud_permissions"] is False
    assert contract["accepts_secrets"] is False
    assert "permissions:\n  contents: read" in source
    assert "@main" not in source


def test_release_cache_is_not_a_pull_request_cache() -> None:
    assert "scope=staging-publication-gcp" in workflow("staging-publication.yml")


def test_release_builds_tests_and_attests_one_gcp_digest() -> None:
    source = workflow("staging-publication.yml")

    for required in (
        "CLOUD=gcp",
        "id: build",
        "steps.build.outputs.digest",
        'docker pull "$IMAGE@$DIGEST"',
        'scripts/smoke-image.sh "$IMAGE@$DIGEST" gcp',
        "evidence/sbom.spdx.json",
        "evidence/trivy.json",
        "cosign sign --yes",
        "--certificate-identity",
        "actions/attest-build-provenance@4d101475d8b20a2381f78447822ac1eab6504dd8",
        "push-to-registry: true",
        "scripts/release_evidence.py",
        "evidence/release.json",
        "retention-days: 90",
        "attestations: write",
        "id-token: write",
    ):
        assert required in source

    assert "matrix:" not in source
    assert "CLOUD=aws" not in source
    assert "CLOUD=azure" not in source
    assert "steps.image.outputs.image != ''" not in source
    assert source.count("docker/build-push-action@") == 1


def test_aws_publication_has_its_own_protected_identity_and_digest_evidence() -> None:
    source = workflow("aws-staging-publication.yml")
    for required in (
        "workflow_dispatch:",
        "github.ref == 'refs/heads/main'",
        "github.repository == 'qtrpartners/jarvis'",
        "environment: aws-staging",
        "actions/workflows/ci.yml/runs?branch=main&event=push&head_sha=$RELEASE_SHA",
        'r["head_sha"] == os.environ["RELEASE_SHA"]',
        'r["conclusion"] == "success"',
        "persist-credentials: false",
        "role-to-assume: ${{ vars.AWS_STAGING_PUBLISH_ROLE }}",
        "allowed-account-ids: ${{ vars.AWS_STAGING_ACCOUNT_ID }}",
        '"$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/jarvis-stage/base"',
        '"arn:aws:iam::$AWS_ACCOUNT_ID:role/jarvis/stage/jarvis-stage-publisher"',
        "role-duration-seconds: 3600",
        "platforms: linux/amd64",
        "CLOUD=aws",
        "scope=staging-publication-aws",
        'scripts/smoke-image.sh "$IMAGE@$DIGEST" aws',
        "cosign sign --yes",
        "--certificate-identity",
        "push-to-registry: true",
        "--cloud aws",
        "--workflow .github/workflows/aws-staging-publication.yml",
        'docker logout "$REGISTRY"',
        "name: aws-release-",
    ):
        assert required in source
    for forbidden in ("pull_request:", "workflow_run:", "${{ secrets.", "CLOUD=gcp"):
        assert forbidden not in source
    assert source.count("docker/build-push-action@") == 1


def test_staging_integration_consumes_release_evidence_without_rebuilding() -> None:
    source = workflow("staging-integration.yml")

    for required in (
        "workflow_run:",
        'workflows: ["staging publication"]',
        "workflow_run.conclusion == 'success'",
        "workflow_run.head_repository.full_name == github.repository",
        "workflow_dispatch:",
        "environment: staging",
        "actions: read",
        "id-token: write",
        "gh run download",
        "scripts/gcp_staging_integration.py resolve-release",
        "ref: ${{ steps.release.outputs.release_commit }}",
        "persist-credentials: false",
        "steps.release.outputs.image_reference",
        "cosign verify",
        'python "$STAGING_HARNESS" run',
        'cp scripts/gcp_staging_integration.py "$STAGING_HARNESS"',
        "staging-evidence/harness-commit.txt",
        "retention-days: 90",
    ):
        assert required in source

    for forbidden in (
        "docker/build-push-action@",
        "docker build",
        "docker push",
        "push: true",
        "${{ secrets.",
    ):
        assert forbidden not in source

    assert source.count("environment: staging") == 1


def test_production_requires_review_and_protected_oidc_without_rebuilding() -> None:
    assert not (WORKFLOWS / "release.yml").exists()
    source = workflow("production-promotion.yml")
    resolver, deployer = source.split("\n  promote:", 1)
    for required in (
        "workflow_dispatch:",
        "environment: github-app-audit",
        "gcp_promotion reviewed",
        "permission-contents: read",
        "permission-pull-requests: read",
        "Exact main commit must pass CI",
    ):
        assert required in resolver
    assert "id-token: write" not in resolver
    for required in (
        "needs: resolve",
        "environment: production",
        "id-token: write",
        "gcrane cp",
        "--source-digest",
        "cosign verify",
        "gcp_promotion_deploy deploy",
        "gcp_promotion_deploy cleanup",
        "retention-days: 90",
    ):
        assert required in deployer
    for forbidden in (
        "${{ secrets.",
        "GITHUB_APP_TOKEN",
        "create-github-app-token",
        "docker/build-push-action",
        "docker build ",
        "push: true",
    ):
        assert forbidden not in deployer
    proposal = workflow("production-proposal.yml")
    assert "environment: github-app-audit" in proposal
    assert "id-token: write" not in proposal
    assert "permission-pull-requests: write" in proposal
    assert "environment: production" not in proposal


def test_all_third_party_actions_are_immutable_pins() -> None:
    references = {path: ACTION_REFERENCE.findall(path.read_text()) for path in workflow_paths()}
    assert references
    for path, actions in references.items():
        for action in actions:
            assert action.startswith("./") or PINNED_ACTION.fullmatch(action), (
                f"{path}: action is not SHA-pinned: {action}"
            )


def test_github_app_audit_uses_separate_protected_credentials() -> None:
    contract = tomllib.loads(GITHUB_APPS_CONTRACT.read_text())
    source = workflow("github-app-boundary.yml")

    assert "workflow_dispatch:" in source
    assert "schedule:" in source
    assert source.count("environment: github-app-audit") == 2
    assert "id-token: write" not in source
    assert "persist-credentials: false" in source
    assert "permission-contents: read" in source
    assert "permission-contents: write" in source
    assert source.count("permission-metadata: read") == 2
    assert "permission-pull-requests: write" in source

    for principal in ("ci_reader", "release_bot"):
        app = contract["apps"][principal]
        assert f"vars.{app['app_id_variable']}" in source
        assert f"secrets.{app['private_key_secret']}" in source
        assert f"--principal {principal}" in source

    assert "actions/create-github-app-token@64ab729a6294000f5aa4a4bc0b73d1f32bc45510" in source
