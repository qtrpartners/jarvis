import pytest

from jobs.common.projects.models import ProjectUnavailable, Search
from jobs.common.studies.models import Body, Evidence
from tests.test_projects.test_publications import publish
from tests.test_studies.test_native import access, save

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def test_sharing_does_not_share_exact_report_rights_and_every_read_rechecks(studies):
    f = studies
    uri, manifest = f["run"](mode="bypass")
    report, version, _ = publish(f, uri)
    identifier, _, first = save(
        f,
        Body(
            title="Evidence-bound synthetic finding",
            findings="Synthetic result.",
            evidence=(Evidence(kind="report", id=report, version=version),),
        ),
    )
    access(f, identifier, username="bob", mode="view")
    with pytest.raises(ProjectUnavailable):
        f["service"].read("bob", "test_project", identifier)
    assert f["service"].list("bob", "test_project").records == ()
    f["owner"].execute(
        "INSERT INTO publication_capability VALUES(%s,'read_published')", (f["roles"]["bob"],)
    )
    f["owner"].commit()
    record = f["service"].read("bob", "test_project", identifier)
    assert record.evidence[0].id == report and record.evidence[0].version == version
    assert record.revision.content.evidence[0].version == version
    assert "report." not in record.revision.model_dump_json()
    f["owner"].execute("DELETE FROM publication_capability WHERE login=%s", (f["roles"]["bob"],))
    f["owner"].commit()
    with pytest.raises(ProjectUnavailable):
        f["service"].read("bob", "test_project", identifier, 1, first.sha256)
    assert manifest.request.run_id


def test_unavailable_evidence_is_neutral_for_owner_and_search_is_not_a_text_oracle(studies):
    f = studies
    dataset = f["project_service"].page("alice", "test_project", Search(kind="dataset")).objects[0]
    identifier, _, first = save(
        f,
        Body(
            title="hidden_title_canary",
            findings="hidden_findings_canary",
            evidence=(Evidence(kind="dataset", id=dataset.id, version=dataset.version),),
        ),
    )
    f["owner"].execute("UPDATE publication_dataset SET allow_report=FALSE")
    f["owner"].commit()
    value = f["service"].read("alice", "test_project", identifier)
    assert value.availability == "unavailable" and value.revision is None and value.evidence == ()
    assert "hidden_title_canary" not in value.model_dump_json()
    assert f["service"].list("alice", "test_project", Search(q="hidden")).records == ()
    assert f["service"].list("alice", "test_project").records[0].revision is None
    # Owner can append a complete, independently authorized replacement without
    # retrieving source data that has since become unavailable.
    _, _, updated = save(
        f, Body(title="New authorized note"), identifier=identifier, prior=value.head
    )
    assert updated.revision == 2
    historical = f["service"].read("alice", "test_project", identifier, 1, first.sha256)
    assert historical.revision is None


def test_linking_requires_current_disclosure_and_never_substitutes_new_version(studies):
    f = studies
    dataset = f["project_service"].page("alice", "test_project", Search(kind="dataset")).objects[0]
    f["owner"].execute("UPDATE publication_dataset SET allow_report=FALSE")
    f["owner"].commit()
    with pytest.raises(ProjectUnavailable):
        save(
            f,
            Body(
                title="Denied evidence",
                evidence=(Evidence(kind="dataset", id=dataset.id, version=dataset.version),),
            ),
        )
    assert f["owner"].execute("SELECT count(*) FROM study_record").fetchone()[0] == 0
    with pytest.raises(ProjectUnavailable):
        save(
            f,
            Body(
                title="Wrong exact version",
                evidence=(Evidence(kind="dataset", id=dataset.id, version="0" * 64),),
            ),
        )
