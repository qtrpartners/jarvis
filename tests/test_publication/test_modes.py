"""Native deterministic agreement, explicit bypass and correction generations."""

import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest

from jobs.common.research.models import ResearchError
from jobs.common.research.result_cache import save
from jobs.common.research.runner import evaluate
from tests.test_publication.test_native import store

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def test_bypass_refresh_nondeterminism_and_concurrent_idempotence(publication):
    f = publication
    _, first = f["run"]()
    with store(f) as authority:
        initial = authority.connection.execute(
            "SELECT count(*) FROM publication_record"
        ).fetchone()[0]
        authority.connection.commit()
    _, bypass = f["run"](mode="bypass")
    assert bypass.result_cache.state == "bypass" and bypass.metrics == first.metrics
    _, refreshed = f["run"](mode="refresh")
    assert refreshed.result_cache.state == "refresh"
    assert refreshed.result_cache.record_id == first.result_cache.record_id
    with store(f) as authority:
        assert (
            authority.connection.execute("SELECT count(*) FROM publication_record").fetchone()[0]
            == initial
        )
        authority.connection.commit()
        with pytest.raises(ResearchError, match="disagree"):
            save(
                authority,
                first.request,
                first.runtime_hash,
                {"mean_close": -999.0},
                None,
                "active_v1",
            )

    def same_result(_):
        with store(f) as authority:
            return save(
                authority, first.request, first.runtime_hash, first.metrics, None, "active_v1"
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(same_result, range(2))) == [first.result_cache.record_id] * 2
    path = f["project"] / "research.toml"
    path.write_text(path.read_text().replace("deterministic = true", "deterministic = false"))
    subprocess.run(
        ["git", "-C", str(f["project"]), "add", "research.toml"], check=True, capture_output=True
    )
    subprocess.run(
        ["git", "-C", str(f["project"]), "commit", "-m", "Declare nondeterminism"],
        check=True,
        capture_output=True,
    )
    _, nondeterministic = f["run"]()
    assert nondeterministic.result_cache.state == "nondeterministic"
    with store(f) as authority:
        assert (
            authority.connection.execute("SELECT count(*) FROM publication_record").fetchone()[0]
            == initial
        )


def test_corrected_database_snapshot_misses_while_original_remains_reproducible(publication):
    f = publication
    _, first = f["run"]()
    # A restatement uses a later explicit cutoff; original snapshot pins remain intact.
    f["publish_snapshot"](
        "ohlcv_hourly",
        first.request.run_date,
        "bars2",
        f["bars"]("bars2", True),
        datetime(2026, 12, 21, 0, 1, tzinfo=UTC),
    )
    import os
    from unittest.mock import patch

    from jobs.common.research.api import prepare
    from jobs.common.research.runner import runtime_identity

    with patch.dict(os.environ, f["environment"]()):
        corrected = prepare(
            f["project"],
            first.request.run_date,
            image_digest=first.request.image_digest,
            seed=17,
            cache_mode="use",
            known_at=datetime(2026, 12, 21, 1, tzinfo=UTC),
            mode="restatement",
        )
    receipt = {}
    result = evaluate(
        corrected, f["project"], first.code, cache_receipt=receipt, env=f["environment"]()
    )
    assert receipt["state"] == "miss" and receipt["key"] != first.result_cache.key
    assert result != first.metrics
    original_receipt = {}
    assert (
        evaluate(
            first.request,
            f["project"],
            first.code,
            cache_receipt=original_receipt,
            env=f["environment"](),
        )
        == first.metrics
    )
    assert original_receipt["state"] == "hit"
    assert runtime_identity()[1] == first.runtime_hash
