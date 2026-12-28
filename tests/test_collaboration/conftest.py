"""Synthetic documents on the same real authority as the tenancy qualification."""

import json

import nbformat
import pytest

from jobs.common.collaboration import admin
from jobs.common.collaboration.models import Document, notebook
from jobs.common.collaboration.store import CollaborationRegistry
from tests.test_workspaces.conftest import derived_database as derived_database
from tests.test_workspaces.conftest import governed_native as governed_native
from tests.test_workspaces.conftest import publication as publication
from tests.test_workspaces.conftest import workspace as workspace


@pytest.fixture
def collaboration(workspace):
    f = workspace
    db = f["owner"]
    admin.install(db)
    admin.grant_controller(db, f["controller_login"])
    document = Document(
        id="team_study",
        hub=f["config"].hub,
        owner=f["workspace_users"]["alice"].username,
        uid=100101,
        policy_id=f["workspace_policy"].id,
        filename="study.ipynb",
    )
    admin.document(db, document)
    db.commit()
    config = f["config"].model_copy(update={"collaboration": True})
    raw = notebook(
        json.dumps(
            nbformat.v4.new_notebook(cells=[nbformat.v4.new_code_cell("answer = 42\n")])
        ).encode()
    )
    with CollaborationRegistry(config, f["controller_env"]) as registry:
        initial = registry.snapshot(document.owner, document, None, raw)
    return f | {"config": config, "document": document, "initial": initial, "source": raw}
