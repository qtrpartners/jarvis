"""Controlled timing/resource aggregates; never query values, tokens or raw logs."""

import asyncio
import collections
import os
import re
import time
from contextlib import closing
from pathlib import Path

import httpx

from jobs.common.dashboard.store import Registry
from tests.test_collaboration.test_linux import token


async def denied_boundary(hub):
    """Capture finite source counters before a failed cold viewer is removed."""

    def collect():
        import docker

        counts = collections.Counter()
        expires = time.monotonic() + 5
        try:
            with closing(docker.from_env(timeout=1)) as client:
                containers = client.containers.list(
                    all=True, filters={"label": "jarvis.workspace.hub=" + hub}
                )
                for container in containers[:16]:
                    if time.monotonic() >= expires:
                        break
                    raw = bytearray()
                    stream = container.logs(tail=1024, stream=True, follow=False)
                    try:
                        for chunk in stream:
                            raw.extend(chunk[: 262144 - len(raw)])
                            if len(raw) >= 262144 or time.monotonic() >= expires:
                                break
                    finally:
                        stream.close()
                    text = raw.decode(errors="replace")
                    counts.update(
                        ":".join(match)
                        for match in re.findall(
                            r"dashboard_boundary \w+ kind=(\w+) stage=(\w+) status=(\d+) "
                            r"at=([\w-]+\.py):(\d+)",
                            text,
                        )
                    )
        except Exception:
            counts["diagnostic_unavailable"] += 1
        return dict(counts)

    return await asyncio.to_thread(collect)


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


def server_timing(value):
    import math
    import re

    result = {}
    for key in ("dashboard_viewer_auth", "dashboard_activity"):
        match = re.search(r"(?:^|, )" + key + r";dur=([0-9]+(?:\.[0-9]+)?)(?:,|$)", value or "")
        if match:
            seconds = float(match[1]) / 1000
            if math.isfinite(seconds) and 0 <= seconds <= 30:
                result[key + "_seconds"] = seconds
    return result


def worker_failures(sessions, f):
    """Failure-only bounded counts; no exception strings, query values or bodies."""
    import json
    import math
    import re

    import docker
    from jobs.common.dashboard.timings import FAILURE_KINDS, FAILURE_PHASES

    counts = {}
    with closing(docker.from_env()) as client:
        for session in sessions:
            try:
                code, raw = client.containers.get(session["container_id"]).exec_run(
                    [
                        "python",
                        "-c",
                        "import os,stat,sys;"
                        "f=os.open('/scratch/dashboard-failures.json',os.O_RDONLY|os.O_NOFOLLOW);"
                        "s=os.fstat(f);assert stat.S_ISREG(s.st_mode) and s.st_nlink==1;"
                        "sys.stdout.buffer.write(os.read(f,32769))",
                    ],
                    user=next(
                        f"{u.uid}:{u.uid}"
                        for u in f["accounts"].values()
                        if u.username == session["username"]
                    ),
                )
                if code != 0 or len(raw) > 32768:
                    continue
                records = json.loads(raw)
                if not isinstance(records, list) or len(records) > 64:
                    continue
                for record in records:
                    if (
                        not isinstance(record, dict)
                        or set(record) != {"id", "phase", "kind", "seconds"}
                        or not isinstance(record["id"], str)
                        or not re.fullmatch(r"[0-9a-f]{32}", record["id"])
                        or record["phase"] not in FAILURE_PHASES
                        or record["kind"] not in FAILURE_KINDS
                        or type(record["seconds"]) not in {int, float}
                        or not math.isfinite(record["seconds"])
                        or not 0 <= record["seconds"] <= 120
                    ):
                        continue
                    key = record["phase"] + ":" + record["kind"]
                    counts[key] = counts.get(key, 0) + 1
            except Exception:
                # Diagnostics cannot mask the actual journey failure or retain
                # errors from an unavailable/partially stopped native runtime.
                counts["diagnostic_unavailable"] = counts.get("diagnostic_unavailable", 0) + 1
    return counts


def worker_timings(sessions, config, env, since, f, browser_clocks):
    import json
    import math

    import docker
    from jobs.common.dashboard.timings import EPOCH_FIELDS, FIELDS

    with Registry(config, env) as registry:
        expected = set(
            registry.db.execute(
                "SELECT session_id,split_part(operation,':',2) FROM workspace_event "
                "WHERE hub=%s AND created_at>=%s AND operation LIKE 'dashboard_query_finished:%%'",
                (config.hub, since),
            ).fetchall()
        )
    matched = {}
    with closing(docker.from_env()) as client:
        for session in sessions:
            code, raw = client.containers.get(session["container_id"]).exec_run(
                [
                    "python",
                    "-c",
                    "import sys;sys.stdout.buffer.write("
                    "open('/scratch/dashboard-timings.json','rb').read(32769))",
                ],
                user=next(
                    f"{u.uid}:{u.uid}"
                    for u in f["accounts"].values()
                    if u.username == session["username"]
                ),
            )
            assert code == 0 and len(raw) <= 32768
            records = json.loads(raw)
            assert isinstance(records, list) and len(records) <= 64
            for record in records:
                assert set(record) == FIELDS | EPOCH_FIELDS | {"id"}
                key = (session["id"], record["id"])
                if key not in expected:
                    continue
                assert key not in matched
                assert all(
                    type(record[field]) in {int, float}
                    and math.isfinite(record[field])
                    and 0 <= record[field] <= 120
                    for field in FIELDS
                )
                matched[key] = record
    frontend, delivery = [], []
    actors = ["alice", "bob", *("load_" + str(i) for i in range(2, 10))]
    for index, actor in enumerate(actors):
        sid = next(s["id"] for s in sessions if s["username"] == f["accounts"][actor].username)
        records = [record for (session, _), record in matched.items() if session == sid]
        assert len(records) == len(browser_clocks) == 5
        records.sort(key=lambda r: r["worker_start_unix_seconds"])
        for record, batch in zip(records, browser_clocks, strict=True):
            began, visible = batch[index]
            assert began is not None and visible is not None
            first = record["worker_start_unix_seconds"] - began
            last = visible - record["worker_finish_unix_seconds"]
            assert -0.02 <= first <= 30 and -0.02 <= last <= 30
            frontend.append(round(first, 6))
            delivery.append(round(last, 6))
    return {
        "matched_queries": len(matched),
        "frontend_dispatch_seconds": sorted(frontend),
        "result_delivery_and_dom_seconds": sorted(delivery),
        **{
            field: sorted(round(record[field], 6) for record in matched.values())
            for field in FIELDS
        },
    }
