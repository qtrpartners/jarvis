"""A green functional job must never imply passing the capacity SLO."""

import pytest

from tests.test_dashboard.load_qualification import qualify


def evidence(p95=1.5):
    return {
        "ten_viewer_load": {"warm_p95_seconds": p95, "eleventh_denied": True},
        "repeat_warm_batches": [
            {
                "viewer_count": 10,
                "queries_per_viewer": 1,
                "warm_seconds": [p95] * 10,
                "warm_p95_seconds": p95,
            }
            for _ in range(5)
        ],
        "load_worker_timings": {"matched_queries": 50},
        "load_proxy_authorization_timings": [[0.01, 0.02] for _ in range(50)],
        "load_host": {"logical_cpus": 16, "affinity_cpus": 16, "memory_bytes": 64 * 1024**3},
    }


@pytest.mark.parametrize("p95", [1.5, 2.544])
def test_functional_never_claims_capacity(p95):
    result = evidence(p95)
    qualify(result, "functional")
    assert result["load_qualification"]["performance_qualified"] is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("logical_cpus", 4),
        ("affinity_cpus", 4),
        ("memory_bytes", 16 * 1024**3),
    ],
)
def test_fast_small_host_cannot_qualify_capacity(field, value):
    result = evidence()
    result["load_host"][field] = value
    with pytest.raises(AssertionError, match="capacity qualification requires"):
        qualify(result)
    assert not result["load_qualification"]["performance_qualified"]


def test_fifth_batch_failure_blocks_capacity():
    result = evidence()
    result["repeat_warm_batches"][-1]["warm_p95_seconds"] = 2.001
    with pytest.raises(AssertionError):
        qualify(result)
    assert not result["load_qualification"]["performance_qualified"]


@pytest.mark.parametrize("scope", ["functional", "capacity"])
@pytest.mark.parametrize("missing", ["batch", "query", "proxy", "viewer"])
def test_both_scopes_require_complete_cohort_evidence(scope, missing):
    result = evidence()
    if missing == "batch":
        result["repeat_warm_batches"].pop()
    elif missing == "query":
        result["load_worker_timings"]["matched_queries"] = 49
    elif missing == "proxy":
        result["load_proxy_authorization_timings"].pop()
    else:
        result["repeat_warm_batches"][-1]["viewer_count"] = 9
    with pytest.raises(AssertionError):
        qualify(result, scope)


def test_capacity_pass_retains_two_second_target():
    result = evidence(2)
    qualify(result)
    assert result["load_qualification"]["performance_qualified"]
    assert result["load_qualification"]["warm_p95_target_seconds"] == 2


def test_unknown_scope_fails_closed():
    with pytest.raises(AssertionError, match="unknown dashboard qualification scope"):
        qualify(evidence(), "skip")
