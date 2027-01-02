import pytest

from jobs.common.agents import admin
from jobs.common.projects.models import ProjectError, ProjectUnavailable, Search
from jobs.common.studies.models import Evidence
from tests.test_agents.test_native import connect
from tests.test_projects.test_publications import publish

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def test_exact_report_and_run_context_never_grants_unapproved_evidence(agents):
    f = agents
    uri, manifest = f["run"](mode="bypass")
    report, version, _ = publish(f, uri)
    policy = f["policy"].model_copy(
        update={
            "id": "synthetic_report_context",
            "evidence": (Evidence(kind="report", id=report, version=version),),
        }
    )
    admin.policy(f["owner"], policy)
    f["owner"].commit()
    token, _, _ = connect(f, policy=policy)
    context = f["service"].context(token)
    assert context.evidence[0].id == report and context.evidence[0].version == version
    exact = f["service"].evidence(token, policy.evidence[0])
    assert exact.object.id == report and exact.object.version == version
    assert any(r.kind == "run" and r.id == manifest.request.run_id for r in exact.related)
    with pytest.raises(ProjectUnavailable):
        f["service"].evidence(
            token,
            Evidence(kind="report", id=report, version="a" * 64),
        )


def test_current_disclosure_revocation_blocks_source_and_context(agents):
    f = agents
    dataset = f["projects"].page("alice", "test_project", Search(kind="dataset")).objects[0]
    policy = f["policy"].model_copy(
        update={
            "id": "synthetic_dataset_context",
            "evidence": (Evidence(kind="dataset", id=dataset.id, version=dataset.version),),
        }
    )
    admin.policy(f["owner"], policy)
    f["owner"].commit()
    token, _, _ = connect(f, policy=policy)
    assert f["service"].context(token).evidence[0].id == dataset.id
    f["owner"].execute("UPDATE publication_dataset SET allow_report=FALSE")
    f["owner"].commit()
    for call in (
        lambda: f["service"].context(token),
        lambda: f["service"].source(token, "study.py"),
        lambda: f["service"].evidence(token, policy.evidence[0]),
    ):
        with pytest.raises(ProjectError):
            call()


def test_revocation_between_discovery_and_final_read_does_not_release_content(agents, monkeypatch):
    f = agents
    token, _, grant = connect(f)
    actual = f["service"]._files

    def revoke_after_read(*args):
        result = actual(*args)
        f["service"].revoke("alice", "test_project", grant.id)
        return result

    monkeypatch.setattr(f["service"], "_files", revoke_after_read)
    with pytest.raises(ProjectUnavailable):
        f["service"].context(token)


def test_audit_records_ids_and_digests_without_credentials_or_source(agents):
    f = agents
    token, _, _ = connect(f)
    f["service"].source(token, "study.ipynb")
    rows = f["owner"].execute("SELECT to_jsonb(e) FROM agent_event e").fetchall()
    raw = str(rows)
    assert token not in raw and "answer = 42" not in raw
    assert "private_output_canary" not in raw and "study.ipynb" not in raw
