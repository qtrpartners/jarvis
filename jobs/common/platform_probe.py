"""Read-only Airflow aggregate observer; no market-data reads or mutation."""

from __future__ import annotations

import argparse
import json
import signal
import threading
import time
import urllib.request
from datetime import UTC, datetime
from typing import Any

from jobs.common.metrics import CATALOG, emit

DAGS = tuple(name for name in CATALOG["label_values"]["dag"] if name != "other")


def age(timestamp: datetime | str, now: datetime) -> float:
    stamp = datetime.fromisoformat(timestamp) if isinstance(timestamp, str) else timestamp
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise ValueError("probe timestamps must be timezone aware")
    value = (now - stamp).total_seconds()
    if value < 0:
        raise ValueError("probe timestamps cannot come from the future")
    return value


def airflow_snapshot(engine, now: datetime) -> dict[str, Any]:
    from sqlalchemy import bindparam, text

    with engine.begin() as connection:
        if engine.dialect.name == "postgresql":
            connection.execute(text("SET TRANSACTION READ ONLY"))
            connection.execute(text("SET LOCAL statement_timeout = '3s'"))
            connection.execute(text("SET LOCAL lock_timeout = '1s'"))
        heartbeat = connection.execute(
            text(
                "SELECT MAX(latest_heartbeat) FROM job "
                "WHERE job_type = 'SchedulerJob' AND state = 'running'"
            )
        ).scalar_one()
        if heartbeat is None:
            raise ValueError("scheduler has no current heartbeat")
        rows = connection.execute(
            text(
                "SELECT CASE WHEN dag_id IN :dags THEN dag_id ELSE 'other' END, "
                "COUNT(*), COUNT(queued_dttm), MIN(queued_dttm) FROM task_instance "
                "WHERE state = 'queued' GROUP BY 1"
            ).bindparams(bindparam("dags", expanding=True)),
            {"dags": DAGS},
        ).all()
    queues = {name: (0, 0.0) for name in (*DAGS, "other")}
    for dag, count, dated, oldest in rows:
        if count != dated or not oldest:
            raise ValueError("queued work has missing enqueue timestamps")
        queues[dag] = (int(count), age(oldest, now))
    return {"heartbeat_age": age(heartbeat, now), "queues": queues}


def health_payload(payload: dict[str, Any], now: datetime) -> bool:
    return (
        payload.get("metadatabase", {}).get("status") == "healthy"
        and payload.get("scheduler", {}).get("status") == "healthy"
        and age(payload["scheduler"]["latest_scheduler_heartbeat"], now) <= 60
    )


def observe(engine, *, opener=urllib.request.urlopen) -> bool:
    """Do not replace failed/unknown observations with a zero queue or age."""
    started = time.monotonic()
    snapshot = None
    try:
        snapshot = airflow_snapshot(engine, datetime.now(UTC))
        emit("scheduler_heartbeat_age_seconds", snapshot["heartbeat_age"])
        for dag, (count, queued_age) in snapshot["queues"].items():
            emit("airflow_queue_tasks", count, dag=dag)
            emit("airflow_queue_age_seconds", queued_age, dag=dag)
        emit("collector_up", 1, component="airflow")
    except Exception:
        emit("collector_up", 0, component="airflow")
    api_ok = False
    try:
        # Fixed internal URL: no operator-provided query/credential or arbitrary endpoint.
        with opener("http://api-server:8080/api/v2/monitor/health", timeout=5) as response:
            raw = response.read(65537)
            if len(raw) > 65536:
                raise ValueError("health response exceeds bound")
            api_ok = health_payload(json.loads(raw), datetime.now(UTC))
        emit("collector_up", 1, component="api")
    except Exception:
        emit("collector_up", 0, component="api")
    elapsed = time.monotonic() - started
    good = snapshot is not None and snapshot["heartbeat_age"] <= 60 and api_ok and elapsed <= 5
    emit("control_probe_seconds", elapsed)
    emit("control_up", int(good))
    return good


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    stop = threading.Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stop.set())
    while not stop.is_set():
        started = time.monotonic()
        engine = None
        try:
            from airflow import settings
            from sqlalchemy import create_engine
            from sqlalchemy.pool import NullPool

            if settings.engine is None:
                raise RuntimeError("metadata engine is unavailable")
            connect_args = (
                {"connect_timeout": 3} if settings.engine.dialect.name == "postgresql" else {}
            )
            engine = create_engine(
                settings.engine.url, poolclass=NullPool, connect_args=connect_args
            )
            ok = observe(engine)
        except Exception:
            ok = False
            emit("collector_up", 0, component="airflow")
            emit("control_up", 0)
        finally:
            if engine is not None:
                engine.dispose()
        from jobs.common.alert_observer import observe_file

        observe_file()
        if args.once:
            return 0 if ok else 1
        stop.wait(max(0, 60 - (time.monotonic() - started)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
