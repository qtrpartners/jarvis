"""Durable OpenLineage intent, bounded delivery and explicit publication reconciliation.

A published completion marker is the authoritative recovery journal. The delivery
index can fail without invalidating that publication. No sink call is on the job
publication path. Credentials and row data never belong in events.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import ssl
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_EVENT_BYTES = 262144
PRODUCER = "https://github.com/qtrpartners/jarvis"
SCHEMA = "https://openlineage.io/spec/2-0-2/OpenLineage.json#/definitions/RunEvent"


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    environment: Literal["dev", "stage"]
    endpoint: str
    outbox_uri: str
    ca_pem: str = Field(default="", max_length=16384)
    token_secret_version: str = ""

    @model_validator(mode="after")
    def boundary(self):
        if self.environment == "stage":
            if (
                self.endpoint != "https://tracking.stage.jarvis.internal:5001"
                or self.outbox_uri != "gs://qtr-jarvis-stage-lineage-events"
            ):
                raise ValueError("stage lineage endpoint or journal boundary differs")
            if not re.fullmatch(
                r"projects/qtr-jarvis-stage/secrets/jarvis-stage-lineage-publisher/versions/[0-9]+",
                self.token_secret_version,
            ) or not self.ca_pem.startswith("-----BEGIN CERTIFICATE-----"):
                raise ValueError("pinned stage identity and TLS trust are required")
            ssl.create_default_context(cadata=self.ca_pem)
        else:
            parsed = urlsplit(self.endpoint)
            if (
                parsed.hostname not in {"127.0.0.1", "localhost"}
                or parsed.username
                or parsed.password
                or parsed.scheme not in {"http", "https"}
                or not self.outbox_uri.startswith("file:///")
            ):
                raise ValueError("development lineage must remain local")
        return self

    @classmethod
    def from_env(cls):
        value = cls.model_validate_json(os.environ["RP_LINEAGE_CONFIG"])
        if value.environment != os.environ.get("RP_ENV"):
            raise ValueError("lineage environment differs from workload")
        return value


class Dataset(BaseModel):
    model_config = ConfigDict(extra="forbid")
    namespace: str = Field(min_length=1, max_length=2048)
    name: str = Field(min_length=1, max_length=2048)
    facets: dict[str, Any] = Field(default_factory=dict)
    inputFacets: dict[str, Any] = Field(default_factory=dict)
    outputFacets: dict[str, Any] = Field(default_factory=dict)


class Run(BaseModel):
    model_config = ConfigDict(extra="forbid")
    runId: uuid.UUID
    facets: dict[str, Any] = Field(default_factory=dict)


class Job(BaseModel):
    model_config = ConfigDict(extra="forbid")
    namespace: str = Field(min_length=1, max_length=512)
    name: str = Field(min_length=1, max_length=512)
    facets: dict[str, Any] = Field(default_factory=dict)


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")
    eventType: Literal["START", "COMPLETE", "FAIL", "ABORT", "RUNNING", "OTHER"]
    eventTime: datetime
    producer: str = Field(min_length=1, max_length=2048)
    schemaURL: str = SCHEMA
    run: Run
    job: Job
    inputs: list[Dataset] = Field(default_factory=list, max_length=1000)
    outputs: list[Dataset] = Field(default_factory=list, max_length=1000)

    @model_validator(mode="after")
    def bounded(self):
        if (
            self.eventTime.tzinfo is None
            or len(canonical(self.model_dump(mode="json"))) > MAX_EVENT_BYTES
        ):
            raise ValueError("lineage time or event bound is invalid")
        return self


def sanitize(raw: dict) -> dict:
    """Persist protocol provenance, not source code, SQL, task environments or rows."""
    result = Event.model_validate(raw).model_dump(mode="json")
    allow = {
        "run": {"parent", "nominalTime", "jarvis_provenance"},
        "job": {"sourceCodeLocation", "jobType", "ownership", "documentation"},
    }
    for kind in ("run", "job"):
        result[kind]["facets"] = {
            k: v for k, v in result[kind]["facets"].items() if k in allow[kind]
        }
    for dataset in result["inputs"] + result["outputs"]:
        dataset["facets"] = {
            k: v
            for k, v in dataset["facets"].items()
            if k
            in {
                "schema",
                "dataSource",
                "version",
                "ownership",
                "documentation",
                "jarvis_provenance",
            }
        }
        dataset["inputFacets"] = {}
        dataset["outputFacets"] = {}
    return result


class Outbox:
    def __init__(self, policy: Policy):
        self.policy = policy
        if policy.outbox_uri.startswith("file://"):
            self.path = Path(policy.outbox_uri.removeprefix("file://"))
            self.path.mkdir(mode=0o700, parents=True, exist_ok=True)
            self.bucket = None
        else:
            from google.cloud.storage import Client

            self.bucket = Client().bucket(policy.outbox_uri.removeprefix("gs://"))

    def get(self, key: str) -> bytes | None:
        if self.bucket is None:
            p = self.path / key
            return p.read_bytes() if p.exists() else None
        from google.api_core.exceptions import NotFound

        try:
            return self.bucket.blob(key).download_as_bytes(timeout=10, retry=None)
        except NotFound:
            return None

    def put(self, key: str, data: bytes) -> None:
        if self.bucket is None:
            p = self.path / key
            p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=p.parent, delete=False) as f:
                temporary = Path(f.name)
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            try:
                try:
                    os.link(temporary, p)
                except FileExistsError:
                    if p.read_bytes() != data:
                        raise ValueError("immutable journal object changed") from None
            finally:
                temporary.unlink(missing_ok=True)
        else:
            from google.api_core.exceptions import PreconditionFailed

            try:
                self.bucket.blob(key).upload_from_string(
                    data,
                    if_generation_match=0,
                    content_type="application/json",
                    timeout=10,
                    retry=None,
                )
            except PreconditionFailed:
                if self.get(key) != data:
                    raise ValueError("immutable journal object changed") from None

    def enqueue(self, event: dict) -> str:
        data = canonical(sanitize(event))
        identity = hashlib.sha256(data).hexdigest()
        self.put("events/" + identity + ".json", data)
        return identity

    def keys(self, *, limit: int = 100, cursor: str = "") -> list[str]:
        if not 1 <= limit <= 1000:
            raise ValueError("lineage scan bound differs")
        if self.bucket is None:
            return [
                p.relative_to(self.path).as_posix()
                for p in sorted((self.path / "events").glob("*.json"))
                if p.relative_to(self.path).as_posix() > cursor
            ][:limit]
        return [
            b.name
            for b in self.bucket.client.list_blobs(
                self.bucket, prefix="events/", start_offset=cursor, max_results=limit + 1
            )
            if b.name > cursor
        ][:limit]


def token(policy: Policy) -> str:
    if policy.environment == "dev":
        return os.environ["RP_LINEAGE_DEV_TOKEN"]
    from google.cloud import secretmanager

    value = (
        secretmanager.SecretManagerServiceClient()
        .access_secret_version(
            request={"name": policy.token_secret_version}, retry=None, timeout=10
        )
        .payload.data.decode()
    )
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", value):
        raise ValueError("lineage publisher token is invalid")
    return value


def replay(
    policy: Policy,
    *,
    limit: int = 100,
    cursor: str = "",
    force: bool = False,
    outbox: Outbox | None = None,
) -> dict:
    journal = outbox or Outbox(policy)
    keys = journal.keys(limit=limit, cursor=cursor)
    delivered = pending = 0
    verify = ssl.create_default_context(cadata=policy.ca_pem) if policy.ca_pem else True
    with httpx.Client(verify=verify, timeout=5, follow_redirects=False, trust_env=False) as client:
        credential = token(policy)
        for key in keys:
            identity = Path(key).stem
            if not re.fullmatch("[0-9a-f]{64}", identity):
                raise ValueError("unexpected journal identity")
            ack = "acks/" + identity + ".json"
            if journal.get(ack) and not force:
                continue
            data = journal.get(key)
            if data is None or hashlib.sha256(data).hexdigest() != identity:
                raise ValueError("journal event identity differs")
            try:
                response = client.post(
                    policy.endpoint + "/api/v1/lineage",
                    content=data,
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": "Bearer " + credential,
                    },
                )
                response.raise_for_status()
                if response.json().get("accepted") is not True:
                    raise ValueError("lineage sink acknowledgement is invalid")
                journal.put(ack, canonical({"event_id": identity}))
                delivered += 1
            except (httpx.HTTPError, ValueError):
                pending += 1
    return {
        "scanned": len(keys),
        "delivered": delivered,
        "pending": pending,
        "next_cursor": keys[-1] if len(keys) == limit else "",
    }


def provenance(fields: dict) -> dict:
    source = os.environ.get("RP_SOURCE_SHA", "")
    revision = source if re.fullmatch("[0-9a-f]{40}", source) else "main"
    return {
        "_producer": PRODUCER,
        "_schemaURL": f"https://raw.githubusercontent.com/qtrpartners/jarvis/{revision}/schemas/lineage-provenance.v1.json",
        **fields,
    }


def publication_event(metadata: dict, output_prefix: str, manifest: dict | None = None) -> dict:
    policy = Policy.from_env()
    namespace = "jarvis://" + policy.environment
    logical = canonical(
        {
            "namespace": namespace,
            "job": metadata["job"],
            "run_id": metadata["run_id"],
            "completed_at": metadata["completed_at"],
            "output_prefix": output_prefix,
        }
    )
    identifier = uuid.uuid5(uuid.NAMESPACE_URL, logical.decode())
    facets = {
        "jarvis_provenance": provenance(
            {
                "publication_uri": output_prefix + "/_SUCCESS",
                "source_sha": os.environ.get("RP_SOURCE_SHA"),
                "image_digest": (manifest or {})
                .get("request", {})
                .get("image_digest", os.environ.get("RP_IMAGE_DIGEST")),
                "run_manifest_uri": output_prefix + "/run-manifest.json" if manifest else None,
            }
        )
    }
    if os.environ.get("RP_LINEAGE_PARENT"):
        facets["parent"] = provenance(json.loads(os.environ["RP_LINEAGE_PARENT"]))
        facets["parent"]["_schemaURL"] = (
            "https://openlineage.io/spec/facets/1-0-1/ParentRunFacet.json"
        )
    inputs = []
    for read in metadata["inputs"]:
        publication = read["contract_validation"]["publication"]
        inputs.append(
            {
                "namespace": namespace
                + "/database/"
                + hashlib.sha256(
                    canonical(read.get("database_identity", read.get("source")))
                ).hexdigest(),
                "name": publication["dataset"],
                "facets": {
                    "jarvis_provenance": provenance(
                        {
                            k: publication.get(k)
                            for k in (
                                "snapshot_id",
                                "checksum",
                                "contract_hash",
                                "source_revision",
                                "published_at",
                            )
                        }
                    )
                },
            }
        )
    # The research runner has its own validation session. Its verified manifest
    # preserves those reads when the enclosing harness session has no entries.
    for pin in (manifest or {}).get("inputs", []):
        if any(
            x["name"] == pin["dataset"]
            and x["facets"]["jarvis_provenance"].get("snapshot_id") == pin["snapshot_id"]
            for x in inputs
        ):
            continue
        inputs.append(
            {
                "namespace": namespace + "/database/mapping/" + pin["mapping_hash"],
                "name": pin["dataset"],
                "facets": {
                    "jarvis_provenance": provenance(
                        {
                            k: pin[k]
                            for k in (
                                "snapshot_id",
                                "checksum",
                                "contract_hash",
                                "source_revision",
                                "published_at",
                            )
                        }
                    ),
                    "documentation": {
                        "_producer": PRODUCER,
                        "_schemaURL": "https://openlineage.io/spec/facets/1-0-0/DocumentationDatasetFacet.json",
                        "description": pin["documentation"]["description"],
                    },
                    "ownership": {
                        "_producer": PRODUCER,
                        "_schemaURL": "https://openlineage.io/spec/facets/1-0-1/OwnershipDatasetFacet.json",
                        "owners": [{"name": pin["documentation"]["owner"], "type": "team"}],
                    },
                },
            }
        )
    outputs = []
    for artifact in metadata["artifacts"]:
        uri = output_prefix.rstrip("/") + "/" + artifact["path"]
        parsed = urlsplit(uri)
        outputs.append(
            {
                "namespace": parsed.scheme + "://" + parsed.netloc
                if parsed.scheme
                else namespace + "/local-results",
                "name": parsed.path,
                "facets": {
                    "jarvis_provenance": provenance(
                        {"sha256": artifact["sha256"], "bytes": artifact["bytes"]}
                    )
                },
            }
        )
    return sanitize(
        {
            "eventType": "COMPLETE",
            "eventTime": metadata["completed_at"],
            "producer": PRODUCER,
            "schemaURL": SCHEMA,
            "run": {"runId": str(identifier), "facets": facets},
            "job": {"namespace": namespace + "/harness", "name": metadata["job"]},
            "inputs": inputs,
            "outputs": outputs,
        }
    )


def reconcile(publication_uri: str) -> str:
    from jobs.common import storage

    metadata = storage.read_json(publication_uri)
    event = metadata["lineage"]["event"]
    if event["run"]["facets"]["jarvis_provenance"]["publication_uri"] != publication_uri:
        raise ValueError("publication recovery reference differs")
    if not storage.is_complete(publication_uri.removesuffix("/_SUCCESS")):
        raise ValueError("publication is incomplete")
    policy = Policy.from_env()
    if event["job"]["namespace"] != "jarvis://" + policy.environment + "/harness":
        raise ValueError("wrong-environment publication lineage")
    return Outbox(policy).enqueue(event)


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["replay", "reconcile"])
    parser.add_argument("--publication-uri")
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--cursor", default="")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        if args.action == "reconcile":
            if not args.publication_uri:
                raise ValueError("an exact publication marker is required")
            report = {"event_id": reconcile(args.publication_uri)}
        else:
            report = replay(
                Policy.from_env(), limit=args.limit, cursor=args.cursor, force=args.force
            )
        print(json.dumps(report, sort_keys=True))
        return 0
    except Exception as error:
        print(json.dumps({"lineage": "deferred", "error_type": type(error).__name__}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
