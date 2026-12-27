"""Bounded approved exports with exclusive publication and row-free audit receipts."""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pyarrow as pa
import pyarrow.parquet as pq

from jobs.common.analysis import AnalysisPolicy
from jobs.common.data_access import DataClient, Query
from jobs.common.private_files import assert_private, secure_file
from jobs.common.research.governance import Controls, reject, validate_destination

MAX_BYTES = 16_000_000


def publish(destination: str, data: bytes, attempt: str) -> dict[str, Any]:
    validate_destination(destination)
    if destination.startswith("gs://"):
        from google.cloud import storage

        location = urlsplit(destination)
        blob = storage.Client().bucket(location.netloc).blob(location.path.lstrip("/"))
        blob.metadata = {
            "jarvis-governance-attempt": attempt,
            "sha256": hashlib.sha256(data).hexdigest(),
        }
        try:
            blob.upload_from_string(
                data,
                content_type="application/vnd.apache.parquet",
                if_generation_match=0,
                timeout=30,
            )
        except Exception:
            # An interrupted upload is ambiguous. Reconcile its tagged generation;
            # never blindly retry or delete a pre-existing object.
            reject("cloud_export_outcome_unresolved")
        return {"kind": "gcs", "blob": blob, "generation": int(blob.generation)}
    path = Path(destination)
    if any(parent.is_symlink() for parent in (path, *path.parents)):
        reject("symlink_export_destination")
    if not path.parent.is_dir():
        reject("export_parent_not_provisioned")
    assert_private(path.parent)
    if hasattr(os, "getuid") and path.parent.stat().st_uid != os.getuid():
        reject("export_parent_not_owned")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".pending-", delete=False) as f:
            temporary = Path(f.name)
            secure_file(temporary)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        # Atomic no-overwrite publication. Parent is private to this individual.
        os.link(temporary, path, follow_symlinks=False)
        identity = path.stat()
        return {"kind": "local", "path": path, "inode": identity.st_ino, "device": identity.st_dev}
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def rollback(publication: dict[str, Any]) -> None:
    if publication["kind"] == "gcs":
        publication["blob"].delete(if_generation_match=publication["generation"], timeout=30)
    else:
        path = publication["path"]
        if path.exists():
            identity = path.stat()
            if (identity.st_dev, identity.st_ino) != (publication["device"], publication["inode"]):
                reject("export_changed_during_cleanup")
            path.unlink()


def export(
    query: Query, destination: str, destination_environment: str, env: dict[str, str] | None = None
) -> dict[str, Any]:
    environment = dict(os.environ if env is None else env)
    policy = AnalysisPolicy.from_env(environment)
    publication = None
    try:
        with Controls(policy, environment) as controls:
            scope = {"destination": destination, "destination_environment": destination_environment}
            with controls.access(query, "export", **scope) as evidence:
                client = DataClient(policy.data, env=environment | {"RP_ANALYSIS_MODE": "governed"})
                batches = []
                total = 0
                with client.scan(query, export_scope=scope) as stream:
                    for batch in stream:
                        total += batch.nbytes
                        if total > MAX_BYTES:
                            reject("export_byte_ceiling")
                        batches.append(batch)
                    table = pa.Table.from_batches(batches, schema=stream.schema)
                target = pa.BufferOutputStream()
                pq.write_table(table, target, compression="zstd")
                data = target.getvalue().to_pybytes()
                if len(data) > MAX_BYTES:
                    reject("export_byte_ceiling")
                rule = controls.authorize(query, "export", **scope)
                controls.append(
                    evidence["governance_attempt"],
                    query,
                    "export",
                    "prepared",
                    rule_hash=rule.digest,
                    rows=table.num_rows,
                    artifact_sha256=hashlib.sha256(data).hexdigest(),
                    artifact_bytes=len(data),
                    **scope,
                )
                publication = publish(destination, data, evidence["governance_attempt"])
                evidence.update(
                    completed=True,
                    published=True,
                    rows=table.num_rows,
                    artifact_sha256=hashlib.sha256(data).hexdigest(),
                    artifact_bytes=len(data),
                )
                result = {
                    "attempt": evidence["governance_attempt"],
                    "rows": table.num_rows,
                    "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "destination": destination,
                    "destination_environment": destination_environment,
                }
        return result
    except Exception:
        if publication is not None:
            try:
                rollback(publication)
            except Exception:
                reject("export_failed_cleanup_unresolved")
        raise
