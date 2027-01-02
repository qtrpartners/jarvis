"""Authority and audit acquisition are inside the same native read budget."""

import time

import pytest

from jobs.common.data_access import Query, QueryTimeout
from tests.test_governance.test_authority import client

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


@pytest.mark.parametrize("table", ["research_identity", "analysis_query_event"])
def test_locked_authority_or_audit_cannot_outlive_the_read_budget(
    governed_native, monkeypatch, table
):
    f = governed_native
    reader = client(f)
    original = reader._connect
    attempted = []

    def source(*args):
        attempted.append(True)
        return original(*args)

    monkeypatch.setattr(reader, "_connect", source)
    # The identifier is an allowlisted test parameter, never request input.
    f["owner"].execute(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE")
    try:
        started = time.monotonic()
        with pytest.raises(QueryTimeout):
            reader.read(Query(dataset="ohlcv_hourly", max_rows=10, timeout_seconds=0.5))
        assert time.monotonic() - started < 1
        assert not attempted, "data source must not open after unverified authority/audit"
    finally:
        f["owner"].rollback()
    assert f["owner"].execute(
        "SELECT count(*) FROM research_governance_event WHERE event='completed'"
    ).fetchone() == (0,)
    assert (
        reader.read(Query(dataset="ohlcv_hourly", max_rows=10, timeout_seconds=10))[0].num_rows == 3
    )
