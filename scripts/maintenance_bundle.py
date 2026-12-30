"""Verify retained maintenance provenance with the pinned, standard Cosign CLI."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from scripts import maintenance_publication as policy

ISSUER = "https://token.actions.githubusercontent.com"


def verify_bundle(evidence: Path, image: str, digest: str, record: dict) -> dict:
    policy.require(image == policy.IMAGE, "Unexpected maintenance image")
    policy.require(bool(policy.DIGEST.fullmatch(digest)), "Invalid image digest")
    bundle_path = evidence / "provenance.sigstore.json"
    policy.require(
        bundle_path.is_file()
        and not bundle_path.is_symlink()
        and 0 < bundle_path.stat().st_size <= 1024 * 1024,
        "Missing or oversized provenance bundle",
    )
    bundle = json.loads(bundle_path.read_text())
    policy.require(isinstance(bundle, dict), "Invalid provenance bundle")
    envelope = bundle.get("dsseEnvelope")
    policy.require(isinstance(envelope, dict), "Provenance has no DSSE envelope")
    for name in ("verified-provenance.json", "bundle-verification.json"):
        output = evidence / name
        policy.require(
            not output.exists() and not output.is_symlink(),
            "Verified evidence output already exists",
        )
    expected = policy.predicate(record, image, digest)
    # Only successful CLI verification and the exact source/subject policy
    # comparison permit writing the verified envelope and receipt.
    command = [
        "cosign",
        "verify-blob-attestation",
        "--bundle",
        str(bundle_path),
        "--digest",
        digest.removeprefix("sha256:"),
        "--digestAlg",
        "sha256",
        "--check-claims=true",
        "--type",
        policy.PREDICATE_TYPE,
        "--certificate-identity",
        policy.IDENTITY,
        "--certificate-oidc-issuer",
        ISSUER,
    ]
    subprocess.run(command, check=True, capture_output=True, text=True)
    policy.validate_verified_attestation([envelope], expected, image, digest)
    verified = evidence / "verified-provenance.json"
    verified.write_text(json.dumps([envelope], indent=2) + "\n")
    receipt = {
        "result": "pass",
        "method": "cosign verify-blob-attestation",
        "image": image,
        "digest": digest,
        "predicate_type": policy.PREDICATE_TYPE,
        "certificate_identity": policy.IDENTITY,
        "certificate_issuer": ISSUER,
        "claims_checked": True,
        "trust_or_transparency_bypasses": False,
        "bundle_sha256": policy.sha(bundle_path),
        "verified_envelope_sha256": policy.sha(verified),
    }
    (evidence / "bundle-verification.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--image", default=policy.IMAGE)
    parser.add_argument("--digest", required=True)
    args = parser.parse_args()
    record = json.loads((args.evidence / "maintenance-source.json").read_text())
    verify_bundle(args.evidence, args.image, args.digest, record)


if __name__ == "__main__":
    main()
