"""Keep shared-runner functional evidence distinct from fixed-host capacity."""

import math


def qualify(evidence, scope="capacity"):
    evidence["load_qualification"] = {
        "scope": scope,
        "performance_qualified": False,
        "warm_p95_target_seconds": 2,
        "capacity_minimum_cpus": 16,
        "capacity_minimum_memory_bytes": 60 * 1024**3,
    }
    assert scope in {"functional", "capacity"}, "unknown dashboard qualification scope"
    assert "load_worker_timing_error" not in evidence
    batches = evidence["repeat_warm_batches"]
    assert len(batches) == 5
    for batch in batches:
        assert batch["viewer_count"] == 10 and batch["queries_per_viewer"] == 1
        assert len(batch["warm_seconds"]) == 10
        assert all(math.isfinite(value) and value >= 0 for value in batch["warm_seconds"])
        assert math.isfinite(batch["warm_p95_seconds"]) and batch["warm_p95_seconds"] >= 0
    assert evidence["ten_viewer_load"]["eleventh_denied"]
    assert evidence["load_worker_timings"]["matched_queries"] == 50
    proxy = evidence["load_proxy_authorization_timings"]
    assert len(proxy) == 50 and all(len(row) == 2 for row in proxy)
    if scope == "capacity":
        host = evidence["load_host"]
        assert host["logical_cpus"] >= 16 and host["affinity_cpus"] >= 16, (
            "capacity qualification requires the declared host CPU capacity"
        )
        assert host["memory_bytes"] >= 60 * 1024**3, (
            "capacity qualification requires the declared host memory capacity"
        )
        assert evidence["ten_viewer_load"]["warm_p95_seconds"] <= 2
        assert all(batch["warm_p95_seconds"] <= 2 for batch in batches)
        evidence["load_qualification"]["performance_qualified"] = True
