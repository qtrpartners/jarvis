import copy
from types import SimpleNamespace

import lease_observer as observer
import pytest


def state():
    return {
        "project": observer.PROJECT,
        "captured_at": "2026-12-31T00:00:00+00:00",
        **{k: [] for k in ("sql", "instances", "disks", "snapshots", "jobs")},
    }


def resource(name, identity="new-immutable-id"):
    return {"name": name, "identity": identity}


def test_preexisting_and_managed_resources_never_enter_ledger():
    old = state()
    old["instances"] = [
        resource("research-stage-notebook"),
        resource("recovery-drill-20261231t000001z-aaaaaaaa-notebook-host"),
    ]
    new = copy.deepcopy(old)
    new["instances"].append(resource("research-stage-control"))
    assert observer.discover(old, new, {}, "recovery", "123") == {}


def test_only_exact_integration_run_is_selected():
    old, new = state(), state()
    new["jobs"] = [
        resource("jarvis-p43-123-1"),
        resource("jarvis-p43-124-1"),
        resource("research-job"),
    ]
    result = observer.discover(old, new, {}, "integration", "123")
    assert list(result) == ["jobs/jarvis-p43-123-1"]
    assert observer.cleanup_commands(result, new, set()) == []
    assert (
        observer.cleanup_commands(result, new, set(result))[0][4] == "jarvis-p43-123-1"
    )


def test_multiple_new_drills_block_automatic_cleanup():
    new = state()
    new["sql"] = [
        resource("recovery-drill-20261231t000001z-aaaaaaaa-sql"),
        resource("recovery-drill-20261231t000002z-bbbbbbbb-sql"),
    ]
    with pytest.raises(ValueError, match="multiple"):
        observer.discover(state(), new, {}, "recovery", "123")


def test_replaced_identity_is_never_deleted():
    old, new = state(), state()
    new["instances"] = [
        resource("recovery-drill-20261231t000001z-aaaaaaaa-notebook-host")
    ]
    ledger = observer.discover(old, new, {}, "recovery", "123")
    new["instances"][0]["identity"] = "someone-elses-replacement"
    with pytest.raises(ValueError, match="identity"):
        observer.cleanup_commands(ledger, new, set(ledger))


def test_source_project_and_older_nonce_are_rejected():
    new = state()
    new["sql"] = [resource("recovery-drill-20261230t000001z-aaaaaaaa-sql")]
    assert observer.discover(state(), new, {}, "recovery", "123") == {}
    new["project"] = "qtr-jarvis-prod"
    with pytest.raises(ValueError, match="stage-only"):
        observer.discover(state(), new, {}, "recovery", "123")


def test_logs_must_contain_exact_creation_commands(monkeypatch):
    monkeypatch.setattr(observer, "run_proof", lambda *a: {})
    name = "recovery-drill-20261231t000001z-aaaaaaaa-sql"
    ledger = {"sql/" + name: dict(resource(name), kind="sql")}
    monkeypatch.setattr(
        observer,
        "command",
        lambda *a, **k: SimpleNamespace(returncode=0, stdout="unrelated " + name),
    )
    assert observer.proven_resources("recovery", "123", ledger) == set()
    monkeypatch.setattr(
        observer,
        "command",
        lambda *a, **k: SimpleNamespace(
            returncode=0,
            stdout="$ gcloud sql instances clone research-stage-airflow " + name,
        ),
    )
    assert observer.proven_resources("recovery", "123", ledger) == set(ledger)


def test_creation_log_unavailable_does_not_authorize_cleanup(monkeypatch):
    monkeypatch.setattr(observer, "run_proof", lambda *a: {})
    monkeypatch.setattr(
        observer, "command", lambda *a, **k: SimpleNamespace(returncode=1, stdout="")
    )
    assert observer.proven_resources("recovery", "123", {"sql/x": {}}) == set()


@pytest.mark.parametrize(
    "field,bad",
    [
        ("head_sha", "other"),
        ("actor", {"login": "other"}),
        ("run_attempt", 2),
        ("event", "push"),
        ("path", ".github/workflows/recovery-drill.yml"),
    ],
)
def test_run_identity_drift_rejected(monkeypatch, field, bad):
    import json

    value = {
        "head_sha": observer.HARNESS,
        "head_branch": "main",
        "event": "workflow_dispatch",
        "run_attempt": 1,
        "actor": {"login": "joshuamyers22"},
        "path": ".github/workflows/maintenance-staging-recovery.yml",
    }
    value[field] = bad
    monkeypatch.setattr(
        observer,
        "command",
        lambda *a, **k: SimpleNamespace(returncode=0, stdout=json.dumps(value)),
    )
    with pytest.raises(ValueError, match="run differs"):
        observer.run_proof("recovery", "123")


def test_exact_reviewed_normal_merge_is_required():
    value = {
        "tree": {"sha": observer.APPROVED_TREE},
        "parents": [{"sha": observer.APPROVED_BASE}, {"sha": observer.APPROVED_HEAD}],
    }
    observer.validate_merge(value)
    for changed in [
        dict(value, tree={"sha": "other"}),
        dict(value, parents=[]),
        dict(value, parents=list(reversed(value["parents"]))),
    ]:
        with pytest.raises(ValueError, match="approved normal merge"):
            observer.validate_merge(changed)
