"""Prepare and validate the one reviewed production PyArrow maintenance subject.

Normal publication remains main-only. This separate contract records the trusted
main builder and the exact legacy application source independently. Cryptographic
verification is delegated to the pinned cosign CLI.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import tomllib
from pathlib import Path

REPOSITORY = "qtrpartners/jarvis"
REPOSITORY_ID = 1345495849
OWNER = "joshuamyers22"
SOURCE = "b36741c9100ec5fb2f7cc23d29caa75add1e18da"
SOURCE_TREE = "55a9961ae1444d92b07d6fc8c0d3227e64458ae8"
BASE = "dfdfd15aeae0051a100572bd87f5fec6b5ecdb1b"
BASE_IMAGE = "sha256:2d9ab91a4882a3d91fd3b9ccee5a93135524edb031d72d19df916a1210068ee3"
SOURCE_PR = 164
SOURCE_BRANCH = "maintenance/production-dfdfd15"
WORKFLOW = ".github/workflows/maintenance-publication.yml"
IDENTITY = f"https://github.com/{REPOSITORY}/{WORKFLOW}@refs/heads/main"
PREDICATE_TYPE = "https://slsa.dev/provenance/v1"
BUILD_TYPE = f"https://github.com/{REPOSITORY}/maintenance-pyarrow/v1"
IMAGE = "us-central1-docker.pkg.dev/qtr-jarvis-stage/research/base"
COMMIT = re.compile(r"^[0-9a-f]{40}$")
DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")
EXPECTED_CHECKS = {
    "centralized validation / " + name
    for name in (
        "authorize caller",
        "lint-and-test",
        "terraform",
        "host-image-template",
        "security",
        "image-test (gcp)",
        "image-test (aws)",
        "image-test (azure)",
    )
}
ALLOWED_FILES = {
    "pyproject.toml",
    "uv.lock",
    "scripts/check-pyarrow-runtime.py",
    "scripts/smoke-image.sh",
    "docs/pyarrow-production-backport-2026-12-30.md",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def capture(*arguments):
    return subprocess.check_output(list(arguments), text=True).strip()


def api(path):
    return json.loads(capture("gh", "api", path))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_source(root):
    def git(*arguments):
        return capture("git", "-C", str(root), *arguments)

    require(git("rev-parse", "HEAD") == SOURCE, "Unapproved maintenance source")
    require(git("rev-parse", "HEAD^{tree}") == SOURCE_TREE, "Maintenance source tree changed")
    require(not git("status", "--porcelain"), "Maintenance source is dirty")
    changed = set(git("diff", "--name-only", BASE, SOURCE).splitlines())
    require(changed == ALLOWED_FILES, "Maintenance diff exceeds its approved scope")
    before = tomllib.loads(git("show", BASE + ":uv.lock"))
    after = tomllib.loads((root / "uv.lock").read_text())
    for lock in (before, after):
        arrow = [p for p in lock["package"] if p["name"] == "pyarrow"]
        require(len(arrow) == 1, "Ambiguous Arrow lock identity")
    require(
        next(p for p in before["package"] if p["name"] == "pyarrow")["version"] == "25.0.1",
        "Unexpected deployed Arrow baseline",
    )
    require(
        next(p for p in after["package"] if p["name"] == "pyarrow")["version"] == "26.0.1",
        "Maintenance Arrow is not the reviewed patched version",
    )
    for lock in (before, after):
        lock["package"] = [p for p in lock["package"] if p["name"] != "pyarrow"]
    for package in before["package"]:
        if package["name"] == "research-platform":
            for item in package.get("metadata", {}).get("requires-dist", []):
                if item["name"] == "pyarrow":
                    require(item["specifier"] == ">=16.0", "Unexpected baseline requirement")
                    item["specifier"] = ">=26.0.1"
    require(before == after, "Unrelated locked dependency or metadata changed")
    return {
        "commit": SOURCE,
        "repository": REPOSITORY,
        "ref": "refs/pull/164/head",
        "tree": SOURCE_TREE,
        "base": BASE,
        "base_image": BASE_IMAGE,
        "lock_sha256": sha(root / "uv.lock"),
        "dockerfile_sha256": sha(root / "docker/Dockerfile"),
    }


def validate_gate(context, pull, checks, environment, main_runs):
    require(
        context.get("repository") == REPOSITORY
        and context.get("ref") == "refs/heads/main"
        and context.get("event") == "workflow_dispatch"
        and context.get("workflow_ref") == f"{REPOSITORY}/{WORKFLOW}@refs/heads/main"
        and bool(COMMIT.fullmatch(context.get("builder_commit", ""))),
        "Maintenance publication requires the trusted main dispatcher",
    )
    require(
        pull.get("number") == SOURCE_PR
        and pull.get("merged") is True
        and pull.get("merged_by", {}).get("login") == OWNER
        and pull.get("head", {}).get("sha") == SOURCE
        and pull.get("head", {}).get("repo", {}).get("id") == REPOSITORY_ID
        and pull.get("base", {}).get("ref") == SOURCE_BRANCH
        and pull.get("base", {}).get("repo", {}).get("id") == REPOSITORY_ID,
        "Exact maintenance PR must be merged by the named owner",
    )
    require(
        {c.get("name") for c in checks} == EXPECTED_CHECKS
        and all(
            c.get("status") == "COMPLETED" and c.get("conclusion") == "SUCCESS" for c in checks
        ),
        "All eight exact-source maintenance checks must pass",
    )
    owners = {
        r.get("reviewer", {}).get("login")
        for rule in environment.get("protection_rules", [])
        if rule.get("type") == "required_reviewers"
        for r in rule.get("reviewers", [])
    }
    require(
        environment.get("name") == "staging"
        and OWNER in owners
        and environment.get("can_admins_bypass") is False,
        "Staging must retain named review without administrator bypass",
    )
    require(
        any(
            r.get("head_sha") == context["builder_commit"]
            and r.get("head_branch") == "main"
            and r.get("event") == "push"
            and r.get("status") == "completed"
            and r.get("conclusion") == "success"
            for r in main_runs
        ),
        "The exact trusted main builder must pass CI",
    )


def predicate(record, image, digest):
    require(image == IMAGE and bool(DIGEST.fullmatch(digest)), "Invalid maintenance image subject")
    return {
        "buildDefinition": {
            "buildType": BUILD_TYPE,
            "externalParameters": {
                "source_pr": SOURCE_PR,
                "source_commit": SOURCE,
                "source_tree": SOURCE_TREE,
                "base_commit": BASE,
                "base_image": BASE_IMAGE,
                "lock_sha256": record["lock_sha256"],
            },
            "resolvedDependencies": [
                {"uri": f"git+https://github.com/{REPOSITORY}", "digest": {"gitCommit": SOURCE}},
                {
                    "uri": f"git+https://github.com/{REPOSITORY}",
                    "digest": {"gitCommit": record["builder_commit"]},
                },
            ],
        },
        "runDetails": {
            "builder": {"id": IDENTITY},
            "metadata": {"invocationId": record["invocation"]},
        },
    }


def validate_verified_attestation(rows, expected, image, digest):
    # Input must come from a successful pinned cosign verify-attestation command;
    # this parser does not authenticate an artifact's self-reported JSON.
    require(isinstance(rows, list) and bool(rows), "Verified provenance is missing")
    matches = 0
    for row in rows:
        try:
            statement = json.loads(base64.b64decode(row["payload"], validate=True))
        except (KeyError, TypeError, ValueError):
            continue
        if not isinstance(statement, dict):
            continue
        if (
            statement.get("_type")
            in {"https://in-toto.io/Statement/v1", "https://in-toto.io/Statement/v0.1"}
            and statement.get("predicateType") == PREDICATE_TYPE
            and statement.get("subject")
            == [{"name": image, "digest": {"sha256": digest.removeprefix("sha256:")}}]
            and statement.get("predicate") == expected
        ):
            matches += 1
    require(matches == 1, "Verified provenance does not uniquely match source, builder and image")


def validate_runtime_evidence(evidence):
    from scripts.release_evidence import _validate_scan

    _validate_scan(json.loads((evidence / "trivy.json").read_text()))
    require(
        "all Jarvis roles passed for gcp" in (evidence / "smoke.log").read_text().splitlines(),
        "Legacy role smoke gate did not pass",
    )
    arrow = json.loads((evidence / "arrow-runtime.json").read_text())
    require(
        arrow.get("pyarrow") == arrow.get("arrow_cpp") == "26.0.1"
        and all(
            arrow.get(k) is True
            for k in (
                "synthetic_brotli_parquet_round_trip",
                "pandas_read_compatible",
                "polars_read_compatible",
            )
        ),
        "Arrow compatibility failed",
    )
    runtime = json.loads((evidence / "runtime-versions.json").read_text())
    require(
        runtime == {"apache-airflow": "3.3.2", "pyarrow": "26.0.1"},
        "Production dependency baseline changed",
    )
    sbom = json.loads((evidence / "sbom.spdx.json").read_text())
    packages = {p.get("name", "").lower(): p.get("versionInfo") for p in sbom.get("packages", [])}
    require(
        packages.get("pyarrow") == "26.0.1" and packages.get("apache-airflow") == "3.3.2",
        "Scanned SBOM differs from the approved runtime",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["preflight", "predicate", "evidence"])
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--image", default=IMAGE)
    parser.add_argument("--digest")
    args = parser.parse_args()
    args.evidence.mkdir(parents=True, exist_ok=True)
    record_path = args.evidence / "maintenance-source.json"
    if args.action == "preflight":
        record = validate_source(args.source)
        context = {
            "repository": os.environ.get("GITHUB_REPOSITORY"),
            "ref": os.environ.get("GITHUB_REF"),
            "event": os.environ.get("GITHUB_EVENT_NAME"),
            "workflow_ref": os.environ.get("GITHUB_WORKFLOW_REF"),
            "builder_commit": os.environ.get("GITHUB_SHA"),
        }
        require(os.environ.get("MAINTENANCE_SOURCE") == SOURCE, "Dispatcher source is not frozen")
        pull = api(f"repos/{REPOSITORY}/pulls/{SOURCE_PR}")
        rollup = json.loads(
            capture(
                "gh",
                "pr",
                "view",
                str(SOURCE_PR),
                "--repo",
                REPOSITORY,
                "--json",
                "headRefOid,statusCheckRollup",
            )
        )
        require(rollup["headRefOid"] == SOURCE, "Source check head changed")
        environment = api(f"repos/{REPOSITORY}/environments/staging")
        runs = api(
            f"repos/{REPOSITORY}/actions/workflows/ci.yml/runs?branch=main&event=push&head_sha="
            + str(context["builder_commit"])
        )["workflow_runs"]
        validate_gate(context, pull, rollup["statusCheckRollup"], environment, runs)
        record["builder_commit"] = context["builder_commit"]
        record["builder_context"] = context
        record["invocation"] = (
            f"https://github.com/{REPOSITORY}/actions/runs/"
            + os.environ["GITHUB_RUN_ID"]
            + "/attempts/"
            + os.environ["GITHUB_RUN_ATTEMPT"]
        )
        record_path.write_text(json.dumps(record, indent=2) + "\n")
        return
    record = json.loads(record_path.read_text())
    require(
        validate_source(args.source)["lock_sha256"] == record["lock_sha256"],
        "Maintenance source drifted after approval",
    )
    actual = validate_source(args.source)
    require(all(record.get(k) == v for k, v in actual.items()), "Source record was relabelled")
    require(record["builder_commit"] == os.environ.get("GITHUB_SHA"), "Builder record drifted")
    expected = predicate(record, args.image, args.digest or "")
    if args.action == "predicate":
        (args.evidence / "provenance-predicate.json").write_text(
            json.dumps(expected, indent=2) + "\n"
        )
        return
    validate_runtime_evidence(args.evidence)
    raw = (args.evidence / "verified-provenance.json").read_text()
    try:
        rows = json.loads(raw)
    except ValueError:
        rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    if isinstance(rows, dict):
        rows = [rows]
    validate_verified_attestation(rows, expected, args.image, args.digest)
    required = [
        "maintenance-source.json",
        "smoke.log",
        "arrow-runtime.json",
        "runtime-versions.json",
        "sbom.spdx.json",
        "trivy.json",
        "signature-verification.json",
        "provenance.sigstore.json",
        "provenance-predicate.json",
        "verified-provenance.json",
        "bundle-verification.json",
    ]
    artifacts = {}
    for name in required:
        path = args.evidence / name
        require(
            path.is_file() and not path.is_symlink() and path.stat().st_size > 0,
            "Maintenance evidence is missing or unsafe",
        )
        artifacts[name] = {"sha256": sha(path), "bytes": path.stat().st_size}
    result = {
        "schema_version": 2,
        "kind": "production-pyarrow-maintenance",
        "result": "pass",
        "source": record,
        "builder": {"commit": record["builder_commit"], "identity": IDENTITY},
        "image": {
            "name": args.image,
            "digest": args.digest,
            "reference": args.image + "@" + args.digest,
        },
        "artifacts": artifacts,
        "runtime_contract": "production-dfdfd15-airflow3.3",
        "deployed": False,
        "provenance_transport": "retained Sigstore bundle",
    }
    (args.evidence / "maintenance-release.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
