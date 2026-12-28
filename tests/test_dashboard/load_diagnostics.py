"""Controlled timing/resource aggregates; never query values, tokens or raw logs."""

import asyncio
import os
import time
from contextlib import closing
from pathlib import Path

import httpx

from jobs.common.dashboard.store import Registry
from tests.test_collaboration.test_linux import token


def host():
    memory = next(
        line
        for line in Path("/proc/meminfo").read_text().splitlines()
        if line.startswith("MemTotal:")
    )
    return {
        "logical_cpus": os.cpu_count(),
        "affinity_cpus": len(os.sched_getaffinity(0)),
        "memory_bytes": int(memory.split()[1]) * 1024,
        "load_average": list(os.getloadavg()),
    }


def resources(sessions):
    import docker

    with closing(docker.from_env()) as client:
        result = {}
        for session in sessions:
            stats = client.containers.get(session["container_id"]).stats(
                stream=False, one_shot=True
            )
            cpu = stats["cpu_stats"]
            result[session["id"]] = {
                "cpu": cpu["cpu_usage"]["total_usage"],
                "throttled": cpu.get("throttling_data", {}).get("throttled_time", 0),
                "memory": stats["memory_stats"]["usage"],
            }
        return result


def resource_delta(before, after):
    return {
        "cpu_seconds": sorted(
            (after[key]["cpu"] - value["cpu"]) / 1e9 for key, value in before.items()
        ),
        "throttled_seconds": sorted(
            (after[key]["throttled"] - value["throttled"]) / 1e9 for key, value in before.items()
        ),
        "memory_bytes": sorted(value["memory"] for value in after.values()),
    }


async def authority(f, config, sessions):
    requests = []
    for actor in ["alice", "bob", *("load_" + str(i) for i in range(2, 10))]:
        account = f["accounts"][actor].username
        sid = next(row["id"] for row in sessions if row["username"] == account)
        key = token(
            "sqlite:///" + str(config.root / "hub.sqlite"), f["workspace_users"][actor].username
        )
        requests.append((sid, key))

    async with httpx.AsyncClient(trust_env=False, timeout=10) as client:

        async def check(request):
            sid, key = request
            started = time.monotonic()
            reply = await client.get(
                config.public_url + "/hub/api/dashboards/demo/authorize",
                params={"session": sid},
                headers={"Authorization": "token " + key},
            )
            assert reply.status_code == 200
            return round(time.monotonic() - started, 4)

        single = await check(requests[0])
        concurrent = await asyncio.gather(*(check(request) for request in requests))
    return {"single_seconds": single, "ten_concurrent_seconds": concurrent}


def query_clock(config, env):
    with Registry(config, env) as registry:
        stamp = registry.db.execute("SELECT clock_timestamp()").fetchone()[0]
        registry.db.commit()
        return stamp


def query_times(config, env, since):
    with Registry(config, env) as registry:
        rows = registry.db.execute(
            "SELECT session_id,operation,created_at FROM workspace_event "
            "WHERE hub=%s AND created_at>=%s AND operation LIKE 'dashboard_query_%%'",
            (config.hub, since),
        ).fetchall()
        registry.db.commit()
    pairs = {}
    for session, operation, stamp in rows:
        event, identifier = operation.split(":", 1)
        pairs.setdefault((session, identifier), {})[event] = stamp
    seconds = [
        (pair["dashboard_query_finished"] - pair["dashboard_query_started"]).total_seconds()
        for pair in pairs.values()
        if set(pair) == {"dashboard_query_started", "dashboard_query_finished"}
    ]
    return {"matched_pairs": len(seconds), "seconds": sorted(seconds)}
