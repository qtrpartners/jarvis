"""Exercise the actual one-use operator's acknowledged-account handoff."""

import copy
from datetime import UTC, datetime
from types import SimpleNamespace

import manual_step as operator
import pytest

from scripts.maintenance_account_readiness import wait_for_account


@pytest.mark.parametrize(
    "mode", ["eventually-visible", "wrong-identity", "never-visible"]
)
def test_one_create_then_bounded_positive_readback(monkeypatch, mode):
    ids = operator.policy.identity(operator.P)
    email = ids["sas"]["watch"]
    ack = {
        "name": "projects/qtr-jarvis-prod/serviceAccounts/" + email,
        "projectId": "qtr-jarvis-prod",
        "email": email,
        "uniqueId": "123456789012345678901",
    }
    now = [0]
    reads, writes, records, saves = [], [], [], {}

    def get(host, path, *, optional):
        reads.append((host, path, optional))
        if len(reads) == 1 or mode == "never-visible":
            return None
        return (
            {**ack, "uniqueId": "999"}
            if mode == "wrong-identity"
            else copy.deepcopy(ack)
        )

    def bounded(get, receipt, expected, **kw):
        return wait_for_account(
            get,
            receipt,
            expected,
            **kw,
            clock=lambda: now[0],
            sleep=lambda seconds: now.__setitem__(0, now[0] + seconds),
        )

    monkeypatch.setattr(operator, "wait_for_account", bounded)
    monkeypatch.setattr(operator.policy, "verify_assets", lambda *a: None)
    monkeypatch.setattr(
        operator.policy, "authorize_creation", lambda *a: "fixture-intent"
    )
    monkeypatch.setattr(
        operator.operator_reads,
        "fresh_originals",
        lambda p: (SimpleNamespace(get=get), {}),
    )
    monkeypatch.setattr(operator.operator_reads, "require_fresh", lambda *a: None)
    monkeypatch.setattr(
        operator.operator_http,
        "send",
        lambda *a, **kw: writes.append(a[1]) or copy.deepcopy(ack),
    )
    monkeypatch.setattr(
        operator,
        "load",
        lambda name: (
            {"started_at": datetime.now(UTC).isoformat()}
            if name == "phase-intent.json"
            else {}
        ),
    )
    monkeypatch.setattr(
        operator,
        "save",
        lambda name, value: saves.__setitem__(name, copy.deepcopy(value)),
    )
    monkeypatch.setattr(
        operator, "ledger", lambda kind, value: records.append((kind, value))
    )
    if mode == "eventually-visible":
        operator.create("create-sa-watch")
        assert records == [("sa", ack)]
        assert now[0] == 5
    else:
        with pytest.raises(TimeoutError if mode == "never-visible" else ValueError):
            operator.create("create-sa-watch")
        assert not records
    assert len(writes) == 1
    assert all(
        row == ("iam.googleapis.com", "v1/" + ack["name"], True) for row in reads
    )
    assert (
        saves["create-sa-watch-visibility-gate-private.json"][0]["state"]
        == "pending_absent"
    )
