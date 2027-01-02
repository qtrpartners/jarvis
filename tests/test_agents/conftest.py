import hashlib
import json

import pytest

from jobs.common.agents import admin
from jobs.common.agents.models import Checkpoint, Policy
from jobs.common.agents.service import Service
from jobs.common.projects.service import Service as Projects
from jobs.common.workspaces import archive
from jobs.common.workspaces.store import Registry
from tests.test_projects.conftest import derived_database as derived_database
from tests.test_projects.conftest import governed_native as governed_native
from tests.test_projects.conftest import project as project
from tests.test_projects.conftest import publication as publication
from tests.test_projects.conftest import workspace as workspace
from tests.test_projects.test_registry import member


@pytest.fixture
def agents(project, tmp_path, request):
    f = project
    member(f)
    root = tmp_path / "synthetic-source"
    root.mkdir()
    (root / "study.py").write_text(
        getattr(request, "param", {}).get(
            "code", "# Untrusted synthetic source; no tool authority.\nanswer = 42\n"
        )
    )
    notebook = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {"private_metadata_canary": "do not disclose"},
        "cells": [
            {
                "id": "synthetic",
                "cell_type": "code",
                "source": ["answer = 42\n"],
                "metadata": {"private_cell_canary": "do not disclose"},
                "execution_count": 1,
                "outputs": [
                    {"output_type": "stream", "name": "stdout", "text": ["private_output_canary\n"]}
                ],
            }
        ],
    }
    (root / "study.ipynb").write_text(json.dumps(notebook))
    with Registry(f["config"], f["controller_env"]) as registry:
        session = registry.claim("alice")
        raw = archive.capture(root, "alice", session["id"], "synthetic-profile")
        identifier = registry.checkpoint("alice", session["id"], raw)
        registry.update(session["id"], status="running")
    admin.install(f["owner"])
    admin.controller(f["owner"], f["controller_login"])
    epoch = admin.initialize(f["owner"], f["config"].hub, "test_project")
    policy = Policy(
        id="synthetic_codex_v1",
        hub=f["config"].hub,
        project="test_project",
        environment="dev",
        human="alice",
        checkpoints=(Checkpoint(id=identifier, version=hashlib.sha256(raw).hexdigest()),),
        paths=("study.py", "study.ipynb"),
        approved_by="synthetic_owner",
    )
    admin.policy(f["owner"], policy)
    f["owner"].commit()
    config = f["config"].model_copy(update={"project_hub": True, "agent_bridge": True})
    projects = Projects(config, f["controller_env"])
    return f | {
        "config": config,
        "service": Service(projects),
        "projects": projects,
        "policy": policy,
        "checkpoint": identifier,
        "source": raw,
        "session": session,
        "epoch": epoch,
    }
