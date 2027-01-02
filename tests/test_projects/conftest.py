import pytest

from jobs.common.projects import admin
from jobs.common.projects.models import Definition
from jobs.common.projects.service import Service
from tests.test_workspaces.conftest import derived_database as derived_database
from tests.test_workspaces.conftest import governed_native as governed_native
from tests.test_workspaces.conftest import publication as publication
from tests.test_workspaces.conftest import workspace as workspace


@pytest.fixture
def project(workspace):
    f = workspace
    admin.install(f["owner"])
    admin.grant_controller(f["owner"], f["controller_login"])
    definition = Definition(
        id="test_project",
        hub="rex006",
        environment="dev",
        title="Synthetic research",
        description="Owned project metadata",
        team="research",
        owner="alice",
        repository="qtrpartners/jarvis",
    )
    assert admin.define(f["owner"], definition, 0) == 1
    f["owner"].commit()
    return f | {
        "definition": definition,
        "service": Service(f["config"], f["controller_env"]),
    }
