"""Seed one private lineage leaf/CA bundle using attached identity; emit only public trust."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from google.api_core.exceptions import NotFound
from google.cloud import secretmanager

NAME = "projects/qtr-jarvis-stage/secrets/jarvis-stage-lineage-tls"
HOST = "tracking.stage.jarvis.internal"


def main() -> None:
    client = secretmanager.SecretManagerServiceClient()
    try:
        bundle = json.loads(
            client.access_secret_version(
                request={"name": NAME + "/versions/1"}, retry=None, timeout=10
            ).payload.data
        )
    except NotFound:
        now = datetime.now(UTC)
        root = ec.generate_private_key(ec.SECP256R1())
        key = ec.generate_private_key(ec.SECP256R1())
        issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Jarvis stage lineage CA")])
        ca = (
            x509.CertificateBuilder()
            .subject_name(issuer)
            .issuer_name(issuer)
            .public_key(root.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(
                x509.KeyUsage(
                    digital_signature=True,
                    content_commitment=False,
                    key_encipherment=False,
                    data_encipherment=False,
                    key_agreement=False,
                    key_cert_sign=True,
                    crl_sign=True,
                    encipher_only=None,
                    decipher_only=None,
                ),
                critical=True,
            )
            .sign(root, hashes.SHA256())
        )
        certificate = (
            x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, HOST)]))
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=365))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(HOST)]), critical=False)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(root, hashes.SHA256())
        )
        ca_pem = ca.public_bytes(serialization.Encoding.PEM).decode()
        bundle = {
            "certificate": certificate.public_bytes(serialization.Encoding.PEM).decode() + ca_pem,
            "private_key": key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ).decode(),
            "ca_certificate": ca_pem,
        }
        result = client.add_secret_version(
            request={"parent": NAME, "payload": {"data": json.dumps(bundle).encode()}},
            retry=None,
            timeout=10,
        )
        assert result.name.endswith("/versions/1"), (
            "Do not silently replace pinned trust after an ambiguous seed"
        )
    leaf = x509.load_pem_x509_certificate(bundle["certificate"].encode())
    assert HOST in leaf.extensions.get_extension_for_class(
        x509.SubjectAlternativeName
    ).value.get_values_for_type(x509.DNSName)
    assert leaf.not_valid_after_utc > datetime.now(UTC) + timedelta(days=30)
    print(
        json.dumps(
            {
                "secret_version": NAME + "/versions/1",
                "ca_certificate": bundle["ca_certificate"],
                "certificate_expires_at": leaf.not_valid_after_utc.isoformat(),
                "private_key_in_output": False,
            }
        )
    )


if __name__ == "__main__":
    main()
