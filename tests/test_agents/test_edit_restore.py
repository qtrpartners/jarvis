"""Isolated journal/checkpoint component restore; no filesystem or deployed claim."""

import psycopg
import pytest

from jobs.common.agents import admin
from jobs.common.agents.actions import Actions
from jobs.common.agents.service import Service
from jobs.common.projects import admin as projects_admin
from jobs.common.projects.models import ProjectError
from jobs.common.projects.service import Service as Projects
from jobs.common.research.publication_store import TABLES as PUBLICATION_TABLES
from jobs.common.workspaces import admin as workspaces_admin
from tests.test_agents.test_actions import prepared
from tests.test_publication.test_retention import target_database
from tests.test_studies.test_recovery import copy_table

pytestmark = pytest.mark.parametrize("derived_database", ["postgresql"], indirect=True)


def test_isolated_journal_restore_preserves_unknown_intent_and_fences_old_grants(agents):
    from jobs.common.agents.action_models import AgentActionApproval

    f = agents
    token, request, receipt, effect, actions = prepared(f, fail=True)
    actions.approve(
        "alice",
        "test_project",
        receipt.id,
        AgentActionApproval(request_sha256=receipt.request_sha256),
    )
    assert actions.perform(token, receipt.id).state == "uncertain"
    with target_database(f) as target_source:
        with psycopg.connect(**f["params"], dbname=target_source.database) as target:
            workspaces_admin.install(target)
            projects_admin.install(target)
            admin.install(target)
            for table in (
                "publication_policy",
                "publication_capability",
                "publication_dataset",
                "workspace_controller",
                "workspace_policy",
                "workspace_user",
                "workspace_operator",
                "workspace_session",
                "publication_record",
                "workspace_checkpoint",
                "workspace_share",
                "workspace_share_grant",
                "workspace_event",
                "team_project",
                "team_project_grant",
                "team_project_event",
            ):
                copy_table(f["owner"], target, table)
            for table in PUBLICATION_TABLES:
                if table not in {
                    "publication_policy",
                    "publication_capability",
                    "publication_dataset",
                    "publication_record",
                }:
                    copy_table(f["owner"], target, table)
            for table in (
                "agent_control",
                "agent_policy",
                "agent_grant",
                "agent_event",
                "agent_action",
            ):
                copy_table(f["owner"], target, table)
            workspaces_admin.grant_controller(target, f["controller_login"])
            projects_admin.grant_controller(target, f["controller_login"])
            admin.controller(target, f["controller_login"])
            # Fence while isolated, before a restored listener can accept work.
            admin.state(target, f["config"].hub, "test_project", False)
            target.commit()
        authority = f["config"].authority.model_copy(update={"database": target_source.database})
        config = f["config"].model_copy(update={"authority": authority})
        restored = Service(Projects(config, f["controller_env"]))
        with pytest.raises(ProjectError):
            restored.context(token)
        history = Actions(restored).human("alice", "test_project", receipt.id)
        assert history.receipt.state == "uncertain"
        assert history.receipt.request_sha256 == receipt.request_sha256
        assert history.proposal.data.content == request.data.content
        with psycopg.connect(**f["params"], dbname=target_source.database) as target:
            admin.state(target, f["config"].hub, "test_project", True)
            target.commit()
            assert (
                target.execute(
                    "SELECT count(*) FROM publication_hold WHERE released_at IS NULL"
                ).fetchone()[0]
                >= 1
            )
        with pytest.raises(ProjectError):
            restored.context(token)
        with restored.registry() as native:
            assert native.db.execute(
                "SELECT agent_workspace_quiescent(%s,'alice')", (f["config"].hub,)
            ).fetchone() == (False,)
        assert effect.calls == 1
