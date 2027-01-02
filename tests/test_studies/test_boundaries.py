"""Classification, retirement and logging remain native authority boundaries."""

import pytest

from jobs.common.projects.models import ProjectError, ProjectUnavailable
from jobs.common.studies import admin, privacy
from jobs.common.studies.service import Service
from tests.test_studies.test_native import save

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def test_restricted_record_and_template_metadata_require_current_native_purpose(studies):
    f = studies
    admin.enable(f["owner"], f["config"].hub, "test_project", "policy", f["study_policy"].id, False)
    restricted = f["study_policy"].model_copy(
        update={"id": "restricted_v1", "classification": "restricted"}
    )
    admin.define_policy(f["owner"], restricted)
    f["owner"].execute(
        "UPDATE research_identity SET purpose='restricted' WHERE login=%s", (f["roles"]["alice"],)
    )
    f["owner"].commit()
    f = f | {"study_policy": restricted}
    identifier, _, receipt = save(f)
    assert f["service"].read("alice", "test_project", identifier).revision is not None
    # Remove the actual native purpose, including from the project owner.
    f["owner"].execute(
        "UPDATE research_identity SET purpose='research' WHERE login=%s", (f["roles"]["alice"],)
    )
    f["owner"].commit()
    assert f["service"].options("alice", "test_project").templates == ()
    assert f["service"].list("alice", "test_project").records == ()
    with pytest.raises(ProjectUnavailable):
        f["service"].template_page("alice", "test_project", "research", f["pin"])
    with pytest.raises(ProjectUnavailable):
        f["service"].read("alice", "test_project", identifier, 1, receipt.sha256)


def test_retired_template_is_historical_but_cannot_author_new_revisions(studies):
    f = studies
    identifier, _, first = save(f)
    head = f["service"].read("alice", "test_project", identifier).head
    admin.enable(f["owner"], f["config"].hub, "test_project", "template", "research", False)
    f["owner"].commit()
    assert f["service"].options("alice", "test_project").templates == ()
    assert not f["service"].template_view("alice", "test_project", f["pin"]).enabled
    assert f["service"].read("alice", "test_project", identifier, 1, first.sha256).revision
    with pytest.raises(ProjectError):
        save(f, identifier=identifier, prior=head)


def test_opt_out_disables_direct_service_and_source_projection(studies):
    f = studies
    identifier, _, _ = save(f)
    service = Service(f["project_service"])
    service.config = service.config.model_copy(update={"research_records": False})
    with pytest.raises(ProjectUnavailable):
        service.read("alice", "test_project", identifier)


def test_database_logging_preflight_fails_before_content_parameters(studies):
    db = studies["owner"]
    try:
        db.execute("SET log_statement='all'")
        db.execute("SET log_parameter_max_length=-1")
        with pytest.raises(ProjectError, match="parameter-safe"):
            privacy.configure(db)
        db.execute("SET log_parameter_max_length=0")
        privacy.configure(db)
        assert db.execute("SHOW log_parameter_max_length_on_error").fetchone() == ("0",)
    finally:
        db.execute("RESET log_statement")
        db.execute("RESET log_parameter_max_length")
