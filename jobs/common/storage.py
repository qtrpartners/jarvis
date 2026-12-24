"""Object storage access and path conventions.

Provider-neutral by construction: every call goes through fsspec, which speaks
``gs://``, ``s3://`` and ``abfs://`` with identical semantics. Moving clouds
changes ``RP_STORAGE_URI`` and nothing in this file.

Two rules this module exists to enforce:

1. Paths are constructed here and nowhere else. A partition layout that drifts
   between jobs is unqueryable six months later.
2. Writes are atomic from a reader's point of view -- data lands first, the
   ``_SUCCESS`` marker lands second. A reader that checks for the marker never
   sees a half-written partition.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from contextlib import suppress
from datetime import date
from typing import Any
from uuid import uuid4

import fsspec
import pandas as pd

from jobs.common.config import get_settings

SUCCESS_MARKER = "_SUCCESS"
_PATH_COMPONENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


def _component(value: str, label: str) -> str:
    """Reject separators and traversal in user/vendor-derived path segments."""
    if not _PATH_COMPONENT.fullmatch(value) or value in {".", ".."}:
        raise ValueError(f"invalid {label} path component: {value!r}")
    return value


# --- path construction -------------------------------------------------------


def _root() -> str:
    return get_settings().root_uri


def raw_prefix(source: str, dataset: str, run_date: date) -> str:
    """Landing zone: bytes as received, no transformation applied."""
    safe_source = _component(source, "source")
    safe_dataset = _component(dataset, "dataset")
    return f"{_root()}/raw/{safe_source}/{safe_dataset}/dt={run_date.isoformat()}"


def derived_prefix(dataset: str, run_date: date) -> str:
    """Anything computed from raw. Always reproducible by rerunning."""
    safe_dataset = _component(dataset, "dataset")
    return f"{_root()}/derived/{safe_dataset}/dt={run_date.isoformat()}"


def artifact_prefix(job: str, run_id: str) -> str:
    """Run-scoped outputs: reports, plots, model dumps."""
    return f"{_root()}/artifacts/{_component(job, 'job')}/{_component(run_id, 'run_id')}"


def integration_prefix(probe: str, run_date: date, probe_id: str) -> str:
    """Unique staging-integration partition for one synthetic probe run."""
    safe_probe = _component(probe, "probe")
    safe_probe_id = _component(probe_id, "probe_id")
    return f"{_root()}/integration/{safe_probe}/dt={run_date.isoformat()}/probe_id={safe_probe_id}"


def dataset_glob(kind: str, *parts: str) -> str:
    """A glob spanning every partition, for DuckDB or pandas.

    >>> dataset_glob("derived", "pnl")
    'gs://bucket/derived/pnl/dt=*/*.parquet'
    """
    safe_kind = _component(kind, "kind")
    joined = "/".join(_component(part, "dataset") for part in parts)
    return f"{_root()}/{safe_kind}/{joined}/dt=*/*.parquet"


# --- filesystem --------------------------------------------------------------


def _fs_and_path(uri: str) -> tuple[Any, str]:
    from posixpath import normpath
    from urllib.parse import unquote, urlsplit

    from jobs.common.analysis import AnalysisDenied, active

    if active() and {"raw", "derived"}.intersection(
        normpath(unquote(urlsplit(uri).path)).split("/")
    ):
        raise AnalysisDenied("analysis market-data files cannot replace database inputs")
    options: dict[str, Any] = {}
    if uri.startswith(("abfs://", "az://")):
        # Private artifacts never use anonymous access. Native operators and
        # deployed workload identities have distinct credential selection.
        options = {"anon": False}
        mode = os.environ.get("RP_AZURE_CONTROLLER_AUTH")
        client_id = os.environ.get("RP_AZURE_MANAGED_IDENTITY_CLIENT_ID")
        if mode == "default":
            options |= {
                "exclude_managed_identity_credential": True,
                "exclude_interactive_browser_credential": True,
            }
        elif client_id or mode == "managed-identity":
            # adlfs creates matching async/sync credentials, selecting only MSI.
            options |= {
                "managed_identity_client_id": client_id or None,
                **{
                    f"exclude_{name}_credential": True
                    for name in (
                        "environment",
                        "workload_identity",
                        "shared_token_cache",
                        "visual_studio_code",
                        "cli",
                        "powershell",
                        "developer_cli",
                        "broker",
                        "interactive_browser",
                    )
                },
            }
    fs, path = fsspec.core.url_to_fs(uri, **options)
    return fs, path


def exists(uri: str) -> bool:
    fs, path = _fs_and_path(uri)
    return bool(fs.exists(path))


def remove(uri: str) -> None:
    """Remove one object if present."""
    fs, path = _fs_and_path(uri)
    if fs.exists(path):
        fs.rm(path)


def size_bytes(uri: str) -> int:
    fs, path = _fs_and_path(uri)
    if not fs.exists(path):
        return 0
    if fs.isdir(path):
        return sum(int(f.get("size", 0)) for f in fs.ls(path, detail=True))
    return int(fs.info(path).get("size", 0))


def read_json(uri: str) -> dict[str, Any]:
    fs, path = _fs_and_path(uri)
    with fs.open(path, "rb") as fh:
        return json.loads(fh.read().decode())


def write_json(uri: str, payload: dict[str, Any]) -> None:
    fs, path = _fs_and_path(uri)
    parent = path.rsplit("/", 1)[0]
    fs.makedirs(parent, exist_ok=True)
    _atomic_write(fs, path, json.dumps(payload, default=str, indent=2).encode())


def _atomic_write(fs: Any, path: str, payload: bytes) -> None:
    """Publish a complete object; never expose a partially written file."""
    temporary = f"{path}.tmp-{uuid4().hex}"
    try:
        with fs.open(temporary, "wb") as fh:
            fh.write(payload)
        if fs.exists(path):
            fs.rm(path)
        fs.mv(temporary, path)
    finally:
        with suppress(Exception):
            if fs.exists(temporary):
                fs.rm(temporary)


# --- parquet -----------------------------------------------------------------


def write_parquet(df: pd.DataFrame, prefix: str, filename: str = "part-000.parquet") -> str:
    """Write one parquet file under ``prefix`` and return its URI.

    Overwrites unconditionally: the same (job, date) must always produce the
    same path, so that a rerun replaces rather than duplicates.
    """
    fs, path = _fs_and_path(prefix)
    fs.makedirs(path, exist_ok=True)
    uri = f"{prefix.rstrip('/')}/{filename}"
    _, out_path = _fs_and_path(uri)
    temporary = f"{out_path}.tmp-{uuid4().hex}"
    try:
        with fs.open(temporary, "wb") as fh:
            df.to_parquet(fh, engine="pyarrow", index=False, compression="snappy")
        if fs.exists(out_path):
            fs.rm(out_path)
        fs.mv(temporary, out_path)
    finally:
        with suppress(Exception):
            if fs.exists(temporary):
                fs.rm(temporary)
    return uri


def read_parquet(uri_or_glob: str, **kwargs: Any) -> pd.DataFrame:
    from jobs.common.analysis import AnalysisDenied, active

    if active():
        raise AnalysisDenied("analysis market-data inputs require approved database queries")
    fs, path = _fs_and_path(uri_or_glob)
    matches = sorted(fs.glob(path)) if any(c in path for c in "*?[") else [path]
    if not matches:
        raise FileNotFoundError(f"no parquet matched {uri_or_glob}")
    frames = []
    for match in matches:
        with fs.open(match, "rb") as fh:
            frames.append(pd.read_parquet(fh, engine="pyarrow", **kwargs))
    return pd.concat(frames, ignore_index=True) if len(frames) > 1 else frames[0]


# --- completion markers ------------------------------------------------------


def mark_success(prefix: str, metadata: dict[str, Any]) -> str:
    """Write the marker that makes a partition visible to downstream readers."""
    uri = f"{prefix.rstrip('/')}/{SUCCESS_MARKER}"
    write_json(uri, metadata)
    return uri


def is_complete(prefix: str) -> bool:
    return exists(f"{prefix.rstrip('/')}/{SUCCESS_MARKER}")


def clear_success(prefix: str) -> None:
    """Make a partition invisible before a forced replacement begins."""
    remove(f"{prefix.rstrip('/')}/{SUCCESS_MARKER}")


def artifact_manifest(prefix: str) -> list[dict[str, Any]]:
    """Content identities for complete artifact objects, excluding the success marker."""
    fs, path = _fs_and_path(prefix)
    root = path.rstrip("/") + "/"
    if not fs.exists(path):
        return []
    entries = []
    for item in sorted(fs.find(path)):
        if item == root + SUCCESS_MARKER:
            continue
        if ".tmp-" in item:
            raise RuntimeError("cannot publish an artifact with unfinished temporary objects")
        digest = hashlib.sha256()
        size = 0
        with fs.open(item, "rb") as stream:
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
                size += len(chunk)
        entries.append(
            {"path": item.removeprefix(root), "bytes": size, "sha256": digest.hexdigest()}
        )
    return entries


def recover_temporary_objects(prefix: str) -> int:
    """Remove only our interrupted writes from an unpublished, single-writer prefix.

    Callers must drain other writers first. Published content is never repaired.
    """
    if is_complete(prefix):
        raise RuntimeError("cannot recover temporary objects from a published prefix")
    fs, path = _fs_and_path(prefix)
    if not fs.exists(path):
        return 0
    removed = 0
    for item in fs.find(path):
        if re.search(r"\.tmp-[0-9a-f]{32}$", item):
            fs.rm(item)
            removed += 1
    return removed


def require_artifacts(entries: list[dict[str, Any]], expected: tuple[str, ...] | None) -> None:
    if expected is not None and {entry["path"] for entry in entries} != set(expected):
        raise RuntimeError("artifact paths differ from the job's declared output contract")


def copy_artifacts(source: str, destination: str) -> None:
    """Resume a deterministic archive without replacing an existing complete object.

    Only missing objects are copied. Changed/extra objects and published archive
    damage fail closed. Serialized writers are an operating precondition.
    """
    expected = artifact_manifest(source)
    if is_complete(destination):
        if artifact_manifest(destination) != expected:
            raise RuntimeError("published archive differs from deterministic candidate")
        return
    recover_temporary_objects(destination)
    actual = artifact_manifest(destination)
    by_path = {entry["path"]: entry for entry in expected}
    if any(by_path.get(entry["path"]) != entry for entry in actual):
        raise RuntimeError("unfinished archive has changed or unexpected objects")
    existing = {entry["path"] for entry in actual}
    for entry in expected:
        if entry["path"] in existing:
            continue
        source_uri = source.rstrip("/") + "/" + entry["path"]
        target_uri = destination.rstrip("/") + "/" + entry["path"]
        source_fs, source_path = _fs_and_path(source_uri)
        target_fs, target_path = _fs_and_path(target_uri)
        target_fs.makedirs(target_path.rsplit("/", 1)[0], exist_ok=True)
        with source_fs.open(source_path, "rb") as stream:
            _atomic_write(target_fs, target_path, stream.read())
    if artifact_manifest(destination) != expected:
        raise RuntimeError("archive staging did not reproduce the complete candidate")


def read_bounded_json(uri: str, maximum: int = 4_000_000) -> dict[str, Any]:
    fs, path = _fs_and_path(uri)
    with fs.open(path, "rb") as stream:
        raw = stream.read(maximum + 1)
    if len(raw) > maximum:
        raise ValueError("metadata exceeds its byte ceiling")
    result = json.loads(raw)
    if not isinstance(result, dict):
        raise ValueError("metadata must be an object")
    return result
