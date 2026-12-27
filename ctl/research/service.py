"""Durable client receipts and independently verifiable result retrieval."""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path

from ctl.research.backends import backend
from jobs.common import storage
from jobs.common.research.models import ResearchError, ResearchRequest, RunManifest


def persist(path: Path, record: dict) -> None:
    temporary = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex)
    from jobs.common.private_files import secure_file

    descriptor = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(descriptor)
    secure_file(temporary)
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def submit(
    request: ResearchRequest, image: str, provider: str, config: dict[str, str], receipt: Path
) -> dict:
    if provider == "azure":
        from ctl.azure_jobs import controller_environment, service

        if service(config) == "container-apps-jobs":
            config = controller_environment(config)
    if image.rsplit("@", 1)[-1] != request.image_digest:
        raise ResearchError("image reference must resolve to the requested digest")
    if request.runtime_profile is not None:
        if provider != "local" and request.runtime_profile.cloud != provider:
            raise ResearchError("research profile belongs to another cloud")
        if request.resource_class == "gpu-l4" and provider != "gcp":
            raise ResearchError("GPU v1 is qualified only for GCP")
    if receipt.exists():
        raise ResearchError("submission receipt already exists")
    request = ResearchRequest.model_validate_json(request.model_dump_json())
    if request.image_reference != image:
        raise ResearchError("submission differs from the recorded image reference")
    root = (
        config.get("RP_LOCAL_ROOT", "")
        if provider == "local"
        else config.get("RP_RESEARCH_STORAGE_URI", "")
    )
    if provider != "local" and not root.startswith(("gs://", "s3://", "abfs://", "az://")):
        raise ResearchError("cloud research needs a dedicated durable research artifact root")
    if not root:
        raise ResearchError("research needs a durable artifact root")
    record = {
        "schema_version": 1,
        "run_id": request.run_id,
        "provider": provider,
        "image": image,
        "request": request.model_dump(mode="json"),
        "status": "submitting",
        "output_uri": root.rstrip("/") + "/artifacts/research/" + request.run_id,
    }
    receipt.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    receipt.touch(mode=0o600, exist_ok=False)
    persist(receipt, record)
    # Never blindly retry an ambiguous submission: the durable intent precedes API I/O.
    identifier = backend(provider, config).submit(request, image)
    record.update(identifier=identifier, status="submitted")
    persist(receipt, record)
    return record


def load(receipt: Path) -> dict:
    value = json.loads(receipt.read_text())
    ResearchRequest.model_validate(value["request"])
    if not value.get("identifier"):
        raise ResearchError("submission outcome is unresolved; reconcile provider before retry")
    return value


def verify_result(record: dict) -> RunManifest:
    prefix = record["output_uri"]
    marker = storage.read_bounded_json(prefix + "/_SUCCESS")
    if marker.get("job") != "research" or marker.get("run_id") != record["run_id"]:
        raise ResearchError("research publication receipt belongs to another run")
    if marker.get("artifacts") != storage.artifact_manifest(prefix):
        raise ResearchError("published research artifacts changed")
    manifest = RunManifest.model_validate(storage.read_bounded_json(prefix + "/run-manifest.json"))
    if manifest.request != ResearchRequest.model_validate(record["request"]):
        raise ResearchError("manifest request differs from submitted request")
    for output in manifest.outputs:
        if not output.uri.startswith(prefix + "/"):
            raise ResearchError("manifest output escapes its run prefix")
        fs, path = storage._fs_and_path(output.uri)
        with fs.open(path, "rb") as handle:
            raw = handle.read(1_000_001)
        if (
            len(raw) > 1_000_000
            or len(raw) != output.bytes
            or hashlib.sha256(raw).hexdigest() != output.sha256
        ):
            raise ResearchError("result reference does not resolve to recorded bytes")
    return manifest


def status(receipt: Path, config: dict[str, str]) -> dict:
    record = load(receipt)
    state = backend(record["provider"], config).status(record["identifier"])
    if state == "succeeded":
        verify_result(record)
    return {
        "run_id": record["run_id"],
        "state": state,
        "manifest_uri": record["output_uri"] + "/run-manifest.json",
        "result_uri": record["output_uri"] + "/result.json",
    }


def timing(record: dict, config: dict[str, str]) -> dict:
    """Provider create-to-start includes provisioning; it is not pure scheduler wait."""
    unknown = {"queue_seconds": None, "queue_coverage": "native_timestamps_unavailable"}
    try:
        provider = backend(record["provider"], config)
        if not hasattr(provider, "timing"):
            return unknown
        created, started, completed = provider.timing(record["identifier"])
        for value in (created, started, completed):
            if value is not None and (value.tzinfo is None or value > datetime.now(UTC)):
                return unknown
        if created is None or started is None or started < created:
            return unknown
        if completed is not None and completed < started:
            return unknown
        result: dict = {
            "queue_seconds": (started - created).total_seconds(),
            "queue_coverage": "provider_create_to_start_including_provisioning",
            "native_created_at": created.isoformat(),
            "native_started_at": started.isoformat(),
            "native_completed_at": completed.isoformat() if completed else None,
            "execution_seconds": (completed - started).total_seconds() if completed else None,
        }
        if hasattr(provider, "measured_allocation"):
            result["allocation"] = provider.measured_allocation(
                record["identifier"], ResearchRequest.model_validate(record["request"])
            )
        return result
    except Exception:
        return unknown


def cancel(receipt: Path, config: dict[str, str]) -> None:
    record = load(receipt)
    if backend(record["provider"], config).status(record["identifier"]) not in {
        "succeeded",
        "failed",
        "cancelled",
    }:
        backend(record["provider"], config).cancel(record["identifier"])


def logs(receipt: Path, config: dict[str, str]) -> str:
    record = load(receipt)
    return backend(record["provider"], config).logs(record["identifier"])


def from_manifest(uri: str) -> tuple[dict, RunManifest]:
    if not uri.endswith("/run-manifest.json"):
        raise ResearchError("research recovery needs a manifest URI")
    manifest = RunManifest.model_validate(storage.read_bounded_json(uri))
    prefix = uri.removesuffix("/run-manifest.json")
    if not prefix.endswith("/artifacts/research/" + manifest.request.run_id):
        raise ResearchError("manifest URI is outside its immutable run prefix")
    record = {
        "run_id": manifest.request.run_id,
        "request": manifest.request.model_dump(mode="json"),
        "output_uri": prefix,
    }
    return record, verify_result(record)


def reproduce(uri: str, provider: str, config: dict[str, str], receipt_directory: Path) -> dict:
    record, manifest = from_manifest(uri)
    request = ResearchRequest.model_validate(
        manifest.request.model_dump(mode="json")
        | {
            "run_id": uuid.uuid4().hex,
            "expected_runtime_hash": manifest.runtime_hash,
            "cache_mode": "bypass" if manifest.result_cache is not None else "off",
        }
    )
    return submit(
        request,
        request.image_reference,
        provider,
        config,
        receipt_directory / f"{request.run_id}.json",
    )
