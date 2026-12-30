"""Maintenance authority binds one source, protected main builder and image."""

from __future__ import annotations

import base64
import copy
import json

import pytest

from scripts import maintenance_publication as module


def gate():
    context = {
        "repository": module.REPOSITORY,
        "ref": "refs/heads/main",
        "event": "workflow_dispatch",
        "workflow_ref": f"{module.REPOSITORY}/{module.WORKFLOW}@refs/heads/main",
        "builder_commit": "a" * 40,
    }
    pull = {
        "number": module.SOURCE_PR,
        "merged": True,
        "merged_by": {"login": module.OWNER},
        "head": {"sha": module.SOURCE, "repo": {"id": module.REPOSITORY_ID}},
        "base": {"ref": module.SOURCE_BRANCH, "repo": {"id": module.REPOSITORY_ID}},
    }
    checks = [
        {"name": name, "status": "COMPLETED", "conclusion": "SUCCESS"}
        for name in module.EXPECTED_CHECKS
    ]
    environment = {
        "name": "staging",
        "can_admins_bypass": False,
        "protection_rules": [
            {"type": "required_reviewers", "reviewers": [{"reviewer": {"login": module.OWNER}}]}
        ],
    }
    runs = [
        {
            "head_sha": "a" * 40,
            "head_branch": "main",
            "event": "push",
            "status": "completed",
            "conclusion": "success",
        }
    ]
    return context, pull, checks, environment, runs


def test_complete_maintenance_gate_accepts_its_exact_reviewed_subject():
    module.validate_gate(*gate())


@pytest.mark.parametrize(
    "field,value",
    [
        ("repository", "foreign/repo"),
        ("ref", "refs/heads/work"),
        ("event", "pull_request"),
        ("builder_commit", "short"),
        ("workflow_ref", "untrusted/workflow"),
    ],
)
def test_other_callers_do_not_gain_staging_authority(field, value):
    args = gate()
    args[0][field] = value
    with pytest.raises(ValueError, match="trusted main"):
        module.validate_gate(*args)


@pytest.mark.parametrize("change", ["unmerged", "other_owner", "other_head", "fork", "other_base"])
def test_unapproved_or_foreign_source_is_rejected(change):
    args = gate()
    pull = args[1]
    if change == "unmerged":
        pull["merged"] = False
    elif change == "other_owner":
        pull["merged_by"]["login"] = "other"
    elif change == "other_head":
        pull["head"]["sha"] = "b" * 40
    elif change == "fork":
        pull["head"]["repo"]["id"] = 1
    else:
        pull["base"]["ref"] = "main"
    with pytest.raises(ValueError, match="Exact maintenance PR"):
        module.validate_gate(*args)


@pytest.mark.parametrize(
    "change", ["missing", "failure", "pending", "unprotected", "bypass", "old_ci"]
)
def test_incomplete_checks_or_review_never_reach_publication(change):
    args = gate()
    if change == "missing":
        args[2].pop()
    elif change == "failure":
        args[2][0]["conclusion"] = "FAILURE"
    elif change == "pending":
        args[2][0]["status"] = "IN_PROGRESS"
    elif change == "unprotected":
        args[3]["protection_rules"] = []
    elif change == "bypass":
        args[3]["can_admins_bypass"] = True
    else:
        args[4][0]["head_sha"] = "c" * 40
    with pytest.raises(ValueError):
        module.validate_gate(*args)


def statement():
    record = {
        "commit": module.SOURCE,
        "tree": module.SOURCE_TREE,
        "builder_commit": "a" * 40,
        "lock_sha256": "b" * 64,
        "invocation": f"https://github.com/{module.REPOSITORY}/actions/runs/123/attempts/1",
    }
    digest = "sha256:" + "d" * 64
    expected = module.predicate(record, module.IMAGE, digest)
    payload = {
        "_type": "https://in-toto.io/Statement/v1",
        "predicateType": module.PREDICATE_TYPE,
        "subject": [{"name": module.IMAGE, "digest": {"sha256": "d" * 64}}],
        "predicate": copy.deepcopy(expected),
    }
    return digest, expected, payload


def verified_row(payload):
    return {"payload": base64.b64encode(json.dumps(payload).encode()).decode()}


@pytest.mark.parametrize("version", ["v0.1", "v1"])
def test_supported_in_toto_envelopes_keep_the_same_strict_subject(version):
    digest, expected, payload = statement()
    payload["_type"] = "https://in-toto.io/Statement/" + version
    module.validate_verified_attestation([verified_row(payload)], expected, module.IMAGE, digest)


@pytest.mark.parametrize(
    "change", ["image", "digest", "source", "builder", "invocation", "type", "duplicate"]
)
def test_verified_provenance_cannot_be_relabelled(change):
    digest, expected, payload = statement()
    if change == "image":
        payload["subject"][0]["name"] = "foreign/image"
    elif change == "digest":
        payload["subject"][0]["digest"]["sha256"] = "e" * 64
    elif change == "source":
        payload["predicate"]["buildDefinition"]["externalParameters"]["source_commit"] = "f" * 40
    elif change == "builder":
        payload["predicate"]["runDetails"]["builder"]["id"] = "foreign/builder"
    elif change == "invocation":
        payload["predicate"]["runDetails"]["metadata"]["invocationId"] = "other-run"
    elif change == "type":
        payload["predicateType"] = "other/predicate"
    rows = [verified_row(payload)] * (2 if change == "duplicate" else 1)
    with pytest.raises(ValueError, match="uniquely match"):
        module.validate_verified_attestation(rows, expected, module.IMAGE, digest)


def test_malformed_verified_payload_does_not_become_source_authority():
    digest, expected, _ = statement()
    with pytest.raises(ValueError, match="uniquely match"):
        module.validate_verified_attestation(
            [{"payload": "not-base64"}], expected, module.IMAGE, digest
        )


def test_workflow_keeps_main_protection_before_credentials():
    from pathlib import Path

    import yaml

    document = yaml.safe_load(Path(".github/workflows/maintenance-publication.yml").read_text())
    events = document.get("on", document.get(True))
    assert set(events) == {"workflow_dispatch"}
    job = document["jobs"]["publish"]
    assert job["environment"] == "staging" and job["timeout-minutes"] == 90
    assert "github.ref == 'refs/heads/main'" in job["if"]
    assert job["permissions"]["contents"] == "read"
    assert job["permissions"]["actions"] == "read"
    steps = job["steps"]
    preflight = next(
        i
        for i, s in enumerate(steps)
        if "scripts.maintenance_publication preflight" in s.get("run", "")
    )
    auth = next(
        i
        for i, s in enumerate(steps)
        if s.get("uses", "").startswith("google-github-actions/auth@")
    )
    assert preflight < auth
    assert any("8 * 1024**3" in s.get("run", "") for s in steps)


def test_maintenance_contract_cannot_enter_the_normal_promotion_resolver(tmp_path):
    from scripts.gcp_staging_integration import IntegrationError, resolve_release

    (tmp_path / "release.json").write_text(
        json.dumps(
            {
                "schema_version": 2,
                "kind": "production-pyarrow-maintenance",
                "result": "pass",
                "source": {"commit": module.SOURCE},
                "image": {"name": module.IMAGE},
            }
        )
    )
    with pytest.raises(IntegrationError, match="schema v1"):
        resolve_release(tmp_path, module.REPOSITORY)
