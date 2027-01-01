"""Exercise the CLI evidence layout against the workflow's real file consumer."""

import json
import os
import shlex
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
import yaml

from scripts import maintenance_promotion as promotion
from scripts import maintenance_subject as subject
from tests.test_scripts.test_maintenance_support import manifest, qualification

ROOT = Path(__file__).parents[2]
ARCHIVE = ROOT / "tests/fixtures/maintenance-verification-52819616152/evidence.zip"


def workflow_steps():
    value = yaml.load(
        (ROOT / ".github/workflows/maintenance-production-promotion.yml").read_text(),
        Loader=yaml.BaseLoader,
    )
    return value["jobs"]["promote"]["steps"]


def command_line(fragment):
    lines = [
        (i, line.strip())
        for i, step in enumerate(workflow_steps())
        for line in step.get("run", "").splitlines()
        if fragment in line
    ]
    assert len(lines) == 1
    return lines[0]


@pytest.mark.parametrize("fresh_present", [True, False])
def test_cli_fresh_receipt_is_the_workflow_copy_source(tmp_path, monkeypatch, fresh_present):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path / "runner-temp"))
    evidence = tmp_path / "promotion-evidence"
    evidence.mkdir()
    (evidence / "release.json").write_text(json.dumps(manifest()))
    with zipfile.ZipFile(ARCHIVE) as archive:
        receipt = archive.read("bundle-verification.json")

    def fetch(target):
        # The real frozen archive supplies the retained receipt. This fixture
        # isolates file handoff; the existing real Cosign controls cover trust.
        subject.unpack_archive(ARCHIVE.read_bytes(), target)
        subject.validate_record(target)
        if fresh_present:
            fresh = target / "reverified"
            fresh.mkdir()
            (fresh / "bundle-verification.json").write_bytes(receipt)

    def qualified(run_id, mode, target):
        run, record = qualification(mode)
        run["created_at"] = "2026-12-30T20:00:00Z"
        return run, record

    monkeypatch.setattr(subject, "fetch", fetch)
    monkeypatch.setattr(promotion, "qualification", qualified)
    monkeypatch.setattr(
        promotion.normal, "api", lambda path: {"updated_at": "2026-12-30T19:06:34Z"}
    )
    _, verify = command_line("maintenance_promotion verify")
    arguments = shlex.split(os.path.expandvars(verify))
    assert arguments[:3] == ["python", "-m", "scripts.maintenance_promotion"]
    monkeypatch.setattr(sys, "argv", ["maintenance_promotion", *arguments[3:]])
    promotion.main()
    _, copy = command_line("promotion-evidence/source-provenance.json")
    # Real shell expansion and cp catch disagreement between producer and
    # consumer, including the omitted /verified/ in the failed live workflow.
    result = subprocess.run(
        ["bash", "-euc", copy + "\nprintf credential-boundary > auth-marker"],
        capture_output=True,
        text=True,
        check=False,
    )
    if fresh_present:
        assert result.returncode == 0, result.stderr
        assert (evidence / "source-provenance.json").read_bytes() == receipt
        assert (tmp_path / "auth-marker").exists()
    else:
        assert result.returncode != 0
        assert not (evidence / "source-provenance.json").exists()
        assert not (tmp_path / "auth-marker").exists()
        # Retained evidence must not become an implicit fallback for the
        # deliberately absent fresh verification receipt.
        old = tmp_path / "runner-temp/maintenance-reverification/verified/subject"
        assert (old / "bundle-verification.json").is_file()


def test_receipt_handoff_fails_before_credentials_and_keeps_registry_signature_check():
    steps = workflow_steps()
    producer, _ = command_line("maintenance_promotion verify")
    consumer, _ = command_line("promotion-evidence/source-provenance.json")
    auth = next(
        i for i, s in enumerate(steps) if "google-github-actions/auth@" in s.get("uses", "")
    )
    signature, command = command_line("cosign verify --certificate-identity https://github.com/")
    assert producer == consumer < auth < signature
    assert "--certificate-oidc-issuer https://token.actions.githubusercontent.com" in command
    assert '"$SOURCE@$DIGEST"' in command
