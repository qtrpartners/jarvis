import pytest

from jobs.common.projects.service import Service as Projects
from jobs.common.studies import admin
from jobs.common.studies.models import Policy, Template
from jobs.common.studies.service import Service
from tests.test_projects.conftest import (
    derived_database as derived_database,
)
from tests.test_projects.conftest import (
    governed_native as governed_native,
)
from tests.test_projects.conftest import (
    project as project,
)
from tests.test_projects.conftest import (
    publication as publication,
)
from tests.test_projects.conftest import (
    workspace as workspace,
)
from tests.test_projects.test_registry import member


@pytest.fixture
def studies(project):
    f = project
    member(f)
    admin.install(f["owner"])
    admin.grant_controller(f["owner"], f["controller_login"])
    epoch = admin.initialize(f["owner"], f["config"].hub, "test_project")
    template = Template(
        id="research",
        title="Research note",
        statuses=("draft", "review", "complete"),
        transitions={"draft": ("review",), "review": ("draft", "complete"), "complete": ()},
    )
    pin = admin.publish_template(f["owner"], f["config"].hub, "test_project", template, 0)
    policy = Policy(
        id="study_internal_v1",
        hub=f["config"].hub,
        project="test_project",
        environment="dev",
        classification="internal",
        retention_policy="active_v1",
        templates=("research",),
        allow_project_visibility=True,
        approved_by="synthetic_owner",
    )
    admin.define_policy(f["owner"], policy)
    f["owner"].commit()
    config = f["config"].model_copy(update={"project_hub": True, "research_records": True})
    projects = Projects(config, f["controller_env"])
    return f | {
        "config": config,
        "template": template,
        "pin": pin,
        "study_policy": policy,
        "epoch": epoch,
        "service": Service(projects),
        "project_service": projects,
    }
