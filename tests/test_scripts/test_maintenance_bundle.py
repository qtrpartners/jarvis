"""The retained bundle is verified with exact artifact and producer policy."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from scripts import maintenance_bundle as module
from scripts import maintenance_recovery as recovery

FIXTURE = Path(__file__).parents[1] / "fixtures/maintenance-provenance-52795592386"


@pytest.fixture
def evidence(tmp_path):
    for name in ("provenance.sigstore.json", "maintenance-source.json"):
        shutil.copyfile(FIXTURE / name, tmp_path / name)
    return tmp_path


def test_verified_envelope_is_written_only_after_strict_cli_and_source_checks(
    evidence, monkeypatch
):
    calls = []
    monkeypatch.setattr(module.subprocess, "run", lambda command, **kw: calls.append((command, kw)))
    record = json.loads((evidence / "maintenance-source.json").read_text())
    receipt = module.verify_bundle(evidence, module.policy.IMAGE, recovery.DIGEST, record)
    command, options = calls[0]
    assert command[:2] == ["cosign", "verify-blob-attestation"]
    assert "--check-claims=true" in command
    assert command[command.index("--type") + 1] == module.policy.PREDICATE_TYPE
    assert command[command.index("--certificate-identity") + 1] == module.policy.IDENTITY
    assert command[command.index("--certificate-oidc-issuer") + 1] == module.ISSUER
    assert command[command.index("--digest") + 1] == recovery.DIGEST.removeprefix("sha256:")
    assert not any("insecure" in arg for arg in command)
    assert options["check"] is True
    assert receipt["claims_checked"] is True and receipt["trust_or_transparency_bypasses"] is False
    assert receipt["verified_envelope_sha256"] == module.policy.sha(
        evidence / "verified-provenance.json"
    )


def test_cli_rejection_cannot_emit_verified_evidence(evidence, monkeypatch):
    def reject(*args, **kwargs):
        raise subprocess.CalledProcessError(1, args[0])

    monkeypatch.setattr(module.subprocess, "run", reject)
    with pytest.raises(subprocess.CalledProcessError):
        module.verify_bundle(
            evidence,
            module.policy.IMAGE,
            recovery.DIGEST,
            json.loads((evidence / "maintenance-source.json").read_text()),
        )
    assert not (evidence / "verified-provenance.json").exists()
    assert not (evidence / "bundle-verification.json").exists()


@pytest.mark.parametrize("field", ["builder_commit", "invocation", "lock_sha256"])
def test_cli_success_does_not_accept_a_different_source_policy(evidence, monkeypatch, field):
    monkeypatch.setattr(module.subprocess, "run", lambda *args, **kwargs: None)
    record = json.loads((evidence / "maintenance-source.json").read_text())
    record[field] = "unapproved"
    with pytest.raises(ValueError, match="uniquely match"):
        module.verify_bundle(evidence, module.policy.IMAGE, recovery.DIGEST, record)
    assert not (evidence / "verified-provenance.json").exists()


@pytest.mark.parametrize("case", ["correct", "digest", "type", "identity", "issuer"])
def test_real_pinned_cli_retained_bundle_controls(case, evidence):
    executable = shutil.which("cosign")
    if not executable:
        if os.getenv("JARVIS_TEST_REQUIRE_COSIGN") == "1":
            pytest.fail("The required pinned Cosign verifier is missing")
        pytest.skip("Real Cosign verification runs in the existing Ubuntu CI gate")
    if case == "correct":
        record = json.loads((evidence / "maintenance-source.json").read_text())
        receipt = module.verify_bundle(evidence, module.policy.IMAGE, recovery.DIGEST, record)
        assert receipt["result"] == "pass"
        assert (evidence / "verified-provenance.json").is_file()
        return
    flags = {
        "digest": recovery.DIGEST.removeprefix("sha256:"),
        "digestAlg": "sha256",
        "type": module.policy.PREDICATE_TYPE,
        "certificate-identity": module.policy.IDENTITY,
        "certificate-oidc-issuer": module.ISSUER,
    }
    if case == "digest":
        flags["digest"] = "0" * 64
    elif case == "type":
        flags["type"] = "https://example.invalid/other"
    elif case == "identity":
        flags["certificate-identity"] = "https://example.invalid/unapproved"
    elif case == "issuer":
        flags["certificate-oidc-issuer"] = "https://issuer.invalid"
    command = [
        executable,
        "verify-blob-attestation",
        "--bundle",
        str(FIXTURE / "provenance.sigstore.json"),
        "--check-claims=true",
    ]
    for name, value in flags.items():
        command.extend(["--" + name, value])
    result = subprocess.run(command, capture_output=True, text=True, timeout=60)
    assert (result.returncode == 0) == (case == "correct"), result.stderr
    expected_diagnostic = {
        "correct": "Verified OK",
        "digest": "provided artifact digest does not match",
        "type": "invalid predicate type",
        "identity": "expected SAN value",
        "issuer": "expected issuer value",
    }
    assert expected_diagnostic[case] in result.stdout + result.stderr
