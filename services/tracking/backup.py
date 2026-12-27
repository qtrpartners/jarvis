"""Generation-bound artifact backups and explicit restore to a separate bucket."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path

if __package__:
    from .runtime import settings
else:
    from runtime import settings

MAX_OBJECTS = 10000
MAX_BYTES = 100 * 1024**3


def capture(config: dict, client=None, *, database_backup_id: str | None = None) -> dict:
    if config["mode"] != "primary":
        raise ValueError("only the primary artifact boundary can be backed up")
    if client is None:
        from google.cloud import storage

        client = storage.Client()
    source, destination = (
        client.bucket(config["artifact_bucket"]),
        client.bucket(config["backup_bucket"]),
    )
    inventory, total = [], 0
    for blob in client.list_blobs(source, prefix="artifacts/", versions=True):
        total += blob.size
        if len(inventory) >= MAX_OBJECTS or total > MAX_BYTES:
            raise ValueError("backup bound exceeded; no complete manifest was published")
        key = "generations/" + blob.name + "/" + str(blob.generation)
        existing = destination.get_blob(key)
        if existing is None:
            existing = source.copy_blob(
                blob,
                destination,
                key,
                if_generation_match=0,
                if_source_generation_match=blob.generation,
            )
        if (existing.crc32c, existing.size) != (blob.crc32c, blob.size):
            raise ValueError("backup object checksum or size differs")
        inventory.append(
            {
                "name": blob.name,
                "generation": str(blob.generation),
                "crc32c": blob.crc32c,
                "bytes": blob.size,
                "backup_name": key,
                "backup_generation": str(existing.generation),
            }
        )
    manifest = {
        "schema_version": 1,
        "environment": "stage",
        "source_bucket": source.name,
        "backup_bucket": destination.name,
        "database_instance": config["connection_name"],
        "database_backup_id": database_backup_id,
        "captured_at": datetime.now(UTC).isoformat(),
        "complete": True,
        "objects": inventory,
    }
    raw = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    if len(raw) > 8 * 1024**2:
        raise ValueError("backup manifest bound exceeded")
    key = "manifests/" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex + ".json"
    destination.blob(key).upload_from_string(
        raw, content_type="application/json", if_generation_match=0
    )
    return {
        "manifest": key,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "object_count": len(inventory),
        "bytes": total,
        "database_backup_id": database_backup_id,
    }


def restore(config: dict, manifest_name: str, expected_sha256: str, client=None) -> dict:
    if config["mode"] != "restore" or not manifest_name.startswith("manifests/"):
        raise ValueError("restore requires its separate destination and an exact retained manifest")
    if client is None:
        from google.cloud import storage

        client = storage.Client()
    backup = client.bucket(config["backup_bucket"])
    raw = backup.blob(manifest_name).download_as_bytes()
    if len(raw) > 8 * 1024**2 or hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("backup manifest identity differs")
    manifest = json.loads(raw)
    if (
        manifest["schema_version"] != 1
        or manifest["environment"] != "stage"
        or len(manifest["objects"]) > MAX_OBJECTS
        or not manifest["complete"]
        or manifest["source_bucket"] != "qtr-jarvis-stage-mlflow-artifacts"
        or manifest["backup_bucket"] != backup.name
    ):
        raise ValueError("backup boundary differs")
    latest = {}
    for entry in manifest["objects"]:
        name = entry["name"]
        if (
            not name.startswith("artifacts/")
            or entry["backup_name"] != "generations/" + name + "/" + entry["generation"]
        ):
            raise ValueError("unexpected artifact path in backup")
        if name not in latest or int(entry["generation"]) > int(latest[name]["generation"]):
            latest[name] = entry
    if len(latest) > MAX_OBJECTS or sum(x["bytes"] for x in latest.values()) > MAX_BYTES:
        raise ValueError("restore bound exceeded")
    destination = client.bucket(config["artifact_bucket"])
    for entry in latest.values():
        original = backup.blob(entry["backup_name"], generation=int(entry["backup_generation"]))
        restored = backup.copy_blob(
            original,
            destination,
            entry["name"],
            if_generation_match=0,
            if_source_generation_match=int(entry["backup_generation"]),
        )
        if (restored.crc32c, restored.size) != (entry["crc32c"], entry["bytes"]):
            raise ValueError("restored object differs from backup")
    return {
        "restored_objects": len(latest),
        "destination": destination.name,
        "manifest_sha256": expected_sha256,
    }


def main() -> None:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["capture", "restore"])
    parser.add_argument("--database-backup-id")
    parser.add_argument("--manifest")
    parser.add_argument("--sha256")
    args = parser.parse_args()
    config = settings(
        Path(os.environ.get("RP_TRACKING_CONFIG", "/etc/jarvis-tracking/config.json"))
    )
    result = (
        capture(config, database_backup_id=args.database_backup_id)
        if args.action == "capture"
        else restore(config, args.manifest, args.sha256)
    )
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
