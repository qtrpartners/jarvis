"""Authenticated private OpenLineage ingest, deduplicated graph and replay worker."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import ssl
import sys
import threading
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

import httpx
import psycopg
from fastapi import FastAPI, Header, HTTPException, Request
from google.cloud import secretmanager

try:
    from lineage_core import MAX_EVENT_BYTES, Policy, canonical, replay, sanitize
except ModuleNotFoundError:
    from jobs.common.lineage import MAX_EVENT_BYTES, Policy, canonical, replay, sanitize
from psycopg.types.json import Jsonb

DDL = """
CREATE TABLE IF NOT EXISTS ol_events (
 event_id TEXT PRIMARY KEY, run_key TEXT NOT NULL, namespace TEXT NOT NULL,
 job TEXT NOT NULL, run_id TEXT NOT NULL, event_type TEXT NOT NULL,
 payload JSONB NOT NULL, received_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS ol_event_run ON ol_events(run_key);
CREATE TABLE IF NOT EXISTS ol_edges (
 edge_id TEXT PRIMARY KEY, run_key TEXT NOT NULL, direction TEXT NOT NULL,
 dataset_namespace TEXT NOT NULL, dataset_name TEXT NOT NULL,
 snapshot_id TEXT NOT NULL, event_id TEXT NOT NULL REFERENCES ol_events(event_id));
CREATE INDEX IF NOT EXISTS ol_edge_run ON ol_edges(run_key);
CREATE TABLE IF NOT EXISTS ol_parents (
 edge_id TEXT PRIMARY KEY, child_run_key TEXT NOT NULL,
 parent_namespace TEXT NOT NULL, parent_job TEXT NOT NULL, parent_run_id TEXT NOT NULL);
"""


def digest(value) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


class Store:
    def __init__(self, uri: str):
        self.uri = uri
        with self.connection() as connection:
            connection.execute(DDL)

    def connection(self):
        return psycopg.connect(self.uri, connect_timeout=10, options="-c statement_timeout=10000")

    def ingest(self, raw: dict) -> dict:
        event = sanitize(raw)
        event_id = digest(event)
        job = event["job"]
        run_id = event["run"]["runId"]
        run_key = digest([job["namespace"], job["name"], run_id])
        with self.connection() as connection:
            connection.execute(
                "INSERT INTO ol_events(event_id,run_key,namespace,job,run_id,event_type,payload) "
                "VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                (
                    event_id,
                    run_key,
                    job["namespace"],
                    job["name"],
                    run_id,
                    event["eventType"],
                    Jsonb(event),
                ),
            )
            for direction, field in [("input", "inputs"), ("output", "outputs")]:
                for dataset in event[field]:
                    snapshot = dataset["facets"].get("jarvis_provenance", {}).get(
                        "snapshot_id"
                    ) or dataset["facets"].get("version", {}).get("datasetVersion", "")
                    identity = digest(
                        [run_key, direction, dataset["namespace"], dataset["name"], snapshot]
                    )
                    connection.execute(
                        "INSERT INTO ol_edges VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                        (
                            identity,
                            run_key,
                            direction,
                            dataset["namespace"],
                            dataset["name"],
                            snapshot,
                            event_id,
                        ),
                    )
            parent = event["run"]["facets"].get("parent")
            if parent:
                values = [
                    parent["job"]["namespace"],
                    parent["job"]["name"],
                    str(parent["run"]["runId"]),
                ]
                connection.execute(
                    "INSERT INTO ol_parents VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                    (digest([run_key, *values]), run_key, *values),
                )
        return {"accepted": True, "event_id": event_id, "run_key": run_key}

    def graph(self, run_key: str) -> dict:
        if len(run_key) != 64 or any(c not in "0123456789abcdef" for c in run_key):
            raise ValueError("invalid graph run identity")
        with self.connection() as connection:
            events = connection.execute(
                "SELECT payload FROM ol_events WHERE run_key=%s ORDER BY received_at LIMIT 1000",
                (run_key,),
            ).fetchall()
            edges = connection.execute(
                "SELECT direction,dataset_namespace,dataset_name,snapshot_id "
                "FROM ol_edges WHERE run_key=%s ORDER BY edge_id LIMIT 2001",
                (run_key,),
            ).fetchall()
            parents = connection.execute(
                "SELECT parent_namespace,parent_job,parent_run_id "
                "FROM ol_parents WHERE child_run_key=%s",
                (run_key,),
            ).fetchall()
        if len(edges) > 2000:
            raise ValueError("graph result bound exceeded")
        return {
            "run_key": run_key,
            "events": [x[0] for x in events],
            "edges": [
                {"direction": x[0], "namespace": x[1], "name": x[2], "snapshot_id": x[3]}
                for x in edges
            ],
            "parents": [{"namespace": x[0], "job": x[1], "run_id": x[2]} for x in parents],
        }


def create_app(store: Store, policy: Policy, credential: str, *, worker: bool = True) -> FastAPI:
    stopping = threading.Event()
    last = {"state": "starting"}

    def deliver():
        cursor = ""
        while not stopping.is_set():
            try:
                report = replay(policy, limit=100, cursor=cursor)
                cursor = report["next_cursor"]
                last.clear()
                last.update(
                    report
                    | {
                        "state": "deferred" if report["pending"] else "ready",
                        "observed_at": datetime.now(UTC).isoformat(),
                    }
                )
            except Exception as error:
                last.clear()
                last.update(
                    {
                        "state": "deferred",
                        "error_type": type(error).__name__,
                        "observed_at": datetime.now(UTC).isoformat(),
                    }
                )
            stopping.wait(5 if cursor else 30)

    @asynccontextmanager
    async def lifespan(app):
        thread = threading.Thread(target=deliver, daemon=True)
        if worker:
            thread.start()
        yield
        stopping.set()
        if worker:
            thread.join(timeout=10)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    def authorize(value: str | None):
        if not value or not secrets.compare_digest(value, "Bearer " + credential):
            raise HTTPException(status_code=401, detail="authenticated lineage identity required")

    @app.post("/api/v1/lineage")
    async def ingest(request: Request, authorization: str | None = Header(default=None)):
        authorize(authorization)
        data = bytearray()
        async for part in request.stream():
            data.extend(part)
            if len(data) > MAX_EVENT_BYTES:
                raise HTTPException(status_code=413, detail="event exceeds bound")
        try:
            raw = json.loads(data)
            if not raw["job"]["namespace"].startswith("jarvis://" + policy.environment + "/"):
                raise ValueError("wrong environment")
            return store.ingest(raw)
        except (ValueError, KeyError, TypeError):
            raise HTTPException(status_code=422, detail="invalid lineage contract") from None
        except psycopg.Error:
            raise HTTPException(status_code=503, detail="lineage persistence unavailable") from None

    @app.get("/api/v1/graph/{run_key}")
    def graph(run_key: str, authorization: str | None = Header(default=None)):
        authorize(authorization)
        try:
            return store.graph(run_key)
        except ValueError:
            raise HTTPException(status_code=422, detail="invalid graph identity") from None
        except psycopg.Error:
            raise HTTPException(status_code=503, detail="lineage persistence unavailable") from None

    @app.get("/health")
    def health(authorization: str | None = Header(default=None)):
        authorize(authorization)
        try:
            with store.connection() as connection:
                connection.execute("SELECT 1")
        except psycopg.Error:
            raise HTTPException(status_code=503, detail="lineage persistence unavailable") from None
        return {"ready": True, "delivery": last}

    return app


def check() -> dict:
    config = json.loads(Path("/etc/jarvis-lineage/config.json").read_text())
    policy = Policy.model_validate(config["policy"])
    client = secretmanager.SecretManagerServiceClient()
    credential = client.access_secret_version(
        request={"name": policy.token_secret_version}, retry=None, timeout=10
    ).payload.data.decode()
    with httpx.Client(
        verify=ssl.create_default_context(cadata=policy.ca_pem), timeout=10, trust_env=False
    ) as session:
        assert session.get(policy.endpoint + "/health").status_code == 401
        response = session.get(
            policy.endpoint + "/health", headers={"Authorization": "Bearer " + credential}
        )
        response.raise_for_status()
        report = response.json()
        assert report["ready"] and report["delivery"]["state"] == "ready"
    from cryptography import x509

    certificate = x509.load_pem_x509_certificate(
        Path("/run/jarvis-lineage/certificate.pem").read_bytes()
    )
    remaining = (certificate.not_valid_after_utc - datetime.now(UTC)).total_seconds()
    assert remaining > 30 * 86400, "TLS identity needs renewal"
    return {
        "authenticated_health": True,
        "anonymous_denied": True,
        "delivery": report["delivery"],
        "certificate_days_remaining": int(remaining / 86400),
    }


def main() -> None:
    os.umask(0o077)
    config = json.loads(Path("/etc/jarvis-lineage/config.json").read_text())
    policy = Policy.model_validate(config["policy"])
    if policy.environment != "stage" or config["database_port"] != 5432:
        raise ValueError("service environment or database boundary differs")
    client = secretmanager.SecretManagerServiceClient()

    def load(name):
        if (
            not name.startswith("projects/qtr-jarvis-stage/secrets/jarvis-stage-")
            or not name.rsplit("/", 1)[1].isdigit()
        ):
            raise ValueError("pinned stage secret version required")
        return client.access_secret_version(
            request={"name": name}, retry=None, timeout=10
        ).payload.data

    values = json.loads(
        load("projects/qtr-jarvis-stage/secrets/jarvis-stage-tracking-runtime/versions/1")
    )
    tls = json.loads(load(config["tls_secret_version"]))
    if tls["ca_certificate"] != policy.ca_pem:
        raise ValueError("service TLS identity and configured trust differ")
    path = Path("/run/jarvis-lineage")
    path.mkdir(mode=0o700, exist_ok=True)
    for name in ("certificate", "private_key"):
        p = path / (name + ".pem")
        p.write_text(tls[name])
        p.chmod(0o600)
    credential = load(policy.token_secret_version).decode()
    os.environ.update({"RP_ENV": "stage", "RP_LINEAGE_CONFIG": policy.model_dump_json()})
    store = Store(
        "postgresql://jarvis_tracking:"
        + quote(values["database_password"], safe="")
        + "@127.0.0.1:5432/lineage"
    )
    import uvicorn

    uvicorn.run(
        create_app(store, policy, credential),
        host="0.0.0.0",
        port=5001,
        ssl_keyfile=str(path / "private_key.pem"),
        ssl_certfile=str(path / "certificate.pem"),
        access_log=False,
        log_level="warning",
    )


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["check"]:
            print(json.dumps(check()))
        elif not sys.argv[1:]:
            main()
        else:
            raise ValueError("unknown lineage service action")
    except Exception as error:
        print(
            json.dumps(
                {"service": "lineage", "status": "failed", "error_type": type(error).__name__}
            )
        )
        raise SystemExit(1) from None
